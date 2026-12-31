"""Run sql_gate1a/ against the Gate 1A DuckDB file, one CSV per query in data_profile/gate1a/."""
from load_duckdb import require_built
from load_gate1a import DB
from profile_day0 import OUT, ROOT, run

if __name__ == "__main__":
    require_built(DB)
    run(DB, ROOT / "sql_gate1a", OUT / "gate1a")
