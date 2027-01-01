import unittest
from pathlib import Path
from scripts.powerbi_parity import rows,metrics
ROOT=Path(__file__).resolve().parents[1]
class Gate9(unittest.TestCase):
    def test_dax_equivalent_parity(self):
        for r in rows():
            m=metrics(r)
            self.assertAlmostEqual(m["loss_ratio_proxy"],float(r["loss_ratio_proxy"]),places=9)
            self.assertAlmostEqual(m["loss_ratio_proxy_excl_harvey"],float(r["loss_ratio_proxy_excl_harvey"]),places=9)
    def test_harvey_context_values(self):
        r=[x for x in rows() if x["scope"]=="state" and x["calendar_year"]=="2017"][0]
        self.assertAlmostEqual(float(r["harvey_net_paid_usd"]),9052743322.69,places=2)
        self.assertAlmostEqual(metrics(r)["loss_ratio_proxy"],26.10808203815511,places=9)
    def test_pbip_files_and_no_account_identifier(self):
        files=list((ROOT/"powerbi").rglob("*"))
        text="\n".join(p.read_text(errors="ignore") for p in files if p.is_file() and p.suffix in {".tmdl",".json",".pbip",".pbir",".pbism",".platform"})
        self.assertIn("Loss Ratio Proxy",text); self.assertIn("SnowflakeServer",text)
        self.assertNotIn("nac61332",text.lower()); self.assertNotIn("iquocep",text.lower())
    def test_suppression_and_immaturity_columns_present(self):
        text=(ROOT/"powerbi/TexasFlood/TexasFlood.SemanticModel/definition/tables/FactCountyZoneYear.tmdl").read_text()
        for c in ["is_suppressed","suppression_reason","is_immature_paid_to_date","is_developing_paid_to_date"]: self.assertIn(c,text)
if __name__=="__main__": unittest.main()
