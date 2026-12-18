# SPDX-License-Identifier: Apache-2.0
"""Run from the repository root. All edits happen in disposable copies."""
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().with_name("release_version.py")
TEST = "test/modules/ja4/test_200_ja4.py"
RESOURCE = "windows/mod_ja4.rc"
FILES = ("mod_ja4.c", "configure.ac", TEST, RESOURCE, "CHANGELOG.md")


class ReleaseVersionTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in FILES:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(name, target)
        self.log = self.root / "CHANGELOG.md"
        self.old = self.check("check_version.py")
        self.next = f"{int(self.old.split('.')[0]) + 1}.2.3"

    def check(self, name, *args):
        script = Path("ci", name).resolve()
        return subprocess.check_output(
            [sys.executable, str(script), *args], cwd=self.root, text=True
        ).strip()

    def prepare(self, version, *, valid=True):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), version], cwd=self.root,
            capture_output=True, text=True
        )
        if valid:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.check("check_version.py", "v" + version),
                             version)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Traceback", result.stderr)

    def snapshot(self):
        return {p: (p.read_bytes(), p.stat().st_mtime_ns)
                for p in self.root.rglob("*") if p.is_file()}

    def test_candidate_then_stable_then_candidate(self):
        for suffix in ("-rc1", "-rc12", "", "-rc13"):
            with self.subTest(suffix=suffix):
                version = self.next + suffix
                self.prepare(version)
                test = (self.root / TEST).read_text(encoding="utf-8")
                self.assertIn(f'"mod_ja4 {version} enabled"', test)
                rc = (self.root / RESOURCE).read_text(encoding="utf-8")
                numbers = self.next.replace(".", ",") + ",0"
                self.assertIn(f" FILEVERSION {numbers}\n", rc)
                self.assertIn(f" PRODUCTVERSION {numbers}\n", rc)
                self.assertIn(f'"FileVersion", "{self.next}.0\\0"', rc)
                debug = "VS_FF_DEBUG" + (" | VS_FF_PRERELEASE" if suffix
                                         else "")
                flags = "VS_FF_PRERELEASE" if suffix else "0"
                self.assertIn(f" FILEFLAGS {debug}\n", rc)
                self.assertIn(f" FILEFLAGS {flags}\n", rc)

    def test_promote_notes_and_preserve_history(self):
        notes = "### Fixed\n\n- Improve the startup message."
        text = self.log.read_text(encoding="utf-8")
        history = text[text.index(f"## [{self.old}]"):]
        self.log.write_text(
            f"# Changelog\n\n## [Unreleased]\n\n{notes}\n\n" + history,
            encoding="utf-8"
        )
        before = datetime.now(timezone.utc).date()
        self.prepare(self.next)
        after = datetime.now(timezone.utc).date()
        changed = self.log.read_text(encoding="utf-8")
        self.assertIn(f"## [Unreleased]\n\n## [{self.next}] - ", changed)
        date = changed.split(f"## [{self.next}] - ", 1)[1].splitlines()[0]
        self.assertIn(date, {str(before), str(after)})
        self.assertIn(history.split("[Unreleased]:", 1)[0], changed)
        self.assertIn(history.split("...develop\n", 1)[1], changed)
        self.assertIn(f"/releases/tag/v{self.next}\n", changed)
        self.assertEqual(self.check("release_notes.py", self.next), notes)

    def test_empty_notes_and_retry(self):
        text = self.log.read_text(encoding="utf-8")
        self.log.write_text(re.sub(r"(?ms)^## \[Unreleased\].*?(?=^## \[)",
                                   "## [Unreleased]\n\n", text, count=1),
                            encoding="utf-8")
        self.prepare(self.next)
        notes = self.check("release_notes.py", self.next)
        self.assertIn(f"/compare/v{self.old}...v{self.next}", notes)
        before = self.snapshot()
        self.prepare(self.next)
        self.assertEqual(before, self.snapshot())
        self.prepare(self.old, valid=False)
        self.assertEqual(before, self.snapshot())

    def test_invalid_versions_leave_tree_untouched(self):
        before = self.snapshot()
        for bad in ("", "v1.2.3", "01.2.3", "1.02.3", "1.2.03", "1.2",
                    "1.2.3-rc0", "1.2.3-rc01", "1.2.3-rc", "1.2.3-rc1\n",
                    "1.2.3-beta1", "1.2.3+meta", "1.2.３", "1.2.65536"):
            with self.subTest(version=bad):
                self.prepare(bad, valid=False)
                self.assertEqual(before, self.snapshot())

    def test_inconsistent_files_leave_tree_untouched(self):
        for name, token in ((TEST, " enabled"), (RESOURCE, " PRODUCTVERSION"),
                            ("CHANGELOG.md", "...develop")):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(original.replace(token.encode(), b"missing"))
                before = self.snapshot()
                self.prepare(self.next, valid=False)
                self.assertEqual(before, self.snapshot())
                path.write_bytes(original)

    def test_windows_line_endings(self):
        path = self.root / RESOURCE
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n")
                         .replace(b"\n", b"\r\n"))
        self.prepare(self.next)
        self.assertNotIn(b"\n", path.read_bytes().replace(b"\r\n", b""))


if __name__ == "__main__":
    unittest.main()
