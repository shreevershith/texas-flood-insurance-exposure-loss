"""Build dbt/seeds/tx_county.csv from the Census 2020 county code file in seeds/.

Source:  https://www2.census.gov/geo/docs/reference/codes2020/cou/st48_tx_cou2020.txt
Vintage: 2020 (server Last-Modified 2023-02-17). Retrieved: 2026-12-31 (UTC).
"""
import csv
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "seeds" / "st48_tx_cou2020.txt"
SOURCE_SHA256 = "c6db038bc0fab0a141e57892fcfbce6d1c0e47ae888bdb0be0e9437af0ecc0ec"


def main():
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise SystemExit("Census source file does not match the recorded checksum")
    rows = list(csv.DictReader(data.decode("utf-8").splitlines(), delimiter="|"))
    counties = [(r["STATEFP"] + r["COUNTYFP"], r["COUNTYNAME"]) for r in rows]
    if len(counties) != 254 or len({c for c, _ in counties}) != 254:
        raise SystemExit(f"expected 254 distinct Texas counties, got {len(counties)}")
    with open(ROOT / "dbt" / "seeds" / "tx_county.csv", "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(["county_fips", "county_name"])
        out.writerows(sorted(counties))
        out.writerow(["Unknown", "Unknown"])
    print("dbt/seeds/tx_county.csv: 254 counties + Unknown")


if __name__ == "__main__":
    main()
