"""Run every generator twice and compare file hashes. Writes docs/generation_hashes.txt."""
import subprocess
import sys

from extract_openfema import ROOT, sha256
from load_duckdb import require_raw

STEPS = ["build_seeds", "load_duckdb", "profile_day0", "report_day0", "load_gate1a", "profile_gate1a", "report_gate1a"]


def outputs():
    paths = [*ROOT.glob("data_profile/*.csv"), *ROOT.glob("data_profile/gate1a/*.csv"), ROOT / "dbt" / "seeds" / "tx_county.csv",
             ROOT / "docs" / "day0_profile_report.md", ROOT / "docs" / "gate1a_report.md"]
    return {p.relative_to(ROOT).as_posix(): sha256(p) for p in sorted(paths)}


def generate():
    for step in STEPS:
        print(step, flush=True)
        subprocess.run([sys.executable, str(ROOT / "scripts" / f"{step}.py")], check=True, stdout=subprocess.DEVNULL)
    return outputs()


def main():
    require_raw()
    first, second = generate(), generate()
    names = sorted(first.keys() | second.keys())
    different = [k for k in names if first.get(k) != second.get(k)]
    lines = [f"{'DIFF' if k in different else 'SAME'}  {first.get(k)}  {second.get(k)}  {k}" for k in names]
    header = f"# run1 sha256, run2 sha256, file. {len(names)} files, {len(different)} different."
    (ROOT / "docs" / "generation_hashes.txt").write_text("\n".join([header, *lines]) + "\n", newline="\n")
    print(header)
    if different:
        raise SystemExit(f"not reproducible: {different}")


if __name__ == "__main__":
    main()
