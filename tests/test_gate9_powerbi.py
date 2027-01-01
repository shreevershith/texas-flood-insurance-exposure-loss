"""Gate 9 Power BI checks: DAX parity, PBIR structure, theme, preview honesty.

These tests validate everything that can be validated on Linux. They do not
prove a Power BI Desktop refresh or render, which needs Windows.
"""

import json
import re
import unittest
from pathlib import Path

from scripts.powerbi_parity import county_zone_rows, metrics, rows

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "powerbi/TexasFlood/TexasFlood.Report"
MODEL_TABLES = ROOT / "powerbi/TexasFlood/TexasFlood.SemanticModel/definition/tables"
ALLOWED_VISUAL_TYPES = {
    "card", "slicer", "textbox", "clusteredColumnChart", "barChart",
    "lineChart", "tableEx",
}


def model_fields():
    """Map table name to its measure and column names, parsed from TMDL."""
    fields = {}
    for path in MODEL_TABLES.glob("*.tmdl"):
        text = path.read_text()
        table = re.search(r"^table (\S+)", text, re.M).group(1)
        measures = set(re.findall(r"^\tmeasure '([^']+)'", text, re.M))
        columns = set(re.findall(r"^\tcolumn (\S+)", text, re.M))
        fields[table] = {"Measure": measures, "Column": columns}
    return fields


def report_visuals():
    pages_meta = json.loads((REPORT / "definition/pages/pages.json").read_text())
    visuals = {}
    for page_name in pages_meta["pageOrder"]:
        page_dir = REPORT / "definition/pages" / page_name
        page = json.loads((page_dir / "page.json").read_text())
        assert page["name"] == page_name
        visuals[page_name] = [
            json.loads(p.read_text())
            for p in sorted((page_dir / "visuals").glob("*/visual.json"))
        ]
    return pages_meta, visuals


