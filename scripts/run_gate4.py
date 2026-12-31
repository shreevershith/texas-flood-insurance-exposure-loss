"""Build and check staging, intermediate and marts on both DuckDB targets, then write docs/gate4_report.md.

    .venv\\Scripts\\python scripts\\run_gate4.py
"""
import csv
import json

import duckdb
import yaml

from reconcile_gate2 import DEV_DB, reconcile as reconcile_staging
from reconcile_gate3 import GATE1A_DB, reconcile as reconcile_intermediate
from reconcile_gate4 import reconcile as reconcile_marts
from load_duckdb import ROOT, require_built, require_raw
from run_gate2 import TARGET, build, dbt, md, results, run

MARTS = ["dim_county", "dim_flood_zone", "dim_zone_group", "dim_date", "dim_year", "agg_county_year_exposure_loss",
         "agg_county_zone_year_exposure_loss", "agg_state_year_exposure_loss", "agg_zone_year_exposure_loss"]


def gate1a_suppressed():
    """The Gate 1A count under its locked rule, from the profile it came from."""
    with open(ROOT / "data_profile" / "gate1a" / "suppression_scenarios.csv", newline="", encoding="utf-8") as f:
        return next(int(r["suppressed"]) for r in csv.DictReader(f)
                    if r["rule"] == "policy_count < 50 or earned < 25k" and r["formula"] == "A")


def ancestors(manifest, node):
    seen, todo = set(), [node]
    while todo:
        for parent in manifest["parent_map"].get(todo.pop(), []):
            if parent not in seen:
                seen.add(parent)
                todo.append(parent)
    return seen


def lineage():
    """Each mart and exposure with what it reaches upstream, read from the dbt manifest."""
    manifest = json.loads((TARGET / "manifest.json").read_text())
    nodes = [f"model.tx_flood.{m}" for m in MARTS] + ["exposure.tx_flood.texas_flood_dashboard"]
    rows = []
    for node in nodes:
        up = ancestors(manifest, node)

        def names(prefix):
            return sorted(u.split(".")[-1] for u in up if u.split(".")[-1].startswith(prefix))

        sources = sorted(u.split(".")[-1] for u in up if u.startswith("source."))
        seeds = sorted(u.split(".")[-1] for u in up if u.startswith("seed."))
        staging, intermediate = names("stg_"), names("int_")
        if node.startswith("exposure."):
            layers = [f"{len(sources)} sources", f"{len(staging)} staging models",
                      f"{len(intermediate)} intermediate models", f"{len(seeds)} seeds"]
        else:
            layers = [", ".join(sources) or "none (seed or generated)", ", ".join(staging) or "none",
                      ", ".join(intermediate) or "none", ", ".join(seeds) or "none"]
        rows.append([node.split(".")[-1], *layers])
    return rows


def suppression_table(rows, unit):
    table = md(["year", unit, "suppressed", "suppressed earned premium share", "suppressed net paid share"],
               [[y, f"{n:,}", f"{s:,}", f"{e or 0:.3%}", f"{p or 0:.3%}"] for y, n, s, e, p in rows])
    total, suppressed = sum(r[1] for r in rows), sum(r[2] for r in rows)
    return f"{table}\n\nTotal: **{suppressed:,}** of {total:,} {unit} suppressed."


