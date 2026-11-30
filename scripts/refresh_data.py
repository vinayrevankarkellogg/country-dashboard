"""CLI script to refresh cached Singapore macroeconomic data on a schedule."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.data_pipeline import refresh_all_indicators


def main() -> int:
    payload = refresh_all_indicators()
    print(f"Last successful refresh (SGT): {payload['last_successful_refresh_sgt']}")
    print(f"Last successful refresh (UTC): {payload['last_successful_refresh_utc']}")
    if payload.get("partial_errors"):
        print("Partial errors:", payload["partial_errors"])
    for key, ind in payload.get("indicators", {}).items():
        print(
            f"  - {key}: status={ind.get('fetch_status')} | "
            f"latest_observation={ind.get('latest_observation_date')} | "
            f"source_updated={ind.get('source_last_updated')}"
        )
    return 1 if payload.get("partial_errors") else 0


if __name__ == "__main__":
    raise SystemExit(main())