class Gate9(unittest.TestCase):
    def test_dax_equivalent_parity(self):
        for r in rows():
            m = metrics(r)
            self.assertAlmostEqual(
                m["loss_ratio_proxy"], float(r["loss_ratio_proxy"]), places=9)
            self.assertAlmostEqual(
                m["loss_ratio_proxy_excl_harvey"],
                float(r["loss_ratio_proxy_excl_harvey"]), places=9)

    def test_county_zone_parity(self):
        data = county_zone_rows()
        counties = [r for r in data if r["scope"] == "county"]
        zones = [r for r in data if r["scope"] == "zone_group"]
        self.assertEqual(len(counties), 8)
        self.assertGreaterEqual(len(zones), 7)
        for r in data:
            m = metrics(r)
            self.assertAlmostEqual(
                m["loss_ratio_proxy"], float(r["loss_ratio_proxy"]), places=9)
            self.assertAlmostEqual(
                m["loss_ratio_proxy_excl_harvey"],
                float(r["loss_ratio_proxy_excl_harvey"]), places=9)
            self.assertAlmostEqual(
                m["net_paid_excl_harvey_usd"],
                float(r["net_paid_excl_harvey_usd"]), places=4)
            self.assertAlmostEqual(
                m["claim_frequency_per_100_unit_years"],
                float(r["claim_frequency_per_100_unit_years"]), places=9)
        # County ranking in the preview is by net paid excluding Harvey period.
        ranked = sorted(
            counties,
            key=lambda r: metrics(r)["net_paid_excl_harvey_usd"], reverse=True)
        self.assertEqual(ranked[0]["name"], "Harris County")
        self.assertAlmostEqual(
            metrics(ranked[0])["net_paid_excl_harvey_usd"],
            1142807979.76, places=2)
        hays = next(r for r in counties if r["name"] == "Hays County")
        self.assertAlmostEqual(
            metrics(hays)["loss_ratio_proxy_excl_harvey"], 4.121166, places=6)

    def test_harvey_context_values(self):
        r = [x for x in rows()
             if x["scope"] == "state" and x["calendar_year"] == "2017"][0]
        self.assertAlmostEqual(
            float(r["harvey_net_paid_usd"]), 9052743322.69, places=2)
        self.assertAlmostEqual(
            metrics(r)["loss_ratio_proxy"], 26.10808203815511, places=9)
        self.assertAlmostEqual(
            metrics(r)["loss_ratio_proxy_excl_harvey"], 0.0457052977, places=9)

    def test_pbip_files_and_no_account_identifier(self):
        files = list((ROOT / "powerbi").rglob("*"))
        text = "\n".join(
            p.read_text(errors="ignore") for p in files
            if p.is_file() and p.suffix in
            {".tmdl", ".json", ".pbip", ".pbir", ".pbism", ".platform", ".csv", ".md"})
        self.assertIn("Loss Ratio Proxy", text)
        self.assertIn("SnowflakeServer", text)
        # GUID lineage tags can contain account-shaped segments by chance.
        text = re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "", text, flags=re.I)
        self.assertNotRegex(text.lower(), r"\b[a-z]{3}\d{5}\b")
        self.assertNotRegex(text.lower(), r"\b[a-z]{6}-[a-z]{3}\d{5}\b")
        for extra in ("docs/gate9_report.md", "scripts/build_powerbi_preview.py"):
            body = (ROOT / extra).read_text().lower()
            self.assertNotRegex(body, r"\b[a-z]{3}\d{5}\b")
            self.assertNotRegex(body, r"\b[a-z]{6}-[a-z]{3}\d{5}\b")

    def test_suppression_and_immaturity_columns_present(self):
        text = (MODEL_TABLES / "FactCountyZoneYear.tmdl").read_text()
        for c in ["is_suppressed", "suppression_reason",
                  "is_immature_paid_to_date", "is_developing_paid_to_date"]:
            self.assertIn(c, text)

    def test_net_paid_excl_harvey_measures_exist(self):
        fields = model_fields()
        expected = {
            "FactStateYear": "Net Paid Excl Harvey",
            "FactCountyYear": "CountyYear Net Paid Excl Harvey",
            "FactCountyZoneYear": "CountyZoneYear Net Paid Excl Harvey",
            "FactZoneYear": "ZoneYear Net Paid Excl Harvey",
        }
        for table, measure in expected.items():
            self.assertIn(measure, fields[table]["Measure"])

    def test_pbir_json_structure_and_bindings(self):
        # Every JSON file in the report parses.
        for path in REPORT.rglob("*.json"):
            json.loads(path.read_text())
        json.loads((ROOT / "powerbi/TexasFlood/TexasFlood.pbip").read_text())
        pages_meta, visuals = report_visuals()
        self.assertEqual(
            pages_meta["pageOrder"], ["overview", "county_zone", "methods"])
        fields = model_fields()
        seen_types = set()
        for page_name, page_visuals in visuals.items():
            self.assertGreaterEqual(len(page_visuals), 4, page_name)
            names = [v["name"] for v in page_visuals]
            self.assertEqual(len(names), len(set(names)), page_name)
            for v in page_visuals:
                pos = v["position"]
                self.assertGreaterEqual(pos["x"], 0)
                self.assertGreaterEqual(pos["y"], 0)
                self.assertLessEqual(pos["x"] + pos["width"], 1280, v["name"])
                self.assertLessEqual(pos["y"] + pos["height"], 720, v["name"])
                vtype = v["visual"]["visualType"]
                seen_types.add(vtype)
                self.assertIn(vtype, ALLOWED_VISUAL_TYPES, v["name"])
                query = v["visual"].get("query")
                if vtype == "textbox":
                    paras = v["visual"]["objects"]["general"][0]["properties"]["paragraphs"]
                    self.assertTrue(paras)
                    continue
                self.assertIsNotNone(query, v["name"])
                for bucket in query["queryState"].values():
                    for proj in bucket["projections"]:
                        (kind, spec), = proj["field"].items()
                        entity = spec["Expression"]["SourceRef"]["Entity"]
                        prop = spec["Property"]
                        self.assertIn(entity, fields, v["name"])
                        self.assertIn(prop, fields[entity][kind],
                                      f"{v['name']}: {entity}.{prop}")
                # Data visuals carry a human title, not a raw measure name.
                title = v["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"]
                title_text = title["expr"]["Literal"]["Value"].strip("'")
                self.assertGreaterEqual(len(title_text.split()), 2, v["name"])
        # The redesign actually uses cards, slicers, charts, a table, text.
        self.assertTrue(
            {"card", "slicer", "textbox", "clusteredColumnChart", "barChart",
             "lineChart", "tableEx"} <= seen_types)

    def test_report_text_carries_caveats(self):
        _, visuals = report_visuals()
        text = json.dumps(visuals)
        for phrase in ["26.108", "0.046", "$9.053B", "Harvey period",
                       "Suppression", "immature", "developing",
                       "2026-11-16", "2026-12-12", "OpenFEMA"]:
            self.assertIn(phrase, text)

    def test_custom_theme_registered(self):
        report = json.loads((REPORT / "definition/report.json").read_text())
        custom = report["themeCollection"]["customTheme"]
        self.assertEqual(custom["type"], "RegisteredResources")
        self.assertEqual(custom["name"], "TexasFloodTheme.json")
        theme_path = (REPORT / "StaticResources/RegisteredResources"
                      / custom["name"])
        theme = json.loads(theme_path.read_text())
        self.assertEqual(theme["name"], "TexasFloodTheme")
        packages = {pkg["name"]: pkg for pkg in report["resourcePackages"]}
        self.assertEqual(packages["SharedResources"]["items"][0]["type"], "BaseTheme")
        self.assertEqual(packages["RegisteredResources"]["items"][0]["name"], "TexasFloodTheme.json")
        self.assertEqual(packages["RegisteredResources"]["items"][0]["type"], "CustomTheme")
        self.assertGreaterEqual(len(theme["dataColors"]), 6)
        self.assertIn("textClasses", theme)
        self.assertIn("visualStyles", theme)

    def test_pbip_required_metadata_and_guid_lineage(self):
        project = ROOT / "powerbi/TexasFlood"
        required = [
            "TexasFlood.pbip",
            "TexasFlood.Report/.platform",
            "TexasFlood.Report/definition.pbir",
            "TexasFlood.Report/definition/version.json",
            "TexasFlood.Report/definition/report.json",
            "TexasFlood.Report/definition/pages/pages.json",
            "TexasFlood.SemanticModel/.platform",
            "TexasFlood.SemanticModel/definition.pbism",
            "TexasFlood.SemanticModel/definition/database.tmdl",
            "TexasFlood.SemanticModel/definition/model.tmdl",
            "TexasFlood.SemanticModel/definition/expressions.tmdl",
            "TexasFlood.SemanticModel/definition/relationships.tmdl",
        ]
        for rel in required:
            self.assertTrue((project / rel).exists(), rel)
        pbism = json.loads((project / "TexasFlood.SemanticModel/definition.pbism").read_text())
        self.assertIn("$schema", pbism)
        self.assertTrue(pbism["settings"]["qnaEnabled"])
        guid = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
        tags = []
        for path in (project / "TexasFlood.SemanticModel/definition").rglob("*.tmdl"):
            tags += re.findall(r"lineageTag: (\S+)", path.read_text())
        self.assertGreater(len(tags), 100)
        self.assertTrue(all(guid.match(t) for t in tags), tags)
        self.assertEqual(len(tags), len(set(tags)))
        _, visuals = report_visuals()
        for page_visuals in visuals.values():
            for v in page_visuals:
                self.assertNotIn("title", v["visual"].get("objects", {}), v["name"])
                if v["visual"]["visualType"] == "textbox":
                    self.assertEqual(v["visual"]["query"], {"queryState": {}})

    def test_preview_is_labeled_and_sized(self):
        script = (ROOT / "scripts/build_powerbi_preview.py").read_text()
        self.assertIn("not a Power BI Desktop render", script)
        png = ROOT / "docs/assets/powerbi_preview.png"
        self.assertTrue(png.exists())
        header = png.read_bytes()[:24]
        self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
        width = int.from_bytes(header[16:20], "big")
        height = int.from_bytes(header[20:24], "big")
        self.assertGreaterEqual(width, 1920)
        self.assertGreaterEqual(height, 1200)


if __name__ == "__main__":
    unittest.main()
