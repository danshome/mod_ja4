"""Check that the files with a version name the same one, and print it.

Pass a tag, such as v1.0.0, to check that it names that version too."""
from pathlib import Path
import re
import sys

version = re.search(r'#define JA4_VERSION "([^"]+)"',
                    Path("mod_ja4.c").read_text(encoding="utf-8"))[1]
numbers = version.split("-")[0]
expected = {
    "configure.ac": f"AC_INIT([mod_ja4], [{version}],",
    "windows/mod_ja4.rc": f'"ProductVersion", "{version}\\0"',
    "CHANGELOG.md": f"## [{version}]",
    "test/modules/ja4/test_200_ja4.py": f"JA4Version: {version}",
}
errors = [f"{name}: expected {text}" for name, text in expected.items()
          if text not in Path(name).read_text(encoding="utf-8")]
resource = Path("windows/mod_ja4.rc").read_text(encoding="utf-8")
if f"FILEVERSION {numbers.replace('.', ',')},0" not in resource:
    errors.append(f"windows/mod_ja4.rc: FILEVERSION is not {numbers}")
if ("VS_FF_PRERELEASE" in resource) != ("-" in version):
    errors.append("windows/mod_ja4.rc: VS_FF_PRERELEASE is for release "
                  "candidates only")
if f"compare/v{version}...develop" not in Path(
        "CHANGELOG.md").read_text(encoding="utf-8"):
    errors.append(f"CHANGELOG.md: the Unreleased link does not start at {version}")
if len(sys.argv) > 1 and sys.argv[1] != f"v{version}":
    errors.append(f"tag {sys.argv[1]} does not match version {version}")
if errors:
    raise SystemExit("\n".join(errors))
print(version)
