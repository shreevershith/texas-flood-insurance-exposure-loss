"""DAX-equivalent parity checks from Snowflake mart aggregates.

Two committed aggregate extracts, both queried read-only from the Snowflake
MARTS schema (no account identifier or secret is stored here):

- ``powerbi/parity/expected_metrics.csv``: state loss years 2015-2025 plus
  Harris County 2017, one row per year.
- ``powerbi/parity/county_zone_metrics.csv``: 2015-2025 totals for the eight
  counties with the most net paid excluding Harvey period claims, and for
  each main flood zone group (plus Unknown). Ratios are recomputed from the
  additive columns, exactly as the DAX measures divide summed measures.
"""

import csv
from pathlib import Path

PARITY_DIR = Path(__file__).resolve().parents[1] / "powerbi" / "parity"
PATH = PARITY_DIR / "expected_metrics.csv"
COUNTY_ZONE_PATH = PARITY_DIR / "county_zone_metrics.csv"


def rows():
    with PATH.open(newline="") as f:
        return list(csv.DictReader(f))


def county_zone_rows():
    with COUNTY_ZONE_PATH.open(newline="") as f:
        return list(csv.DictReader(f))


def metrics(r):
    premium = float(r["earned_premium_proxy_a_usd"])
    paid = float(r["total_net_paid_incl_icc_usd"])
    harvey = float(r["harvey_net_paid_usd"])
    claims = float(r["claim_count"])
    units = float(r["earned_unit_years"])
    result = {
        "loss_ratio_proxy": paid / premium,
        "loss_ratio_proxy_excl_harvey": (paid - harvey) / premium,
        "net_paid_excl_harvey_usd": paid - harvey,
        "claim_frequency_per_100_unit_years": 100 * claims / units,
        "avg_net_paid_per_claim_usd": paid / claims if claims else None,
        "net_paid_per_unit_year_usd": paid / units,
    }
    # State-year extract also carries the formula B and ex-ICC sensitivities.
    if r.get("earned_premium_proxy_b_usd"):
        result["loss_ratio_proxy_formula_b"] = paid / float(
            r["earned_premium_proxy_b_usd"]
        )
    if r.get("total_net_paid_excl_icc_usd"):
        result["loss_ratio_proxy_excl_icc"] = (
            float(r["total_net_paid_excl_icc_usd"]) / premium
        )
    return result


if __name__ == "__main__":
    for r in rows():
        m = metrics(r)
        print(
            r["scope"],
            r["calendar_year"],
            round(m["loss_ratio_proxy"], 6),
            round(m["loss_ratio_proxy_excl_harvey"], 6),
        )
    for r in county_zone_rows():
        m = metrics(r)
        print(
            r["scope"],
            r["name"],
            r["period"],
            round(m["net_paid_excl_harvey_usd"], 2),
            round(m["loss_ratio_proxy_excl_harvey"], 6),
            round(m["claim_frequency_per_100_unit_years"], 6),
        )