def warning_impact(q):
    """Per year size of each unusual item, and what dropping it would do to the state loss ratio proxy."""
    def policies(column, limit):
        return q(f"""
            select year(policy_effective_date) as yr, count(*) filter (where {column} > {limit}),
                sum({column}) filter (where {column} > {limit}), sum({column}),
                max({column}) filter (where {column} > {limit})
            from stg_nfip__policies group by 1 order by 1""")

    def claims(column, condition, extreme):
        return q(f"""
            select year(loss_date) as yr, count(*) filter (where {column} {condition}),
                sum({column}) filter (where {column} {condition}), sum({column}),
                {extreme}({column}) filter (where {column} {condition})
            from stg_nfip__claims group by 1 order by 1""")

    # name, share base, rows by year. Claim items: (column, condition, extreme) drives table and impact alike.
    claim_items = {
        "Negative building paid": ("net building paid", "net_building_paid_usd", "< 0", "min"),
        "Negative contents paid": ("net contents paid", "net_contents_paid_usd", "< 0", "min"),
        "ICC paid above 30,000": ("net ICC paid", "net_icc_paid_usd", "> 30000", "max"),
    }
    premium_limit = 100000
    items = [
        ("Premium above 100,000", "premium, effective year", policies("total_premium_usd", premium_limit)),
        ("policyCount above 500", "policyCount, effective year", policies("policy_count", 500)),
        *[(name, f"{base}, loss year", claims(column, condition, extreme))
          for name, (base, column, condition, extreme) in claim_items.items()],
    ]
    # Ratio without each item, by publish year. policyCount does not enter the premium based ratio.
    state = {r[0]: (float(r[1]), float(r[2])) for r in q(
        "select calendar_year, total_net_paid_incl_icc_usd, earned_premium_proxy_a_usd from agg_state_year_exposure_loss")}
    large = dict(q(f"""select exposure_year, sum(earned_premium_proxy) from int_policy_year_exposure
        where total_premium_usd > {premium_limit} group by 1"""))

    def paid(column, condition):
        return dict(q(f"""select loss_year, sum({column}) from int_claim_loss_year
            where {column} {condition} group by 1"""))

    removed = {
        "Premium above 100,000": (large, "denominator"),
        **{name: (paid(column, condition), "numerator")
           for name, (_, column, condition, _extreme) in claim_items.items()},
    }
    impact = {}
    for name, (amounts, side) in removed.items():
        changes = []
        for year, (net, earned) in state.items():
            gone = float(amounts.get(year, 0))
            without = net / (earned - gone) if side == "denominator" else (net - gone) / earned
            changes.append((abs(without / (net / earned) - 1), abs(without - net / earned), year))
        impact[name] = max(changes)
    return items, impact


