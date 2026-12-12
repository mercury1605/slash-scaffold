#!/usr/bin/env python3
"""Report when a framework CLI pinned in a blueprint's render.sh has a newer major release on npm.

Blueprints pin only the major of the CLI that creates the project (for example create-next-app@16);
everything else resolves to the latest release, which the nightly matrix exercises. A newer major
means the blueprint needs a deliberate upgrade, so this script exits 1 and prints what drifted.
It exits 2 when the registry cannot be read, so an outage is not reported as drift.

Usage: python3 scripts/check_pins.py        (needs network access to registry.npmjs.org)
Standard library only.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIN = re.compile(r"(?<![\w/-])((?:@[\w.-]+/)?[\w.-]+)@(\d+)(?=[\s\"'\\]|$)")
CLIS = ("create-next-app", "@nestjs/cli", "create-vite")


def find_pins(root: Path = ROOT) -> dict[str, tuple[str, int]]:
    """Map `blueprint/render.sh` -> (package, pinned major) for the CLIs we care about."""
    pins: dict[str, tuple[str, int]] = {}
    for script in sorted((root / "skills/scaffold/blueprints").glob("*/render.sh")):
        for line in script.read_text(encoding="utf-8").splitlines():
            for package, major in PIN.findall(line):
                if package in CLIS:
                    pins[f"{script.parent.name}/render.sh"] = (package, int(major))
    return pins


def latest_major(package: str) -> int:
    url = f"https://registry.npmjs.org/{package.replace('/', '%2F')}/latest"
    with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310 (fixed https registry URL)
        return int(json.load(response)["version"].split(".")[0])


def main() -> int:
    drift = []
    for where, (package, pinned) in find_pins().items():
        try:
            latest = latest_major(package)
        except (OSError, ValueError, KeyError) as exc:
            print(f"could not read the latest {package} from npm: {exc}", file=sys.stderr)
            return 2
        print(f"{where}: {package}@{pinned} (latest major: {latest})")
        if latest > pinned:
            drift.append(f"{package}: blueprint pins {pinned}, npm has {latest} ({where})")
    if drift:
        print("\nNewer major versions are available:\n  - " + "\n  - ".join(drift))
        return 1
    print("\nAll pinned CLI majors are current.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
