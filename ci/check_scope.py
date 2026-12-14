"""Check that the project contains JA4 only, under permissive licenses.

The other fingerprints of the same family have a license that does not allow
unrestricted use. Their names may appear only in the documents that explain why
they are left out."""
from pathlib import Path
import re
import subprocess
import hashlib

files = subprocess.check_output(["git","ls-files","-z"]).decode().split("\0")
errors = []
for name in filter(None, files):
    path = Path(name)
    if name in {"CONTRIBUTING.md", "docs/design.md"}:
        continue  # These explain which methods are excluded, by name.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if b"\0" in data:
        errors.append(f"{name}: unexpected binary, review license")
        continue
    s = data.decode()
    if re.search(r'(?<![a-z])ja4(?:s|h|x|l|t|ts|ssh|d)(?![a-z])|ja4\+',s,re.I):
        errors.append(f"{name}: excluded method")
    for license_id in re.findall(r'SPDX-License-Identifier[: ]\s*([^\r\n]+)',s):
        if license_id.rstrip(' */') not in {"Apache-2.0","MIT","BSD-2-Clause","BSD-3-Clause"}:
            errors.append(f"{name}: review license {license_id}")
    if re.search(r'(?i)non[- ]commercial (use )?only|GNU (?:General|Affero|Lesser) Public License',s):
        errors.append(f"{name}: restricted license")
    if name in {"LICENSE","LICENSE-JA4"}:
        gitblob = b"blob "+str(len(data)).encode()+b"\0"+data
        if hashlib.sha1(gitblob).hexdigest() not in {
            "261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64","2d76780ba7453a5df5598293e66f91311c2e1944"}:
            errors.append(f"{name}: license text changed")
if errors:
    raise SystemExit("\n".join(errors))
