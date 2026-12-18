# SPDX-License-Identifier: Apache-2.0
"""Exercise the assembler with a disposable commit and a synthetic Windows payload."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import assemble_release as a


class ArtifactTest(unittest.TestCase):
    def setUp(self):
        root = Path.cwd()
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.addCleanup(os.chdir, root)
        os.chdir(scratch.name)
        for name in ("mod_ja4.c", "configure.ac", "CHANGELOG.md", "windows/mod_ja4.rc",
                     "test/modules/ja4/test_200_ja4.py", "ci/check_version.py", "ci/release_notes.py"):
            dest = Path(name)
            dest.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(root / name, dest)
        for args in (["init", "-q"], ["add", "."],
                     ["-c", "user.name=Release test", "-c", "user.email=test@example.invalid",
                      "commit", "-qm", "Fixture"]):
            subprocess.run(["git", *args], check=True, capture_output=True)
        self.sha = a.git("rev-parse", "HEAD")
        a.ARTIFACT.mkdir()
        self.version = "9.1.2-rc4"
        self.name = f"{a.PACKAGE}-{self.version}-win64-VS18"
        self.manifest = "SHA256SUMS.txt"
        files = {"BUILD_INFO.txt", "CHANGELOG.md", "INSTALL.md", "LICENSE", "LICENSE-JA4",
                 "NOTICE", "README.md", "SECURITY.md", "mod_ja4.conf", "phase1-observe.conf.example",
                 "Release/mod_ja4.so", "Release/mod_ja4.pdb", "Debug/mod_ja4.so", "Debug/mod_ja4.pdb"}
        for name in files:
            path = a.ARTIFACT / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(b"fixture")
        (a.ARTIFACT / "BUILD_INFO.txt").write_text(f"Commit {self.sha}\n")
        self.checksums(files)
        env = patch.dict(os.environ, {"WINDOWS_MANIFEST": a.digest(a.ARTIFACT / self.manifest)})
        env.start()
        self.addCleanup(env.stop)

    def checksums(self, files, manifest="SHA256SUMS.txt", algorithm="sha256"):
        lines = [hashlib.new(algorithm, (a.ARTIFACT / f).read_bytes()).hexdigest().upper() +
                 "  " + f + "\r\n" for f in sorted(files)]
        (a.ARTIFACT / manifest).write_bytes("".join(lines).encode("ascii"))

    def test_preview_archive_and_digest_pair(self):
        a.assemble(self.version, self.sha, self.name, True)
        self.assertEqual(len(a.published_files(self.version)), 4)
        with tarfile.open(next(a.DEST.glob("*.tar.gz"))) as src:
            marker = src.extractfile(f"{a.PACKAGE}-{self.version}/mod_ja4.c")
            self.assertIn(self.version.encode(), marker.read())
        with zipfile.ZipFile(next(a.DEST.glob("*.zip"))) as win:
            self.assertIsNone(win.testzip())
            self.assertNotIn("check_plugin.exe", win.namelist())
            self.assertIn("LICENSE", win.namelist())

    def test_another_build_manifest_is_rejected(self):
        with patch.dict(os.environ, {"WINDOWS_MANIFEST": "0" * 64}):
            with self.assertRaisesRegex(ValueError, "Wrong Windows build manifest"):
                a.assemble(self.version, self.sha, self.name, True)

    def test_unexpected_artifact_is_rejected(self):
        (a.ARTIFACT / "unexpected.bin").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "Unexpected"):
            a.assemble(self.version, self.sha, self.name, True)

    def test_bad_commit_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Checkout"):
            a.assemble(self.version, "0" * 40, self.name, True)


if __name__ == "__main__":
    unittest.main()
