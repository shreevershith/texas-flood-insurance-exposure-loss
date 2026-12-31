"""Build and check staging plus intermediate models on both DuckDB targets, then write docs/gate3_report.md.

    .venv\\Scripts\\python scripts\\run_gate3.py
"""
import csv
import json

import duckdb
import yaml

from load_duckdb import ROOT, require_built, require_raw
from reconcile_gate2 import DEV_DB, reconcile as reconcile_staging
from reconcile_gate3 import GATE1A_DB, reconcile as reconcile_intermediate
from run_gate2 import TARGET, build, dbt, md, results, run

# test: (gate that added it, tied to a known quality issue: yes / partly / no, why it is expected)
WARNINGS = {
    "assert_term_dates_valid": ("Gate 2", "yes", "Termination on or before effective (Gate 1A). Flagged; earns nothing."),
    "assert_cancellation_dates_valid": ("Gate 2", "yes",
                                        "Cancellation before effective or after termination (Gate 1A). Flagged."),
    "policy_premium_unusual": ("Gate 2", "partly", "Negative rows are refunds (dictionary). Rows above 100,000 are a "
                                                   "review threshold with no documented cause."),
    "policy_count_unusual": ("Gate 2", "no",
                             "Not a quality issue: RCBAP contracts insure many units (dictionary, policyCount)."),
    "building_paid_unusual": ("Gate 2", "no", "Negative net payments; the dictionary does not explain them. "
                                              "Recoveries are a guess."),
    "contents_paid_unusual": ("Gate 2", "no", "Negative net payments; the dictionary does not explain them."),
    "icc_paid_unusual": ("Gate 2", "no", "ICC paid above 30,000, one of them 426,321. Unexplained."),
    "negative_earned_premium_proxy_policy_year": ("Gate 3", "yes", "Follows from negative premium (refund rows)."),
    "negative_earned_premium_proxy_exposure_cell": ("Gate 3", "yes", "Cells where refund rows outweigh the rest."),
}
MODELS = ["int_policy_year_exposure", "int_claim_loss_year", "int_exposure_county_zone_year",
          "int_loss_county_zone_year"]


def warnings(tests):
    return {t["unique_id"].split(".")[2]: t["failures"] for t in tests if t["status"] == "warn"}


def money(value):
    return "" if value is None else f"{value:,.0f}"


