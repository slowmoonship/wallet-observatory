#!/usr/bin/env python3
"""Update Wallet Observatory data and publish a checked snapshot.

Examples:
  python scripts/update.py
  python scripts/update.py --days 7
  python scripts/update.py --recollect 2026-12-07
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from observatory.pipeline import main

if __name__ == "__main__":
    raise SystemExit(main())
