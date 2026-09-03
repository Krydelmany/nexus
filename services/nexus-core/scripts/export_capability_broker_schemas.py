#!/usr/bin/env python3
"""Write or verify tracked capability-broker JSON Schemas."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


CORE_ROOT = Path(__file__).resolve().parents[1]
if str(CORE_ROOT) not in sys.path:
    sys.path.insert(0, str(CORE_ROOT))

from capability_broker.schema_export import check_schemas, write_schemas  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.write:
        write_schemas()
        return 0
    mismatches = check_schemas()
    if mismatches:
        print("Capability broker schemas are stale:", ", ".join(mismatches), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