def main():
    require_raw()
    require_built(GATE1A_DB)
    project = yaml.safe_load((ROOT / "dbt" / "dbt_project.yml").read_text(encoding="utf-8"))["vars"]
    first, last = project["publish_first_year"], project["publish_last_year"]
    ci_tests, ci = build("ci", select=[])
    ci_warn = warnings(ci_tests)
    dbt("seed", "--target", "dev")
    dev_tests, dev = build("dev", select=[])
    dev_warn = warnings(dev_tests)
    unit_status = [t["status"] for t in results() if t["unique_id"].startswith("unit_test.")]
    dbt("source", "freshness", "--target", "dev", ok=(0, 1))
    freshness = json.loads((TARGET / "sources.json").read_text())["results"]
    dbt("docs", "generate", "--target", "dev")
    run("sqlfluff", "lint", "dbt/models", "dbt/macros")
    staged, problems = reconcile_staging()
    inter, more = reconcile_intermediate()
    if problems or more:
        raise SystemExit("\n".join(problems + more))

    with duckdb.connect(str(DEV_DB), read_only=True) as con:
        def q(sql):
            return con.execute(sql).fetchall()

        sizes = [[m, f"{q(f'select count(*) from {m}')[0][0]:,}"] for m in MODELS]
        zones = q("""
            with p as (select rated_flood_zone as z, count(*) as n, sum(total_premium_usd) as premium
                       from stg_nfip__policies group by 1),
            c as (select rated_flood_zone as z, count(*) as n, sum(total_net_paid_usd) as paid
                  from stg_nfip__claims group by 1)
            select m.rated_flood_zone, m.zone_group, m.official_description,
                coalesce(p.n, 0), coalesce(p.premium, 0), coalesce(c.n, 0), coalesce(c.paid, 0)
            from flood_zone_map as m
            left join p on p.z = m.rated_flood_zone
            left join c on c.z = m.rated_flood_zone
            order by (m.rated_flood_zone = 'Unknown'), m.rated_flood_zone""")
        never = q("""
            select case when is_invalid_term_dates then 'invalid term dates'
                        when in_force_end_date <= policy_effective_date then 'cancelled on or before effective'
                        else 'in force only outside 2014 to 2026' end as reason,
                count(*), sum(total_premium_usd)
            from stg_nfip__policies
            where policy_record_id not in (select policy_record_id from int_policy_year_exposure)
            group by 1 order by 1""")
        con.execute(f"""create temp table county_year as
            with grid as (select county_fips, unnest(range({first}, {last + 1})) as yr from tx_county
                          where county_fips != 'Unknown'),
            starts as (select county_fips, year(policy_effective_date) as yr, sum(policy_count) as units
                       from stg_nfip__policies group by 1, 2),
            active as (select county_fips, exposure_year as yr, sum(insured_units_active) as units,
                           sum(earned_unit_years) as unit_years, sum(earned_premium_proxy) as earned
                       from int_exposure_county_zone_year group by 1, 2)
            select g.yr, coalesce(s.units, 0) as term_start_units, coalesce(a.units, 0) as active_units,
                coalesce(a.unit_years, 0) as unit_years, coalesce(a.earned, 0) as earned
            from grid as g
            left join starts as s on s.county_fips = g.county_fips and s.yr = g.yr
            left join active as a on a.county_fips = g.county_fips and a.yr = g.yr""")
        # Locked suppression rule, applied to both unit counts.
        con.execute("""create temp table suppression as
            select *, term_start_units < 50 or earned < 25000 as by_starts,
                active_units < 50 or earned < 25000 as by_active
            from county_year""")
        by_year = q("""
            select yr, sum(term_start_units)::bigint, sum(active_units)::bigint, round(sum(unit_years))::bigint,
                count(*) filter (where by_starts), count(*) filter (where by_active)
            from suppression group by 1 order by 1""")
        flips = q("""
            select count(*) filter (where by_starts), count(*) filter (where by_active),
                count(*) filter (where by_starts and not by_active),
                count(*) filter (where not by_starts and by_active), count(*)
            from suppression""")[0]
        con.execute("""create temp table joined as
            with e as (select county_fips, rated_flood_zone, exposure_year as yr, earned_premium_proxy
                       from int_exposure_county_zone_year where is_publish_year),
            l as (select county_fips, rated_flood_zone, loss_year as yr, claim_count, total_net_paid_incl_icc_usd
                  from int_loss_county_zone_year where is_publish_year)
            select coalesce(e.county_fips, l.county_fips) as county_fips,
                coalesce(e.rated_flood_zone, l.rated_flood_zone) as zone, coalesce(e.yr, l.yr) as yr,
                case when l.county_fips is null then 'exposure only'
                     when e.county_fips is null then 'loss only' else 'both' end as side,
                e.earned_premium_proxy as earned, l.claim_count as claims, l.total_net_paid_incl_icc_usd as paid
            from e full outer join l
                on e.county_fips = l.county_fips and e.rated_flood_zone = l.rated_flood_zone and e.yr = l.yr""")
        sides = q("""select side, count(*), sum(earned), sum(claims), sum(paid) from joined group by 1 order by 1""")
        sides_year = q("""
            select yr, count(*) filter (where side = 'both'), count(*) filter (where side = 'exposure only'),
                count(*) filter (where side = 'loss only'), sum(earned) filter (where side = 'exposure only'),
                sum(paid) filter (where side = 'loss only')
            from joined group by 1 order by 1""")
        lost = q("""
            select case when county_fips = 'Unknown' then 'Unknown county' when zone = 'Unknown' then 'Unknown zone'
                        else 'known county and zone' end, count(*), sum(claims), sum(paid)
            from joined where side = 'loss only' group by 1 order by 1""")

    with open(ROOT / "docs" / "gate3_zone_table.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["rated_flood_zone", "proposed_group", "official_meaning", "policy_rows", "premium_total",
                      "claim_rows", "net_paid_total"])
        out.writerows(zones)

    names = sorted(ci_warn.keys() | dev_warn.keys())
    warn_rows = []
    for name in names:
        gate, tied, reason = WARNINGS.get(name, ("?", "no", "NOT CLASSIFIED: new warning."))
        warn_rows.append([name, gate, ci_warn.get(name, 0), f"{dev_warn.get(name, 0):,}",
                          tied if tied == "yes" else f"**{tied}**", reason])

    count = lambda t: f"| {t['pass']} | {t['warn']} | {t['error'] + t['fail']} |"
    report = f"""# Gate 3 report: intermediate models

Local only. No Snowflake, mart models, Airflow, Power BI, commit, push or remote.
Generated by `scripts/run_gate3.py`.

## 1. Warning tests, staging and intermediate

{md(["test", "added in", "ci rows", "dev rows", "tied to known quality issue", "why expected"], warn_rows)}

ci rows come from synthetic fixtures built to include these cases. A **no** or **partly** is a warning to treat as open.

## 2. Flood zone mapping (grouping NOT locked)

Raw rated zone stays primary in every model; `flood_zone_group` is an attribute. Totals are all years.

{md(["raw zone", "proposed group", "official FEMA meaning", "policy rows", "premium total", "claim rows",
     "net paid total"],
    [[z, g, d, f"{p:,}", money(pr), f"{c:,}", money(n)] for z, g, d, p, pr, c, n in zones])}

Meanings are quoted from the `ratedFloodZone` definition in `openfema_field_dictionary.csv`.

## 3. Date boundary convention

Effective date inclusive. Termination and cancellation dates exclusive. Scheduled term days = termination minus
effective. Actual in-force end = the earlier of termination and cancellation, never before effective. Code:
`dbt/macros/in_force_end.sql`. Invalid terms earn nothing and stay flagged.

## 4 to 7. Models

{md(["model", "rows"], sizes)}

Staging rows with no in-force day in 2014 to 2026 have no exposure row. They remain countable in staging:

{md(["reason", "rows", "premium"], [[r, f"{n:,}", money(p)] for r, n, p in never])}

## 6. Insured units active does NOT match the Gate 1A suppression count

- Gate 1A (locked rule): `policyCount` summed over rows whose term **starts** in the year.
- `insured_units_active`: `policyCount` summed over rows in force **at any time** in the year. A renewal during the
  year puts both the old and the new term in the same year, so it counts about twice. Rows that were never in force
  are excluded here but included by Gate 1A.
- `earned_unit_years` is the time-weighted count.

{md(["year", "term start units (Gate 1A)", "insured units active", "earned unit years",
     "suppressed county-years, Gate 1A count", "suppressed, active count"],
    [[y, f"{a:,}", f"{b:,}", f"{c:,}", d, e] for y, a, b, c, d, e in by_year])}

Same rule with the $25,000 premium floor, {flips[4]:,} county-years: **{flips[0]:,}** suppressed with the Gate 1A count,
**{flips[1]:,}** with the active count. {flips[2]} are suppressed only by Gate 1A, {flips[3]} only by the active count.
The locked threshold of 50 was chosen on the Gate 1A count; marts should keep that count unless you decide otherwise.

## 8 and 9. Tests

| target | pass | warn | error |
|---|---|---|---|
| dev {count(dev)}
| ci {count(ci)}

dbt unit tests for boundary logic: {len(unit_status)}, of which {unit_status.count("pass")} pass (dev run).
"Earned never exceeds total premium" is applied by magnitude, so refund rows with negative premium are covered.
`assert_earned_matches_gate1a` runs on dev only.

## 10. Join readiness: county x raw zone x year, publish years {first} to {last}

{md(["keys in", "keys", "earned premium proxy", "claims", "net paid"],
    [[s, f"{k:,}", money(e), money(c), money(p)] for s, k, e, c, p in sides])}

{md(["year", "both", "exposure only", "loss only", "earned on exposure only", "net paid on loss only"],
    [[y, f"{a:,}", f"{b:,}", f"{c:,}", money(d), money(e)] for y, a, b, c, d, e in sides_year])}

Loss-only keys by cause:

{md(["loss only", "keys", "claims", "net paid"], [[s, f"{k:,}", money(c), money(p)] for s, k, c, p in lost])}

## 11. Reconciliation

- Staging to raw: {len(staged)} comparisons, 0 differences (`gate2_reconciliation.csv`).
- Intermediate to raw and to Gate 1A: {len(inter)} comparisons, 0 differences (`gate3_reconciliation.csv`).
- sqlfluff: `dbt/models` passes. Macro files are skipped by sqlfluff.

Source freshness (warn after 60 days, error after 90, locked):
{", ".join(f"{r['unique_id'].rsplit('.', 1)[1]} {r['status']}" for r in freshness)}.

## Limits

- Exposure is per policy row. Rows that describe the same policy (endorsements, rewrites) cannot be linked, so
  overlap between rows is not removed; exact copies also stay in.
- Exposure years stop at 2026, and 2026 is partial on the loss side. Neither is published.
- County and zone on a claim and on a policy come from different fields, so cell-level matches are approximate.
- The Harvey flag is a date window, not a cause of loss.

## Decisions needing approval

1. Flood zone grouping (section 2).
2. Suppression count for marts: keep the Gate 1A term-start count (recommended) or switch to active units or earned
   unit years.
3. The warnings marked **no** or **partly** in section 1: accept as they are, or investigate before marts.
4. Grain of the marts' loss ratio: county-year is matched cleanly; county-zone-year leaves the loss-only keys above.
5. Start mart models. Commit, push and Snowflake trial remain on hold.
"""
    (ROOT / "docs" / "gate3_report.md").write_text(report, encoding="utf-8", newline="\n")
    print("docs/gate3_report.md")
    stale = [r["unique_id"] for r in freshness if r["status"] not in ("pass", "warn")]
    if stale:
        raise SystemExit(f"source freshness failed: {stale}")


if __name__ == "__main__":
    main()
