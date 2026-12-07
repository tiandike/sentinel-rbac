"""Pin the installed production dependency closure, with a portable Windows-only marker."""

import argparse
from importlib.metadata import distribution
from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

root = Path(__file__).resolve().parents[1]
requirements = (root / "backend" / "requirements.txt").read_text().splitlines()
parser = argparse.ArgumentParser()
parser.add_argument("--dev", action="store_true")
args = parser.parse_args()
if args.dev:
    requirements += [
        line
        for line in (root / "backend" / "requirements-dev.txt").read_text().splitlines()
        if not line.startswith("-r")
    ]
seen = {}


def visit(requirement):
    req = Requirement(requirement)
    name = canonicalize_name(req.name)
    if name in seen:
        return
    dist = distribution(req.name)
    seen[name] = dist.version
    extras = req.extras or {""}
    for child in dist.requires or []:
        parsed = Requirement(child)
        if not parsed.marker or any(
            parsed.marker.evaluate({"extra": e}) for e in extras
        ):
            visit(child)


for line in requirements:
    if line.strip() and not line.startswith("#"):
        visit(line)
output = [
    "# Generated from the tested Python 3.12 environment; update with scripts/lock_requirements.py."
]
for name, version in sorted(seen.items()):
    suffix = '; sys_platform == "win32"' if name == "win32-setctime" else ""
    output.append(f"{name}=={version}{suffix}")
(
    root / "backend" / ("requirements-dev.lock" if args.dev else "requirements.lock")
).write_text("\n".join(output) + "\n", encoding="utf-8")
print(f"Locked {len(seen)} {'development' if args.dev else 'production'} packages.")
