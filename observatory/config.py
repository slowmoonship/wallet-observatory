"""Project constants for Wallet Observatory V0.1."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DAILY_DIR = DATA / "historical" / "daily"
SENDER_DIR = DATA / "historical" / "senders"
HOUR_DIR = DATA / "historical" / "hours"
HOUR_SENDER_DIR = DATA / "historical" / "hour_senders"
LATEST_DIR = DATA / "latest"
QUALITY_DIR = DATA / "quality"
MANIFEST_DIR = DATA / "manifests"
STATE_DIR = DATA / "state"
TMP_DIR = DATA / "tmp"
SITE_DATA = ROOT / "site" / "data"
REGISTRY = ROOT / "registry"

PROJECT_VERSION = "0.1.0"
SCHEMA_VERSION = "1.0.0"
METHODOLOGY_VERSION = "0.1.0"
ATTRIBUTION_VERSION = "bitget-bsc-router-event-v1"

# Complete UTC days are published only after this many blocks past the day boundary.
# 1,200 BNB Chain blocks is about nine minutes at the observed 0.45s block time.
FINALITY_BLOCKS = 1200
# Collection timestamp is "current" through 18h and "expired" after 36h.
# The scheduled refresh is every 6 hours.
FRESH_HOURS = 18
STALE_HOURS = 36

DEFAULT_LOOKBACK_DAYS = 30
# Public BSC nodes answer eth_getLogs for recent blocks and return an empty
# array, not an error, once the request leaves their retained window.
LOG_CHUNK_BLOCKS = 4000
MIN_LOG_CHUNK_BLOCKS = 500
TX_BATCH_SIZE = 40
# PancakeSwap V2 WBNB-USDT. A busy pair used only to prove a block range
# still has logs. It is not part of the Bitget metric.
CANARY_PAIR = "0x16b9a82891338f9ba80e2d6970fdda79d1eb0dae"
CANARY_TOPIC = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
CANARY_SPAN = 2000
HORIZON_SEARCH_BLOCKS = 320_000

TOPIC0 = "0x89a885b6900024aaed2c0845aad74f2204445bf00ac135917c70f57540e557b3"

# Informational only. These topics are recorded in sample audits.
# They are not a filter for the published router-transaction metric.
KNOWN_AMM_SWAP_TOPICS = {
    "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822",
    "0xc42079f94a6350d7e6235f29174924f928cc2ac818eb64fed8004e115fbcca67",
}

DEFAULT_BSC_RPCS = (
    "https://bsc.publicnode.com",
    "https://bsc-rpc.publicnode.com",
)

MIN_SAMPLE_AUDITS = 10


def bsc_rpc_urls() -> list[str]:
    raw = os.environ.get("BSC_RPC_URLS", "").strip()
    if not raw:
        return list(DEFAULT_BSC_RPCS)
    urls = [part.strip() for part in raw.split(",") if part.strip()]
    if not urls:
        raise SystemExit("BSC_RPC_URLS is set but empty")
    return urls
