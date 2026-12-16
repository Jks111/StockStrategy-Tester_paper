"""Verify the locked PyPI wheels and active advisories without installing anything."""

import json
import re
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def pins(text):
    for line in text.replace("\\\n", " ").splitlines():
        if not line or line.startswith("#") or line in {
            "-r requirements.txt", "--require-hashes", "--only-binary=:all:"
        }:
            continue
        parts = line.split("--hash=sha256:")
        pin = parts[0].strip()
        match = re.fullmatch(r'([a-z0-9-]+)==([a-zA-Z0-9.]+)(?: ; python_version (?:<|>=) "3.12")?', pin)
        hashes = {part.strip() for part in parts[1:]}
        if not match or not hashes or not all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes):
            raise ValueError("Expected an exact package version and SHA-256 wheel hashes")
        yield pin, match[1], match[2], hashes


def verify(release, hashes):
    published = {
        f["digests"]["sha256"] for f in release["urls"]
        if f["packagetype"] == "bdist_wheel" and not f["yanked"]
    }
    if not hashes <= published:
        raise ValueError("Unrecognized or withdrawn wheel hash")
    issues = [v["id"] for v in release["vulnerabilities"] if not v.get("withdrawn")]
    if issues:
        raise ValueError("Published advisories: " + ", ".join(issues))


def main():
    runtime = list(pins((ROOT / "requirements.txt").read_text("utf8")))
    development = list(pins((ROOT / "requirements-dev.txt").read_text("utf8")))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"]
    locked = {pin.replace(" ", "") for pin, *_ in runtime}
    for requirement in project["dependencies"]:
        if requirement.replace("'", '"').replace(" ", "") not in locked:
            raise ValueError(f"Unmatched project requirement: {requirement}")
    for _, name, version, hashes in runtime + development:
        print(f"Checking {name}=={version}", flush=True)
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=20) as response:
            verify(json.load(response), hashes)
    print(f"Verified {len(runtime) + len(development)} pinned releases.")


if __name__ == "__main__":
    main()
