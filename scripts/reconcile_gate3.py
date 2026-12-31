"""Reconcile the intermediate models to the raw batches and to Gate 1A. Exits non-zero on any difference.

Earned premium is recomputed here from the parquet pages with its own SQL, not through dbt.
Writes docs/gate3_reconciliation.csv.
"""
import csv
import functools
import json

import duckdb

from load_duckdb import ROOT, parquet_glob, require_built, require_raw
from reconcile_gate2 import DEV_DB, compare

OUT = ROOT / "docs" / "gate3_reconciliation.csv"
GATE1A_DB = ROOT / "data_raw" / "gate1a.duckdb"

# Termination and cancellation exclusive, effective inclusive.
RAW_EXPOSURE = """
with p as (
    select policyEffectiveDate as eff, policyTerminationDate as term, policyCount::bigint as units,
        totalInsurancePremiumOfThePolicy::bigint as premium,
        least(policyTerminationDate, coalesce(cancellationDateOfFloodPolicy, policyTerminationDate)) as stop
    from {source}
    where policyTerminationDate > policyEffectiveDate
), y as (select unnest(range(2014, 2027)) as yr),
d as (
    select yr, units, premium, date_diff('day', eff, term) as term_days, date_diff('day', eff, stop) as actual_days,
        date_diff('day', greatest(eff, make_date(yr, 1, 1)), least(stop, make_date(yr + 1, 1, 1))) as days
    from p cross join y
)
select yr, count(*), sum(days), sum(round(premium * days / term_days, 6)::decimal(18,6)),
    sum(round(premium * days / actual_days, 6)::decimal(18,6))
from d where days > 0 group by 1
"""


def table(con, sql):
    return {r[0]: r[1:] for r in con.execute(sql).fetchall()}


@functools.cache
def raw_exposure(policies):
    """Rows, days and both earned premiums by year, recomputed from the raw pages. Cached: it is the slow pass."""
    with duckdb.connect() as con:
        return table(con, RAW_EXPOSURE.format(source=policies))


def reconcile():
    require_raw()
    require_built(DEV_DB, GATE1A_DB)
    canonical = json.loads((ROOT / "docs" / "manifest.json").read_text())["canonical"]
    policies, claims = (f"read_parquet('{parquet_glob(canonical[d], d)}', union_by_name=true)"
                        for d in ("policies", "claims"))
    rows, problems = [], []

    with duckdb.connect(str(DEV_DB), read_only=True) as con:
        con.execute(f"attach '{str(GATE1A_DB).replace(chr(39), chr(39) * 2)}' as g (read_only)")
        compare(rows, problems, "exposure model vs raw recompute", raw_exposure(policies), table(con, """
            select exposure_year, count(*), sum(in_force_days_in_year), sum(earned_premium_proxy),
                sum(earned_premium_proxy_b)
            from int_policy_year_exposure group by 1"""),
                ["rows", "in_force_days", "earned_premium_proxy", "earned_premium_proxy_b"])
        compare(rows, problems, "exposure model vs Gate 1A formula A",
                table(con, "select yr, sum(earned_a) from g.earned group by 1"),
                table(con, """select exposure_year, sum(earned_premium_proxy) from int_policy_year_exposure
                    where is_publish_year group by 1"""), ["earned_premium_proxy"])
        compare(rows, problems, "exposure model vs Gate 1A formula B",
                table(con, "select yr, sum(earned_b) from g.earned group by 1"),
                table(con, """select exposure_year, sum(earned_premium_proxy_b) from int_policy_year_exposure
                    where is_publish_year group by 1"""), ["earned_premium_proxy_b"])
        compare(rows, problems, "exposure cells vs exposure rows", table(con, """
            select exposure_year, sum(policy_count), sum(earned_unit_years), sum(earned_premium_proxy)
            from int_policy_year_exposure group by 1"""), table(con, """
            select exposure_year, sum(insured_units_active), sum(earned_unit_years), sum(earned_premium_proxy)
            from int_exposure_county_zone_year group by 1"""),
                ["insured_units_active", "earned_unit_years", "earned_premium_proxy"])
        excl = ("coalesce(netBuildingPaymentAmount::decimal(18,2), 0)"
                " + coalesce(netContentsPaymentAmount::decimal(18,2), 0)")
        raw_claims = table(con, f"""
            select year(dateOfLoss), count(*),
                sum({excl} + coalesce(netIccPaymentAmount::decimal(18,2), 0)), sum({excl})
            from {claims} group by 1""")
        measures = ["claims", "net_paid_incl_icc", "net_paid_excl_icc"]
        for check, model, counter in (("claim model vs raw", "int_claim_loss_year", "count(*)"),
                                      ("loss cells vs raw", "int_loss_county_zone_year", "sum(claim_count)")):
            compare(rows, problems, check, raw_claims, table(con, f"""
                select loss_year, {counter}, sum(total_net_paid_incl_icc_usd), sum(total_net_paid_excl_icc_usd)
                from {model} group by 1"""), measures)

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["check", "year", "measure", "expected", "actual", "difference"])
        out.writerows(rows)
    print(f"{len(rows)} gate 3 comparisons, {len(problems)} problems")
    return rows, problems


if __name__ == "__main__":
    _, found = reconcile()
    if found:
        raise SystemExit("\n".join(found))
