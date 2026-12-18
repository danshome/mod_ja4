# SPDX-License-Identifier: Apache-2.0
"""Verify this run's native artifact and make a clean release directory."""
import hashlib
import os
from pathlib import Path
import re
import sys
import zipfile

from release import PACKAGE, SHA, git, order, published_files, require, run
from release_version import prepare

ARTIFACT = Path("tested")
OUT = Path("out")
DEST = OUT / "assets"


def digest(path, algorithm="sha256"):
    return hashlib.new(algorithm, path.read_bytes()).hexdigest()


def members():
    paths = list(ARTIFACT.rglob("*"))
    require(all(not p.is_symlink() for p in paths), "Unexpected link")
    return {p.relative_to(ARTIFACT).as_posix() for p in paths if p.is_file()}


def manifest(name, required, algorithm="sha256"):
    require(name in members(), "Missing artifact manifest")
    if algorithm == "sha256":
        expected = os.environ["WINDOWS_MANIFEST"].lower()
        require(digest(ARTIFACT / name) == expected, "Wrong Windows build manifest")
    lines = (ARTIFACT / name).read_text("ascii").splitlines()
    require(len(lines) == len(required), "Unexpected number of checksums")
    expected = {f"{digest(ARTIFACT / rel, algorithm)}  {rel}" for rel in required}
    actual = set()
    for line in lines:
        checksum, separator, path = line.partition("  ")
        actual.add(checksum.lower() + separator + path)
    require(expected == actual, "Artifact checksum mismatch")


def windows(version, revision, name):
    require(re.fullmatch(re.escape(f"{PACKAGE}-{version}-win64-VS") + "[0-9]+", name),
            "Incorrect Windows release name")
    files = {"BUILD_INFO.txt", "CHANGELOG.md", "INSTALL.md", "LICENSE", "LICENSE-JA4", "NOTICE",
             "README.md", "SECURITY.md", "mod_ja4.conf", "phase1-observe.conf.example",
             "Release/mod_ja4.so", "Release/mod_ja4.pdb", "Debug/mod_ja4.so", "Debug/mod_ja4.pdb"}
    require(members() == files | {"SHA256SUMS.txt"}, "Unexpected Windows package")
    manifest("SHA256SUMS.txt", files)
    info = (ARTIFACT / "BUILD_INFO.txt").read_text(encoding="utf-8").splitlines()
    require(info and info[0] == "Commit " + revision, "Windows build is from another commit")
    with zipfile.ZipFile(DEST / (name + ".zip"), "w", zipfile.ZIP_DEFLATED) as output:
        for path in sorted(members()):
            output.writestr(path, (ARTIFACT / path).read_bytes())


def notes(version):
    run(sys.executable, "ci/check_version.py", "v" + version)
    return run(sys.executable, "ci/release_notes.py", version).decode().strip()


def assemble(version, revision, name, preview):
    order(version)
    require(SHA.fullmatch(revision) and git("rev-parse", "HEAD") == revision,
            "Checkout and requested commit differ")
    require(not git("status", "--porcelain", "-uno"), "Modified source checkout")
    if preview:
        prepare(version)
        git("add", "-u")
    source = git("write-tree") if preview else revision
    DEST.mkdir(parents=True)
    windows(version, revision, name)
    summary = notes(version)
    git("archive", "--format=tar.gz", f"--prefix={PACKAGE}-{version}/",
        "-o", str(DEST / f"{PACKAGE}-{version}.tar.gz"), source)
    binaries = sorted(DEST.iterdir())
    for algorithm in ("sha256", "sha512"):
        lines = "".join(f"{digest(file, algorithm)}  {file.name}\n" for file in binaries)
        (DEST / (algorithm.upper() + "SUMS")).write_bytes(lines.encode("ascii"))
    published_files(version)
    (OUT / "commit").write_text(revision + "\n", encoding="ascii")
    summary += ("\n\nVerify the unsigned downloads with SHA256SUMS or SHA512SUMS. "
                f"Source revision `{revision}`.\n")
    (OUT / "notes.md").write_text(summary, encoding="utf-8")


if __name__ == "__main__":
    assemble(os.environ["VERSION_INPUT"], os.environ["RELEASE_COMMIT"],
             os.environ["WINDOWS_PACKAGE"], os.environ["PREVIEW"] == "true")
