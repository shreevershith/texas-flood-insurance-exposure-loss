"""Day 0 gate checks. Run: python tests/test_day0.py (exits non-zero on failure)."""
import json
import re
import subprocess
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from extract_openfema import sha256  # noqa: E402
from load_duckdb import DB, require_built, require_raw  # noqa: E402

SECRET = re.compile(
    r"AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{30,}|sk-[A-Za-z0-9_-]{30,}"
    r"|(?i:(password|secret|token|api_key)\s*[:=]\s*['\"][^'\"]{8,}['\"])"
)


def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)
    return ok


def main():
    require_raw()
    require_built(DB)
    manifest = json.loads((ROOT / "docs" / "day0_manifest.json").read_text())
    con = duckdb.connect(str(DB), read_only=True)
    results = []
    for name, d in manifest["datasets"].items():
        files = [f for p in d["partitions"] for f in p["files"]]
        folder = ROOT / "data_raw" / manifest["run_id"] / name
        rows = con.execute(f"select count(*) from raw_{name}").fetchone()[0]
        results.append(check(f"{name}: manifest rows {d['rows']} = DuckDB rows {rows}", rows == d["rows"]))
        results.append(check(f"{name}: partition and file rows sum to total",
                             sum(p["rows"] for p in d["partitions"]) == sum(f["rows"] for f in files) == d["rows"]))
        results.append(check(f"{name}: API count before and after equal extracted rows",
                             d["api_count_before"] == d["api_count_after"] == d["rows"]))
        results.append(check(f"{name}: dataset refresh stamp unchanged during extract",
                             d["dataset_last_refresh_before"] == d["dataset_last_refresh_after"]
                             and d["refresh_predates_extract"]))
        results.append(check(f"{name}: {len(files)} files on disk, none extra",
                             sorted(p.name for p in folder.glob("*")) == sorted(f["file"] for f in files)))
        bad = [f["file"] for f in files
               if sha256(folder / f["file"]) != f.get("sha256")]
        results.append(check(f"{name}: checksums recorded and match ({len(bad)} bad)", not bad))
    recon = manifest["datasets"]["claims"].get("reconciliation", {})
    results.append(check("claims: reconciliation with API recorded and passed", recon.get("passed") is True))
    listed = subprocess.run(["git", "ls-files", "--others", "--cached", "--exclude-standard"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    listed = [p for p in listed if p]
    results.append(check("git sees no raw data, database or profile extract",
                         not [p for p in listed if p.endswith((".parquet", ".duckdb"))
                              or (p.startswith(("data_raw/", "data_profile/")) and not p.endswith(".gitkeep"))]))
    hits = [p for p in listed if p != "tests/test_day0.py"
            and SECRET.search((ROOT / p).read_text(encoding="utf-8", errors="ignore"))]
    results.append(check(f"no secret patterns in {len(listed)} repo files {hits}", not hits))
    if not all(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
