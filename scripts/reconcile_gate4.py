"""Reconcile the marts to the raw batches, to Gate 1A and to each other. Exits non-zero on any difference.

Writes docs/gate4_reconciliation.csv.
"""
import csv
import json

import duckdb
import yaml

from load_duckdb import ROOT, parquet_glob, require_built, require_raw
from reconcile_gate2 import DEV_DB, NET, compare
from reconcile_gate3 import GATE1A_DB, raw_exposure, table

OUT = ROOT / "docs" / "gate4_reconciliation.csv"
CLAIM_MEASURES = ["claim_count", "net_building_paid_usd", "net_contents_paid_usd", "net_icc_paid_usd",
                  "total_net_paid_incl_icc_usd", "total_net_paid_excl_icc_usd", "harvey_claim_count",
                  "harvey_net_paid_usd"]
ADDITIVE = ["policy_transaction_count", "insured_units_active", "term_start_units", "earned_unit_years",
            "earned_premium_proxy_a_usd", "earned_premium_proxy_b_usd", *CLAIM_MEASURES]


def reconcile():
    require_raw()
    require_built(DEV_DB, GATE1A_DB)
    canonical = json.loads((ROOT / "docs" / "manifest.json").read_text())["canonical"]
    policies, claims = (f"read_parquet('{parquet_glob(canonical[d], d)}', union_by_name=true)"
                        for d in ("policies", "claims"))
    building, contents, icc = (f"coalesce({c}::decimal(18,2), 0)" for c in NET)
    total = f"{building} + {contents} + {icc}"
    harvey = "dateOfLoss::date between date '2017-08-01' and date '2017-09-30'"
    project = yaml.safe_load((ROOT / "dbt" / "dbt_project.yml").read_text(encoding="utf-8"))["vars"]
    first, last = project["publish_first_year"], project["publish_last_year"]
    years = f"between {first} and {last}"
    rows, problems = [], []

    with duckdb.connect(str(DEV_DB), read_only=True) as con:
        con.execute(f"attach '{str(GATE1A_DB).replace(chr(39), chr(39) * 2)}' as g (read_only)")

        def state(measures):
            return table(con, f"select calendar_year, {', '.join(measures)} from agg_state_year_exposure_loss")

        compare(rows, problems, "state mart vs raw claims", table(con, f"""
            select year(dateOfLoss), count(*), sum({building}), sum({contents}), sum({icc}), sum({total}),
                sum({building} + {contents}), count(*) filter (where {harvey}),
                coalesce(sum({total}) filter (where {harvey}), 0)
            from {claims} where year(dateOfLoss) {years} group by 1"""), state(CLAIM_MEASURES), CLAIM_MEASURES)
        compare(rows, problems, "state mart vs raw term starts", table(con, f"""
            select year(policyEffectiveDate), sum(policyCount)::bigint
            from {policies} where year(policyEffectiveDate) {years} group by 1"""),
                state(["term_start_units"]), ["term_start_units"])
        raw_earned = {year: values[2:] for year, values in raw_exposure(policies).items()
                      if first <= year <= last}
        earned = ["earned_premium_proxy_a_usd", "earned_premium_proxy_b_usd"]
        compare(rows, problems, "state mart vs raw earned premium", raw_earned, state(earned), earned)
        compare(rows, problems, "state mart vs Gate 1A earned premium",
                table(con, "select yr, sum(earned_a), sum(earned_b) from g.earned group by 1"), state(earned), earned)

        sums = ", ".join(f"sum({m})" for m in ADDITIVE)
        compare(rows, problems, "state mart vs county mart", table(con, f"""
            select calendar_year, {sums} from agg_county_year_exposure_loss group by 1"""),
                state(ADDITIVE), ADDITIVE)
        by_zone = "select flood_zone_group || ' ' || calendar_year, {} from {} group by 1"
        compare(rows, problems, "zone mart vs county zone mart",
                table(con, by_zone.format(sums, "agg_county_zone_year_exposure_loss")),
                table(con, by_zone.format(sums, "agg_zone_year_exposure_loss")), ADDITIVE)

    with open(OUT, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["check", "year", "measure", "expected", "actual", "difference"])
        out.writerows(rows)
    print(f"{len(rows)} gate 4 comparisons, {len(problems)} problems")
    return rows, problems


if __name__ == "__main__":
    _, found = reconcile()
    if found:
        raise SystemExit("\n".join(found[:50]))