def main():
    require_raw()
    require_built(GATE1A_DB, "data_profile/gate1a/suppression_scenarios.csv")
    project = yaml.safe_load((ROOT / "dbt" / "dbt_project.yml").read_text(encoding="utf-8"))["vars"]
    ci_tests, ci = build("ci", select=["--full-refresh"])
    tests, dev = build("dev", select=["--full-refresh"])
    unit_status = [t["status"] for t in results() if t["unique_id"].startswith("unit_test.")]
    dbt("source", "freshness", "--target", "dev", ok=(0, 1))
    freshness = json.loads((TARGET / "sources.json").read_text())["results"]
    dbt("docs", "generate", "--target", "dev")
    run("sqlfluff", "lint", "dbt/models", "dbt/macros")
    staged, problems = reconcile_staging()
    inter, more = reconcile_intermediate()
    marts, last = reconcile_marts()
    if problems or more or last:
        raise SystemExit("\n".join(problems + more + last))

    with duckdb.connect(str(DEV_DB), read_only=True) as con:
        def q(sql):
            return con.execute(sql).fetchall()

        sizes = [[m, f"{q(f'select count(*) from {m}')[0][0]:,}"] for m in MARTS]
        items, impact = warning_impact(q)
        min_units, min_premium = project["suppress_min_unit_years"], project["suppress_min_earned_premium"]
        old_rule = f"term_start_units < {min_units} or earned_premium_proxy_a_usd < {min_premium}"
        county = q(f"""
            select calendar_year, count(*) filter (where county_fips != 'Unknown'),
                count(*) filter (where is_suppressed and county_fips != 'Unknown'),
                count(*) filter (where ({old_rule}) and data_status = 'has data' and county_fips != 'Unknown'),
                sum(earned_premium_proxy_a_usd) filter (where is_suppressed) / sum(earned_premium_proxy_a_usd),
                sum(total_net_paid_incl_icc_usd) filter (where is_suppressed) / sum(total_net_paid_incl_icc_usd),
                count(*) filter (where is_suppressed and county_fips = 'Unknown'),
                count(*) filter (where data_status = 'no data')
            from agg_county_year_exposure_loss group by 1 order by 1""")

        def suppression(mart):
            return q(f"""
                select calendar_year, count(*), count(*) filter (where is_suppressed),
                    sum(earned_premium_proxy_a_usd) filter (where is_suppressed) / sum(earned_premium_proxy_a_usd),
                    sum(total_net_paid_incl_icc_usd) filter (where is_suppressed) / sum(total_net_paid_incl_icc_usd)
                from {mart} group by 1 order by 1""")

        zone = suppression("agg_county_zone_year_exposure_loss")
        zone_year = suppression("agg_zone_year_exposure_loss")
        grid_proof = q("""
            select count(*), count(*) filter (where county_fips != 'Unknown'),
                count(distinct county_fips) filter (where county_fips != 'Unknown'), count(distinct calendar_year),
                count(*) filter (where county_fips = 'Unknown'), count(*) filter (where data_status = 'no data')
            from agg_county_year_exposure_loss""")[0]
        reasons = q("""
            select suppression_reason, count(*) filter (where county_fips != 'Unknown')
            from agg_county_year_exposure_loss where is_suppressed group by 1 order by 1""")
        counties = q("select count(*) from dim_county where county_fips != 'Unknown'")[0][0]
        state = q("""
            select calendar_year, earned_unit_years, earned_premium_proxy_a_usd, total_net_paid_incl_icc_usd,
                loss_ratio_proxy, loss_ratio_proxy_excl_icc, loss_ratio_proxy_excl_harvey, loss_ratio_proxy_formula_b,
                claim_frequency_per_100_unit_years, is_immature_paid_to_date, is_developing_paid_to_date,
                harvey_net_paid_usd, harvey_claim_count
            from agg_state_year_exposure_loss order by 1""")
        def period_totals(mart, key):
            return q(f"""
                select {key}, sum(earned_unit_years), sum(earned_premium_proxy_a_usd), sum(total_net_paid_incl_icc_usd),
                    sum(harvey_net_paid_usd), sum(claim_count)
                from {mart} group by 1 order by sum(earned_premium_proxy_a_usd) desc""")

        by_zone = period_totals("agg_zone_year_exposure_loss", "flood_zone_group")
        overall = period_totals("agg_state_year_exposure_loss", "'Texas'")
        vintages = q("select distinct claims_max_as_of_date, policies_max_as_of_date from agg_state_year_exposure_loss")[0]

    def share(part, whole):
        return "" if not part or not whole else f"{float(part) / float(whole):.3%}"

    def amount(value):
        return "0" if value is None else f"{value:,.0f}"

    first, final = project["publish_first_year"], project["publish_last_year"]
    summary, detail = [], []
    for name, base, rows in items:
        inside = [r for r in rows if r[0] is not None and first <= r[0] <= final]
        flagged = [r for r in rows if r[1]]
        count, total = sum(r[1] for r in inside), sum(r[2] or 0 for r in inside)
        whole = sum(r[3] or 0 for r in inside)
        worst = max((float(r[2]) / float(r[3]) for r in inside if r[1] and r[3]), key=abs, default=0)
        extreme = max((r[4] for r in flagged), key=abs, default=None)
        if name in impact:
            relative, points, year = impact[name]
            effect = f"{relative:.3%} ({points:.4f} points, {year})"
            verdict = "**material**" if relative >= project["materiality_threshold"] else "not material"
        else:
            effect, verdict = "none: not in the ratio", "not material"
        summary.append([name, base, f"{sum(r[1] for r in rows):,}", f"{count:,}", amount(total), share(total, whole),
                        f"{worst:.3%}", amount(extreme), effect, verdict])
        detail += [[name, r[0], f"{r[1]:,}", amount(r[2]), amount(r[3]), share(r[2], r[3]), amount(r[4])]
                   for r in flagged]

    new_total, old_total = sum(r[2] for r in county), sum(r[3] for r in county)
    total_rows, texas_rows, county_count, year_count, unknown_rows, empty = grid_proof
    grid = counties * (final - first + 1)
    if (county_count, year_count, texas_rows, total_rows) != (counties, final - first + 1, grid, grid + unknown_rows):
        raise SystemExit(f"county year grid is wrong: {grid_proof}")

    reference = gate1a_suppressed()
    if old_total + empty != reference:
        raise SystemExit(f"old rule gives {old_total + empty}, Gate 1A counted {reference}")

    harvey = next(r for r in state if r[0] == project["harvey_year"])
    harvey_note = (f"The {harvey[0]} state loss ratio proxy of {harvey[4]:.1f} includes ${harvey[11]:,.0f} net paid on "
                   f"claims dated August and September {harvey[0]} (Harvey period, {harvey[12]:,} claims). Excluding "
                   f"those claims it is {harvey[6]:.3f}.")
    # Ratios here follow mart_ratios() in dbt/macros/mart_measures.sql, applied to the period sums.
    def period_table(rows, label):
        premium, paid = sum(float(r[2]) for r in overall), sum(float(r[3]) for r in overall)
        return md([label, "earned unit years", "earned premium A", "premium share", "net paid incl ICC", "paid share",
                   "Harvey period paid", "loss ratio", "ex Harvey", "claims per 100 unit years"],
                  [[k, f"{u:,.0f}", f"{e:,.0f}", f"{float(e) / premium:.1%}", f"{p:,.0f}", f"{float(p) / paid:.1%}",
                    f"{h:,.0f}", f"{float(p) / float(e):.3f}", f"{float(p - h) / float(e):.3f}",
                    f"{100 * float(c) / float(u):.3f}"] for k, u, e, p, h, c in rows])

    count = lambda t: f"| {t['pass']} | {t['warn']} | {t['error'] + t['fail']} |"
    report = f"""# Gate 4 report: mart models

Local only. No Snowflake, Airflow, Power BI, push or remote. Generated by `scripts/run_gate4.py`.

## 1. Warning impact

Every row is kept and keeps its flags or warning test. Totals are publish years {first} to {final}. Share is of the
same year set's total for that column; "worst year" is the largest single-year share. "Max" is the largest magnitude
in any year. The last two columns drop the item and recompute the state loss ratio proxy by year.
**Materiality threshold (locked): any publish year moves by {project["materiality_threshold"]:.0%} or more, relatively.
No row is capped or removed.**

{md(["item", "share base", "rows, all years", "rows, publish", "amount", "share", "worst year", "max",
     "largest ratio change", "verdict"], summary)}

Negative amounts make negative shares. policyCount affects unit years and suppression, not the premium based ratio.

### By year

{md(["item", "year", "rows", "amount", "yearly total", "share", "max"], detail)}

## 2. Risk band

`risk_band` sits in `flood_zone_map.csv`, `dim_flood_zone`, the intermediate models and the zone marts. Each raw zone's
source meaning is in `dim_flood_zone.official_meaning` and `meaning_source`; the table is in section 2 of the Gate 3
report. Special flood hazard: A, AE, AH, AO, A99, AR, V, VE. Moderate and minimal: X. Undetermined: D. Unknown: Unknown.

## 3. Formula B

`int_policy_year_exposure.earned_premium_proxy_b`. Formula A stays the headline denominator. Formula B yearly totals
match Gate 1A (section 10).

## 4 to 7. Marts

{md(["model", "rows"], sizes)}

Term start units come from `int_term_start_county_zone_year`, joined after exposure and loss. The county-year mart
holds the full county grid; the other marts hold keys that have data. Zone marts carry `risk_band` beside the group.

State by year (loss ratios are proxies, paid to date). {harvey_note}

{md(["year", "earned unit years", "earned premium A", "net paid incl ICC", "Harvey period paid", "loss ratio",
     "ex ICC", "ex Harvey", "formula B", "claims per 100 unit years", "maturity"],
    [[y, f"{u:,.0f}", f"{e:,.0f}", f"{p:,.0f}", f"{h:,.0f}", f"{a:.3f}", f"{b:.3f}", f"{c:.3f}", f"{d:.3f}",
      f"{f:.3f}", "immature" if im else "developing" if dv else ""]
     for y, u, e, p, a, b, c, d, f, im, dv, h, _ in state])}

## Period totals, {first} to {final}

Sums over the publish years. Ratios are proxies, paid to date. Zone totals come from the zone-year mart, including
its suppressed rows, which keep exposure and paid measures.

{period_table(overall, "state")}

{period_table(by_zone, "flood zone group")}

## 8. Suppression (earned unit years < {min_units:,} or Formula A earned premium < ${min_premium:,})

Rows with data only can be suppressed. Shares are of state totals including Unknown county.

### County-year row count

| measure | value |
|---|---|
| Texas counties | {county_count} |
| publish years | {year_count} |
| county x year rows, Unknown aside | {texas_rows:,} = {county_count} x {year_count} |
| Unknown county rows with data | {unknown_rows} |
| total mart rows | {total_rows:,} = {texas_rows:,} + {unknown_rows} |
| `no data` rows (zero measures, null ratios, not suppressed) | {empty} |

`assert_county_year_grid_is_complete` checks the grid on both targets.

### County-year, Unknown county excluded from counts

{md(["year", "county rows", "no data", "suppressed", "suppressed, old term start rule",
     "suppressed earned premium share", "suppressed net paid share"],
    [[y, n, nd, s, o, f"{e or 0:.3%}", f"{p or 0:.3%}"] for y, n, s, o, e, p, _, nd in county])}

Total suppressed: **{new_total:,}**. Unknown county rows suppressed: {sum(r[6] for r in county)}.

Against the Gate 1A count of {reference:,} (old rule, which also counted the {empty} empty county-years):
old rule on rows with data {old_total:,} + {empty} = {old_total + empty:,}. The new rule suppresses {new_total:,} rows with
data and does not count empty ones.

County-year reasons:

{md(["reason", "rows"], [[r, f"{n:,}"] for r, n in reasons])}

### Zone-year

{suppression_table(zone_year, "rows")}

### County x grouped zone x year

{suppression_table(zone, "cells")}

Suppressed rows keep exposure and paid measures and stay inside state totals. All seven ratio measures are null.
The state-year mart is not suppressed.

## 9. Immaturity and data dates

`is_immature_paid_to_date` marks {project['immature_loss_year']}; `is_developing_paid_to_date` marks
{project['developing_loss_year']}. Other years carry neither flag, which does not mean they are final. Every aggregate
mart row carries `claims_max_as_of_date` ({vintages[0]}) and `policies_max_as_of_date` ({vintages[1]}), so an extract
keeps its dates.

## 10 to 12. Tests, lineage, reconciliation

| target | pass | warn | error |
|---|---|---|---|
| dev {count(dev)}
| ci {count(ci)}

dbt unit tests: {len(unit_status)}, of which {unit_status.count("pass")} pass. Contracts enforced on all
{len(MARTS)} marts. sqlfluff passes on `dbt/models`; macro files are skipped, the mart SQL is linted through the models.
Source freshness: {", ".join(f"{r['unique_id'].rsplit('.', 1)[1]} {r['status']}" for r in freshness)}.

Lineage from `dbt docs generate` (manifest):

{md(["node", "sources", "staging", "intermediate", "seeds"], lineage())}

`texas_flood_dashboard` is a dbt exposure for a Power BI dashboard that is **not built**.

Reconciliation, all with 0 differences: staging to raw {len(staged)} comparisons; intermediate to raw and Gate 1A
{len(inter)}; marts to raw, to Gate 1A and to each other {len(marts)} (`gate4_reconciliation.csv`).

## Limits

- Loss ratios are paid-to-date proxies on modelled premium, not actuarial loss ratios.
- Ex Harvey removes August and September 2017 claims from the numerator only; premium is unchanged.
- Average net paid per claim counts claims with zero or negative payment.
- County and zone on claims and policies come from different fields, so cell ratios are approximate.
- `ci` runs on tiny fixtures: every cell with data there is under a threshold, so present-ratio tests only bite on
  dev and on the unsuppressed state mart.

## Decisions needing approval

1. Snowflake trial.
2. Push (no remote exists).
"""
    (ROOT / "docs" / "gate4_report.md").write_text(report, encoding="utf-8", newline="\n")
    print("docs/gate4_report.md")

    # Hand written docs repeat these figures. Checked after the report is written, so the new values can be read there.
    harvey_figures = (f"{harvey[4]:.1f}", f"${harvey[11]:,.0f}", f"{harvey[6]:.3f}")
    _, _, premium, paid, harvey_paid, _ = overall[0]
    period_figures = (f"{float(paid) / float(premium):.3f}", f"{float(paid - harvey_paid) / float(premium):.3f}")
    wanted = {path: harvey_figures for path in ("docs/metric_dictionary.md", "docs/gate1a_report.md",
                                                "dbt/models/marts/_exposures.yml")}
    wanted |= {path: harvey_figures + period_figures
               for path in ("README.md", "docs/owner_guide.md", "docs/interview_walkthrough.md")}
    missing = [f"{path}: {figure}" for path, figures in wanted.items()
               for figure in figures if figure not in (ROOT / path).read_text(encoding="utf-8")]
    if missing:
        raise SystemExit("docs do not show these mart figures:\n" + "\n".join(missing))
    stale = [r["unique_id"] for r in freshness if r["status"] not in ("pass", "warn")]
    if stale:
        raise SystemExit(f"source freshness failed: {stale}")


if __name__ == "__main__":
    main()
