"""Narrow source and lockfile checks, for an unpacked local tree or CI."""

import importlib.metadata as md
import json
import re
import sys
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
ignore = {
    ".venv",
    ".git",
    ".ruff_cache",
    ".hypothesis",
    ".pytest_cache",
    "node_modules",
    "dist",
    "test-results",
    "__pycache__",
    "playwright-report",
}
patterns = [
    r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----",
    r"(?:gh[pousr]_|github_pat_|sk-live-|AKIA)[a-zA-Z0-9_]{16,}",
    r"postgres(?:ql)?://[^\s:@]+:[a-zA-Z0-9_-]{8,}@",
    r'(?i)(?:secret|password|api_key)\s*=\s*["\'][a-z0-9_.!$-]{12,}["\']',
]
hits = []
count = 0
for f in root.rglob("*"):
    if (
        ignore.intersection(f.relative_to(root).parts)
        or not f.is_file()
        or f.name == ".env"
        or f.suffix in {".png", ".log"}
        or f.name.startswith(".coverage")
    ):
        continue
    count += 1
    if any(re.search(p, f.read_text(errors="ignore")) for p in patterns):
        hits.append(str(f.relative_to(root)))
if hits:
    sys.exit("Review possible credentials in " + str(hits))
print(count, "text files scanned with four credential patterns")


def license_for(name):
    meta = md.metadata(name)
    info = meta.get("License-Expression") or (meta.get("License") or "").split("\n")[0]
    if not info:
        info = " or ".join(
            c.split(" :: ")[-1]
            for c in meta.get_all("Classifier", [])
            if c.startswith("License ::")
        )
    return info or "inspect metadata"


licenses = {}
for line in (root / "requirements.lock").read_text().splitlines():
    package, version = line.split("==")
    if md.version(package) != version:
        sys.exit("Wrong version of " + package)
    licenses[line] = license_for(package)
node = json.loads((root / "apps/web/package-lock.json").read_text())["packages"]
for name, info in node.items():
    if not name:
        continue
    if not info.get("integrity"):
        sys.exit("Missing npm integrity " + name)
    licenses[name + "@" + info["version"]] = info.get("license", "inspect metadata")
print(len(licenses), "dependency entries", dict(Counter(licenses.values())))
if "--inventory" in sys.argv:
    (root / "docs/licenses/inventory.json").write_text(
        json.dumps(licenses, indent=2, sort_keys=True) + "\n"
    )
