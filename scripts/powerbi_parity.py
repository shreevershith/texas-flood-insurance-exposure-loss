"""DAX-equivalent parity checks from Snowflake mart aggregates."""
import csv
from pathlib import Path
PATH=Path(__file__).resolve().parents[1]/"powerbi/parity/expected_metrics.csv"
def rows():
    with PATH.open(newline="") as f: return list(csv.DictReader(f))
def metrics(r):
    premium=float(r["earned_premium_proxy_a_usd"]); premium_b=float(r["earned_premium_proxy_b_usd"])
    paid=float(r["total_net_paid_incl_icc_usd"]); paid_ex=float(r["total_net_paid_excl_icc_usd"])
    harvey=float(r["harvey_net_paid_usd"]); claims=float(r["claim_count"]); units=float(r["earned_unit_years"])
    return {
      "loss_ratio_proxy": paid/premium,
      "loss_ratio_proxy_excl_icc": paid_ex/premium,
      "loss_ratio_proxy_excl_harvey": (paid-harvey)/premium,
      "loss_ratio_proxy_formula_b": paid/premium_b,
      "claim_frequency_per_100_unit_years": 100*claims/units,
      "avg_net_paid_per_claim_usd": paid/claims,
      "net_paid_per_unit_year_usd": paid/units,
    }
if __name__=="__main__":
    for r in rows():
        m=metrics(r); print(r["scope"],r["calendar_year"],round(m["loss_ratio_proxy"],6),round(m["loss_ratio_proxy_excl_harvey"],6))
