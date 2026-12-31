"""Check that every relative link and anchor in the repository's Markdown files resolves. No network access.

    python scripts/check_doc_links.py
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def slug(heading):
    """The anchor GitHub gives a heading."""
    text = re.sub(r"[`*]", "", heading.strip().lower())
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def without_code(path):
    return re.sub(r"^```.*?^```", "", path.read_text(encoding="utf-8"), flags=re.M | re.S)


def main():
    listed = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "*.md"],
                            cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    checked, broken = 0, []
    for name in listed:
        source = ROOT / name
        for target in re.findall(r"\]\(([^)\s]+)\)", without_code(source)):
            if re.match(r"[a-z]+:", target):
                continue
            checked += 1
            path, _, anchor = target.partition("#")
            dest = source.parent / path if path else source
            if not dest.exists():
                broken.append(f"{name}: {target} (missing file)")
            elif anchor and anchor not in {slug(h) for h in re.findall(r"^#{1,6} (.+)$", without_code(dest), re.M)}:
                broken.append(f"{name}: {target} (missing anchor)")
    print(f"{checked} relative links in {len(listed)} files, {len(broken)} broken")
    if broken:
        raise SystemExit("\n".join(broken))


if __name__ == "__main__":
    main()
