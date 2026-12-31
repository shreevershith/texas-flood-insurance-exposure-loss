"""Build data_raw/gate1a.duckdb from the canonical batches. Raw values are not changed."""
import json

import duckdb

from load_duckdb import ROOT, parquet_glob, require_raw

DB = ROOT / "data_raw" / "gate1a.duckdb"


def main():
    require_raw()
    canonical = json.loads((ROOT / "docs" / "manifest.json").read_text())["canonical"]
    policy_files = [parquet_glob(canonical["policies"], "policies")]
    if "policies_pre2014" in canonical:
        policy_files.append(parquet_glob(canonical["policies_pre2014"], "policies_pre2014"))
    with duckdb.connect(str(DB)) as con:
        quoted = ",".join(f"'{f}'" for f in policy_files)
        con.execute(f"create or replace table raw_policies as select * from read_parquet([{quoted}], union_by_name=true)")
        con.execute(f"create or replace table raw_claims as select * from read_parquet('{parquet_glob(canonical['claims'], 'claims')}', union_by_name=true)")
        seed = str(ROOT / "dbt" / "seeds" / "tx_county.csv").replace("'", "''")
        con.execute(f"create or replace table county_ref as select * from read_csv('{seed}', header=true, all_varchar=true)")
        for table in ("raw_policies", "raw_claims", "county_ref"):
            print(table, con.execute(f"select count(*), count(distinct {'county_fips' if table == 'county_ref' else 'id'}) from {table}").fetchone())


if __name__ == "__main__":
    main()
