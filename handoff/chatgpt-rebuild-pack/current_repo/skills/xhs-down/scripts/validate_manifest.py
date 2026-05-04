#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path


def print_usage() -> None:
    print("usage: validate_manifest.py /path/to/manifest.json")


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] in {"-h", "--help"}:
        print_usage()
        return 0
    if len(sys.argv) != 2:
        print_usage()
        return 2
    path = Path(sys.argv[1]).expanduser()
    if not path.exists():
        print(f"FAIL manifest missing: {path}")
        return 1
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items", [])
    failures = []
    if data.get("collectedCount", 0) <= 0:
        failures.append("collectedCount <= 0")
    if data.get("downloadedCount") != data.get("collectedCount"):
        failures.append("downloadedCount != collectedCount")
    if data.get("failedCount") != 0:
        failures.append("failedCount != 0")
    if len(items) != data.get("collectedCount"):
        failures.append("len(items) != collectedCount")
    for item in items:
        file_path = Path(item.get("file", ""))
        if not file_path.exists():
            failures.append(f"missing file: {file_path}")
            continue
        size = file_path.stat().st_size
        if size <= 0:
            failures.append(f"zero byte file: {file_path}")
        if item.get("bytes") and size != item["bytes"]:
            failures.append(f"size mismatch: {file_path}")
    if failures:
        print("FAIL")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print(
        "PASS "
        f"collected={data.get('collectedCount')} "
        f"downloaded={data.get('downloadedCount')} "
        f"failed={data.get('failedCount')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
