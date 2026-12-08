"""Metric and publication checks. These tests do not touch the network."""

from __future__ import annotations

import copy
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from observatory.compute import (  # noqa: E402
    build_dataset,
    build_hour_dataset,
    change_ratio,
    dedupe_events,
    iter_block_chunks,
    tracked_share,
)
from observatory.quality import evaluate, evaluate_hours  # noqa: E402


def addr(number: int) -> str:
    return "0x" + f"{number:040x}"


def tx(number: int) -> str:
    return "0x" + f"{number:064x}"


RULES = [
    {
        "rule_id": "bitget_bsc_aggregator_v2_event",
        "wallet_id": "bitget_wallet",
        "chain_id": 56,
        "contract_address": "0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973",
        "event_topic0": "0x89a885b6900024aaed2c0845aad74f2204445bf00ac135917c70f57540e557b3",
        "confidence_level": "high",
        "enabled_for_metrics": True,
        "scan": True,
        "source_urls": ["https://example.com/evidence"],
        "limitations": "test",
    }
]
CONTRACTS = [
    {
        "contract_address": "0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973",
        "contract_name": "Bitget Wallet DEX Aggregator",
        "contract_type": "dex_aggregator",
        "contract_version": "2",
        "deployment_block": None,
        "source_urls": ["https://example.com/evidence"],
        "evidence_description": "test",
    }
]


def day_record(index: int, txs: int = 2, extra_sender: bool = True) -> dict:
    day = date(2026, 11, 1) + timedelta(days=index)
    senders = [addr(0)]
    if extra_sender:
        senders.append(addr(index + 1))
    return {
        "date": day.isoformat(),
        "router_transactions": txs,
        "transaction_senders": len(senders) if txs else 0,
        "event_count": txs + 1 if txs else 0,
        "from_block": 1000 + index * 500,
        "to_block_exclusive": 1000 + (index + 1) * 500,
        "senders": senders if txs else [],
        "contracts": {
            "0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973": {
                "router_transactions": txs,
                "event_count": txs + 1 if txs else 0,
                "included_in_metrics": True,
            }
        },
        "sample_transactions": [tx(index + 1)] if txs else [],
    }


def audit_for(records: list[dict]) -> dict:
    samples = []
    for record in records:
        if not record["senders"]:
            continue
        samples.append(
            {
                "tx_hash": tx(int(record["date"][-2:]) + 1000),
                "date": record["date"],
                "block_number": record["from_block"],
                "status": "0x1",
                "tx_from": record["senders"][0],
                "router_log_count": 1,
                "passed": True,
            }
        )
    return {"samples": samples}


def context(records: list[dict]) -> dict:
    return build_dataset(
        records,
        generated_at="2026-12-08T00:00:00Z",
        collected_at="2026-12-08T00:00:00Z",
        head_block=1,
        head_time="2026-12-08T00:00:00Z",
        source_commit="abc",
        contracts=CONTRACTS,
        rules=RULES,
        audit=audit_for(records),
        previous_failure=None,
        rpc_hosts=["bsc.publicnode.com"],
    )


