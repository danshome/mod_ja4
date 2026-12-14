"""Print one version's section of CHANGELOG.md, for the GitHub release."""
from pathlib import Path
import re
import sys

text = Path("CHANGELOG.md").read_text(encoding="utf-8")
section = re.search(rf"^## \[{re.escape(sys.argv[1])}\][^\n]*\n(.*?)(?=^## \[|^\[|\Z)",
                    text, re.M | re.S)
if not section or not section[1].strip():
    raise SystemExit(f"CHANGELOG.md has no notes for {sys.argv[1]}")
print(section[1].strip())
