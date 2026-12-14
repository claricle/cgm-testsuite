#!/usr/bin/env python3
"""Validate the suite: corpus integrity against the expectations manifest."""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    manifest_path = ROOT / "expectations" / "manifest.json"
    if not manifest_path.exists():
        print("FAIL: expectations/manifest.json is missing")
        return 1
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != 1:
        print("FAIL: manifest schema must be 1")
        return 1

    corpus = ROOT / "corpus"
    actual = sorted(str(p.relative_to(corpus)) for p in corpus.rglob("*.cgm"))
    expected = sorted(manifest["fixtures"])
    if actual != expected:
        missing = sorted(set(actual) - set(expected))
        extra = sorted(set(expected) - set(actual))
        print(f"FAIL: corpus and manifest disagree; missing={missing} extra={extra}")
        return 1

    failures = []
    for relative, entry in sorted(manifest["fixtures"].items()):
        digest = hashlib.sha256((corpus / relative).read_bytes()).hexdigest()
        if digest != entry["sha256"]:
            failures.append(f"{relative}: sha256 mismatch")
        if entry["status"] == "ok" and "elements" not in entry:
            failures.append(f"{relative}: ok entries must carry the element count")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return 1
    print(f"ok: {len(actual)} fixtures validated against the manifest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