class MetricTests(unittest.TestCase):
    def test_dedupe_and_chunks(self) -> None:
        events = dedupe_events(
            [
                {"t": "0xabc", "i": 1},
                {"t": "0xabc", "i": 1},
                {"t": "0xabc", "i": 2},
            ]
        )
        self.assertEqual(len(events), 2)
        self.assertEqual(iter_block_chunks(0, 10, 4), [(0, 4), (4, 8), (8, 10)])

    def test_change_and_share(self) -> None:
        self.assertIsNone(change_ratio(5, 0))
        self.assertIsNone(change_ratio(5, None))
        self.assertEqual(change_ratio(15, 10), 0.5)
        self.assertIsNone(tracked_share({"bitget_wallet": 10}))
        shares = tracked_share({"a": 1, "b": 3})
        self.assertEqual(shares["a"] + shares["b"], 1)

    def test_unique_senders_are_not_summed(self) -> None:
        records = [day_record(index) for index in range(10)]
        docs = context(records)
        window = docs["overview"]["last_7_complete_days"]
        daily_sum = sum(record["transaction_senders"] for record in records[-7:])
        self.assertEqual(window["router_transactions"], 14)
        self.assertLess(window["transaction_senders"], daily_sum)
        self.assertEqual(window["transaction_senders"], 8)
        self.assertIsNone(docs["overview"]["last_30_complete_days"])
        self.assertIsNone(docs["chain_distribution"]["chains"][0]["share_of_tracked_chains"])

    def test_zero_baseline_is_not_infinity(self) -> None:
        records = [day_record(0, txs=0), day_record(1)]
        docs = context(records)
        self.assertIsNone(docs["overview"]["last_complete_day"]["transaction_change_vs_previous_complete_day"])

    def test_gap_is_not_zero(self) -> None:
        first = day_record(0)
        third = day_record(2)
        third["from_block"] = first["to_block_exclusive"] + 50
        third["to_block_exclusive"] = third["from_block"] + 500
        docs = context([first, third])
        missing = [point for point in docs["daily_activity"]["series"] if point["status"] == "missing"]
        self.assertEqual(len(missing), 1)
        self.assertIsNone(missing[0]["router_transactions"])
        self.assertIsNone(docs["overview"]["last_complete_day"]["transaction_change_vs_previous_complete_day"])

    def test_quality_accepts_consistent_snapshot_and_rejects_corruption(self) -> None:
        records = [day_record(index) for index in range(10)]
        docs = context(records)
        report = evaluate(docs, records, RULES, audit_for(records))
        self.assertTrue(report["ok"], [item for item in report["checks"] if not item["passed"]])

        broken_docs = copy.deepcopy(docs)
        broken_docs["overview"]["last_complete_day"]["router_transactions"] = -1
        broken = evaluate(broken_docs, records, RULES, audit_for(records))
        self.assertFalse(broken["ok"])

        broken_records = copy.deepcopy(records)
        broken_records[-1]["router_transactions"] = 99
        mismatch = evaluate(docs, broken_records, RULES, audit_for(records))
        self.assertFalse(mismatch["ok"])


def hour_record(index: int, txs: int = 4) -> dict:
    moment = datetime(2026, 12, 8, 0, tzinfo=timezone.utc) + timedelta(hours=index)
    label = moment.strftime("%Y-%m-%dT%H")
    senders = [addr(0), addr(index + 1)] if txs else []
    return {
        "hour": label,
        "date": label,
        "period_start": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "period_end": (moment + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "router_transactions": txs,
        "transaction_senders": len(senders),
        "event_count": txs + (1 if txs else 0),
        "from_block": 1000 + index * 500,
        "to_block_exclusive": 1000 + (index + 1) * 500,
        "senders": senders,
        "contracts": {
            "0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973": {
                "router_transactions": txs,
                "event_count": txs + (1 if txs else 0),
                "included_in_metrics": True,
            }
        },
        "sample_transactions": [tx(index + 1)] if txs else [],
    }


def hour_context(records: list[dict]) -> dict:
    return build_hour_dataset(
        records,
        generated_at="2026-12-08T12:00:00Z",
        collected_at="2026-12-08T12:00:00Z",
        head_block=1,
        head_time="2026-12-08T12:00:00Z",
        source_commit="abc",
        contracts=CONTRACTS,
        rules=RULES,
        audit=audit_for(records),
        previous_failure=None,
        rpc_hosts=["bsc.publicnode.com"],
        log_horizon_block=900,
    )


class HourMetricTests(unittest.TestCase):
    def test_hour_union_gap_and_quality(self) -> None:
        records = [hour_record(index) for index in range(12)]
        docs = hour_context(records)
        window = docs["overview"]["verified_window"]
        self.assertEqual(window["router_transactions"], 48)
        self.assertEqual(window["transaction_senders"], 13)
        self.assertLess(window["transaction_senders"], sum(item["transaction_senders"] for item in records))
        self.assertEqual(
            docs["daily_activity"]["series"][6]["trailing_7h_average_router_transactions"],
            4,
        )
        report = evaluate_hours(docs, records, RULES, audit_for(records))
        self.assertTrue(report["ok"], [item for item in report["checks"] if not item["passed"]])

        first = hour_record(0)
        third = hour_record(2)
        third["from_block"] = first["to_block_exclusive"] + 50
        third["to_block_exclusive"] = third["from_block"] + 500
        gapped = hour_context([first, third])
        missing = [point for point in gapped["daily_activity"]["series"] if point["status"] == "missing"]
        self.assertEqual(len(missing), 1)
        self.assertIsNone(missing[0]["router_transactions"])
        self.assertIsNone(gapped["overview"]["last_complete_hour"]["transaction_change_vs_previous_complete_hour"])


if __name__ == "__main__":
    unittest.main()
