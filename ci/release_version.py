# SPDX-License-Identifier: Apache-2.0
"""Prepare a mod_ja4 release in the current working tree."""
from datetime import datetime, timezone
from pathlib import Path
import os
import re
import sys


NUMBER = r"(?:0|[1-9][0-9]*)"
VERSION = re.compile(rf"{NUMBER}\.{NUMBER}\.{NUMBER}(?:-rc[1-9][0-9]*)?")
TEST = "test/modules/ja4/test_200_ja4.py"
RESOURCE = "windows/mod_ja4.rc"


def validate(version):
    if not VERSION.fullmatch(version):
        raise ValueError("Expected X.Y.Z or X.Y.Z-rcN with N starting at 1")
    for part in version.partition("-")[0].split("."):
        if len(part) > 5 or int(part) > 65535:
            raise ValueError("Windows version fields must fit in 16 bits")


def fields(version):
    """The numeric resource version stays the same throughout an RC series."""
    core, _, rc = version.partition("-")
    numbers = core.replace(".", ",") + ",0"
    debug = "VS_FF_DEBUG" + (" | VS_FF_PRERELEASE" if rc else "")
    flags = "VS_FF_PRERELEASE" if rc else "0"
    return {
        "mod_ja4.c": [f'#define JA4_VERSION "{version}"'],
        "configure.ac": [f"AC_INIT([mod_ja4], [{version}],"],
        TEST: [f'"JA4Version: {version}"', f'"mod_ja4 {version} enabled"'],
        RESOURCE: [
            f" FILEVERSION {numbers}\n",
            f" PRODUCTVERSION {numbers}\n",
            f" FILEFLAGS {debug}\n",
            f" FILEFLAGS {flags}\n",
            f'VALUE "FileVersion", "{core}.0\\0"',
            f'VALUE "ProductVersion", "{version}\\0"',
        ],
    }


def promote(text, old, new):
    section = re.search(r"^## \[Unreleased\]\n(.*?)(?=^## \[)", text,
                        re.MULTILINE | re.DOTALL)
    link = re.search(r"^\[Unreleased\]: (https://\S+)/compare/v"
                     + re.escape(old) + r"\.\.\.develop$", text, re.MULTILINE)
    if not section or not text.startswith(f"## [{old}]", section.end()):
        raise ValueError("Expected Unreleased above the current release")
    if not link or text.count("[Unreleased]: ") != 1:
        raise ValueError("Expected one Unreleased comparison link")
    if f"## [{new}]" in text or f"[{new}]:" in text:
        raise ValueError("That version already appears in CHANGELOG.md")

    base = link[1]
    notes = section[1].strip()
    if not notes:
        notes = (f"See the [changes since {old}]"
                 f"({base}/compare/v{old}...v{new}).")
    today = os.environ.get('RELEASE_DATE') or datetime.now(timezone.utc).date()
    heading = f"## [Unreleased]\n\n## [{new}] - {today}\n\n{notes}\n\n"
    links = (f"[Unreleased]: {base}/compare/v{new}...develop\n"
             f"[{new}]: {base}/releases/tag/v{new}")
    text = text[:section.start()] + heading + text[section.end():]
    return text.replace(link[0], links)


def prepare(new):
    validate(new)
    names = fields(new)
    originals = {}
    for name in (*names, "CHANGELOG.md"):
        path = Path(name)
        if path.resolve() != path.absolute() or not path.is_file():
            raise ValueError(f"Expected a regular file at {name}")
        originals[name] = path.read_bytes().decode("utf-8")
    texts = {k: v.replace("\r\n", "\n") for k, v in originals.items()}
    versions = re.findall(r'^#define JA4_VERSION "([^"]+)"$',
                          texts["mod_ja4.c"], re.MULTILINE)
    if len(versions) != 1:
        raise ValueError("Expected one JA4_VERSION in mod_ja4.c")
    old = versions[0]
    validate(old)

    # Reject missing or stale fields before writing any of the five files.
    for name, previous in fields(old).items():
        for before, after in zip(previous, names[name], strict=True):
            if texts[name].count(before) != 1:
                raise ValueError(f"{name} does not match version {old}")
            texts[name] = texts[name].replace(before, after)
    if new == old:
        return
    texts["CHANGELOG.md"] = promote(texts["CHANGELOG.md"], old, new)
    for name, text in texts.items():
        if "\r\n" in originals[name]:
            text = text.replace("\n", "\r\n")
        if text != originals[name]:
            Path(name).write_bytes(text.encode("utf-8"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 ci/release_version.py X.Y.Z[-rcN]")
    try:
        prepare(sys.argv[1])
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
    print(sys.argv[1])
