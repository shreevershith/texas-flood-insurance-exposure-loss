"""Reconcile the dbt staging tables to the canonical raw batches. Exits non-zero on any unexplained difference.

Writes docs/gate2_reconciliation.csv. Raw totals are read straight from the parquet pages, not through dbt.
"""
import csv
import json
import re

import duckdb

from load_duckdb import ROOT, parquet_glob, require_built, require_raw

DEV_DB = ROOT / "data_raw" / "dbt_dev.duckdb"
OUT = ROOT / "docs" / "gate2_reconciliation.csv"

# measure: (expression over the raw pages, expression over the staging table)
NET = ["netBuildingPaymentAmount", "netContentsPaymentAmount", "netIccPaymentAmount"]
SPECS = {
    "policies": {
        "year": ("year(policyEffectiveDate)", "year(policy_effective_date)"),
        "measures": {
            "rows": ("count(*)", "count(*)"),
            "total_premium_usd": ("sum(totalInsurancePremiumOfThePolicy)::bigint", "sum(total_premium_usd)::bigint"),
            "policy_count": ("sum(policyCount)::bigint", "sum(policy_count)::bigint"),
        },
    },
    "claims": {
        "year": ("year(dateOfLoss)", "year(loss_date)"),
        "measures": {
            "rows": ("count(*)", "count(*)"),
            "net_building_paid_usd": (f"sum({NET[0]}::decimal(18,2))", "sum(net_building_paid_usd)"),
            "net_contents_paid_usd": (f"sum({NET[1]}::decimal(18,2))", "sum(net_contents_paid_usd)"),
            "net_icc_paid_usd": (f"sum({NET[2]}::decimal(18,2))", "sum(net_icc_paid_usd)"),
            "total_net_paid_usd": (
                "sum(" + " + ".join(f"coalesce({c}::decimal(18,2), 0)" for c in NET) + ")",
                "sum(total_net_paid_usd)",
            ),
        },
    },
}


def by_year(con, table, year, sums):
    return {r[0]: r[1:] for r in con.execute(f"select {year}, {', '.join(sums)} from {table} group by 1").fetchall()}


def compare(rows, problems, check, expected, actual, measures):
    """Append one row per year and measure to rows, and each mismatch to problems."""
    empty = [None] * len(measures)
    for year in sorted(expected.keys() | actual.keys(), key=str):
        for measure, a, b in zip(measures, expected.get(year, empty), actual.get(year, empty)):
            rows.append([check, year, measure, a, b, 0 if a == b else (b or 0) - (a or 0)])
            if a != b:
                problems.append(f"{check} {year} {measure}: expected {a} got {b}")


def metadata_problems(manifest):
    """The batch ids and vintages typed into _sources.yml must match the manifest."""
    yml = (ROOT / "dbt" / "models" / "staging" / "_sources.yml").read_text()
    problems = []
    for dataset, run in manifest["canonical"].items():
        batch = next(b for b in manifest["batches"] if (b["run_id"], b["dataset"]) == (run, dataset))
        block = yml.split(f"- name: {dataset}\n")[1].split("\n      - name:")[0]
        vintage = batch["max_asOfDate"][:10]
        if re.findall(r'max_as_of_date: "([^"]+)"', block) != [vintage]:
            problems.append(f"{dataset}: _sources.yml max_as_of_date is not {vintage}")
        project = (ROOT / "dbt" / "dbt_project.yml").read_text()
        if f'{dataset}_batch: "{run}"' not in project:
            problems.append(f"{dataset}: dbt_project.yml var does not name batch {run}")
    return problems


def reconcile():
    """Write the comparison CSV. Return its rows and a list of problems (empty when everything matches)."""
    require_raw()
    require_built(DEV_DB)
    manifest = json.loads((ROOT / "docs" / "manifest.json").read_text())
    problems = metadata_problems(manifest)
    rows = []
    with duckdb.connect(str(DEV_DB), read_only=True) as con:
        for dataset, spec in SPECS.items():
            source = f"read_parquet('{parquet_glob(manifest['canonical'][dataset], dataset)}', union_by_name=true)"
            raw_sums, staged_sums = zip(*spec["measures"].values())
            raw = by_year(con, source, spec["year"][0], raw_sums)
            staged = by_year(con, f"stg_nfip__{dataset}", spec["year"][1], staged_sums)
            compare(rows, problems, dataset, raw, staged, spec["measures"])
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["dataset", "year", "measure", "raw", "staging", "difference"])
        out.writerows(rows)
    print(f"{len(rows)} year and measure comparisons, {len(problems)} problems")
    return rows, problems


def main():
    _, problems = reconcile()
    if problems:
        raise SystemExit("\n".join(problems))


if __name__ == "__main__":
    main()
