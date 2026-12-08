"""Checks that block publication of a bad snapshot."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

ADDRESS = re.compile(r"^0x[0-9a-f]{40}$")
TX = re.compile(r"^0x[0-9a-f]{64}$")


def _check(checks: list[dict[str, Any]], name: str, passed: bool, detail: str) -> None:
    checks.append({"id": name, "passed": bool(passed), "detail": detail})


def _walk_numbers(value: Any, path: str, checks: list[dict[str, Any]]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        if value < 0:
            _check(checks, "no_negative", False, f"{path} is {value}")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            _walk_numbers(item, f"{path}.{key}", checks)
    elif isinstance(value, list):
        for index, item in enumerate(value[:50]):
            _walk_numbers(item, f"{path}[{index}]", checks)


def evaluate(
    docs: dict[str, Any],
    day_records: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    audit: dict[str, Any],
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    by_date = {record["date"]: record for record in day_records}
    dates = sorted(by_date)
    _check(checks, "has_days", len(dates) > 0, f"{len(dates)} day files")
    if not dates:
        return {"ok": False, "checks": checks}

    negatives: list[dict[str, Any]] = []
    for name, document in docs.items():
        _walk_numbers(document, name, negatives)
    if not negatives:
        _check(checks, "no_negative", True, "no negative metrics")
    else:
        checks.extend(negatives[:5])

    for record in day_records:
        senders = [item.lower() for item in record["senders"]]
        unique = set(senders)
        prefix = record["date"]
        _check(checks, f"senders_unique_{prefix}", len(unique) == len(senders), f"{prefix} sender list")
        _check(
            checks,
            f"sender_count_{prefix}",
            len(unique) == int(record["transaction_senders"]),
            f"{prefix} sender count {record['transaction_senders']} vs {len(unique)}",
        )
        _check(
            checks,
            f"sender_lte_tx_{prefix}",
            len(unique) <= int(record["router_transactions"]),
            f"{prefix} senders {len(unique)} txs {record['router_transactions']}",
        )
        _check(
            checks,
            f"events_gte_tx_{prefix}",
            int(record["event_count"]) >= int(record["router_transactions"]),
            f"{prefix} events {record['event_count']} txs {record['router_transactions']}",
        )
        _check(
            checks,
            f"blocks_{prefix}",
            int(record["from_block"]) < int(record["to_block_exclusive"]),
            f"{prefix} block span",
        )
        bad_address = next((item for item in unique if not ADDRESS.match(item)), None)
        _check(checks, f"addresses_{prefix}", bad_address is None, f"{prefix} address {bad_address}")
        if int(record["router_transactions"]) == 0:
            _check(checks, f"zero_day_{prefix}", len(unique) == 0 and int(record["event_count"]) == 0, prefix)

    for left, right in zip(dates, dates[1:]):
        if date.fromisoformat(right) - date.fromisoformat(left) != timedelta(days=1):
            continue
        same = int(by_date[left]["to_block_exclusive"]) == int(by_date[right]["from_block"])
        _check(checks, f"block_continuity_{left}", same, f"{left} -> {right}")

    overview = docs["overview"]
    series = docs["daily_activity"]["series"]
    complete_points = [point for point in series if point["status"] == "complete"]
    missing_points = [point for point in series if point["status"] == "missing"]
    _check(
        checks,
        "series_complete_values",
        all(point["router_transactions"] is not None for point in complete_points),
        "complete points have counts",
    )
    _check(
        checks,
        "series_missing_values",
        all(
            point["router_transactions"] is None
            and point["transaction_senders"] is None
            and point["event_count"] is None
            for point in missing_points
        ),
        "missing points are not zero-filled",
    )
    _check(
        checks,
        "coverage_matches_days",
        overview["coverage_start"].startswith(dates[0]) and overview["last_complete_day"]["date"] == dates[-1]
        if dates
        else False,
        "coverage bounds",
    )
    _check(
        checks,
        "coverage_order",
        overview["coverage_start"] < overview["coverage_end"],
        f"{overview['coverage_start']} .. {overview['coverage_end']}",
    )

    if dates:
        last = by_date[dates[-1]]
        _check(
            checks,
            "last_day_matches",
            overview["last_complete_day"]["router_transactions"] == int(last["router_transactions"])
            and overview["last_complete_day"]["transaction_senders"] == int(last["transaction_senders"]),
            "overview last day",
        )

    def window_ok(payload: dict[str, Any] | None, days: int, name: str) -> None:
        if not dates:
            _check(checks, name, False, "no days")
            return
        end = date.fromisoformat(dates[-1])
        expected_days = []
        missing = False
        for offset in range(days - 1, -1, -1):
            key = (end - timedelta(days=offset)).isoformat()
            if key not in by_date:
                missing = True
                break
            expected_days.append(by_date[key])
        if missing:
            _check(checks, name, payload is None, f"{name} withheld because the calendar window is incomplete")
            return
        tx = sum(int(item["router_transactions"]) for item in expected_days)
        senders: set[str] = set()
        for item in expected_days:
            senders.update(item["senders"])
        passed = (
            payload is not None
            and payload["router_transactions"] == tx
            and payload["transaction_senders"] == len(senders)
            and payload["start"] == expected_days[0]["date"]
            and payload["end"] == expected_days[-1]["date"]
        )
        _check(checks, name, passed, f"tx {tx} senders {len(senders)}")

    window_ok(overview["last_7_complete_days"], 7, "window_7d")
    window_ok(overview["last_30_complete_days"], 30, "window_30d")

    previous = by_date.get((date.fromisoformat(dates[-1]) - timedelta(days=1)).isoformat()) if dates else None
    change = overview["last_complete_day"]["transaction_change_vs_previous_complete_day"]
    if previous is None or int(previous["router_transactions"]) == 0:
        _check(checks, "dod_change", change is None, "day-over-day change withheld")
    else:
        expected = (int(by_date[dates[-1]]["router_transactions"]) - int(previous["router_transactions"])) / int(
            previous["router_transactions"]
        )
        _check(checks, "dod_change", change == expected, "day-over-day change")

    enabled = [rule for rule in rules if rule.get("enabled_for_metrics")]
    _check(checks, "enabled_rules", len(enabled) >= 1, f"{len(enabled)} enabled rules")
    for rule in enabled:
        evidence = bool(rule.get("source_urls")) and rule.get("confidence_level") == "high"
        address_ok = ADDRESS.match(rule.get("contract_address", "").lower())
        topic_ok = isinstance(rule.get("event_topic0"), str) and rule["event_topic0"].startswith("0x")
        _check(
            checks,
            f"rule_{rule['rule_id']}",
            evidence and address_ok and topic_ok and rule.get("chain_id") == 56,
            rule["rule_id"],
        )
    low_enabled = [rule["rule_id"] for rule in enabled if rule.get("confidence_level") == "low"]
    _check(checks, "low_confidence_excluded", not low_enabled, ",".join(low_enabled) or "none")

    _check(
        checks,
        "single_service_share_hidden",
        docs["chain_distribution"]["chains"][0]["share_of_tracked_chains"] is None,
        "one-chain share is null",
    )
    _check(checks, "usd_not_published", overview.get("usd_volume_published") is False, "no USD volume")

    samples = [item for item in audit.get("samples", []) if item.get("passed")]
    _check(checks, "sample_count", len(samples) >= 10, f"{len(samples)} passed in-window samples")
    bad_sample = False
    for sample in samples:
        record = by_date.get(sample.get("date"))
        block = sample.get("block_number")
        if sample.get("status") != "0x1" or int(sample.get("router_log_count") or 0) < 1:
            bad_sample = True
        if not TX.match(str(sample.get("tx_hash", ""))):
            bad_sample = True
        sender = str(sample.get("tx_from", ""))
        if not ADDRESS.match(sender):
            bad_sample = True
        if record is None or sender not in record["senders"]:
            bad_sample = True
        if record is None or not isinstance(block, int) or not (int(record["from_block"]) <= block < int(record["to_block_exclusive"])):
            bad_sample = True
    _check(checks, "sample_semantics", not bad_sample, "samples are successful in-window router-event transactions")

    manifest = docs["manifest"]
    _check(
        checks,
        "manifest_counts",
        manifest["record_counts"]["router_transactions"]
        == sum(int(record["router_transactions"]) for record in day_records)
        and manifest["record_counts"]["complete_days"] == len(day_records),
        "manifest totals",
    )
    ok = all(item["passed"] for item in checks)
    return {"ok": ok, "checks": checks}


def _hour_dt(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)


def evaluate_hours(
    docs: dict[str, Any],
    hour_records: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    audit: dict[str, Any],
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    by_hour = {record["hour"]: record for record in hour_records}
    labels = sorted(by_hour)
    _check(checks, "has_hours", len(labels) > 0, f"{len(labels)} hour files")
    if not labels:
        return {"ok": False, "checks": checks}

    negatives: list[dict[str, Any]] = []
    for name, document in docs.items():
        _walk_numbers(document, name, negatives)
    if not negatives:
        _check(checks, "no_negative", True, "no negative metrics")
    else:
        checks.extend(negatives[:5])

    for record in hour_records:
        senders = [item.lower() for item in record["senders"]]
        unique = set(senders)
        prefix = record["hour"]
        _check(checks, f"senders_unique_{prefix}", len(unique) == len(senders), f"{prefix} sender list")
        _check(
            checks,
            f"sender_count_{prefix}",
            len(unique) == int(record["transaction_senders"]),
            f"{prefix} sender count",
        )
        _check(
            checks,
            f"sender_lte_tx_{prefix}",
            len(unique) <= int(record["router_transactions"]),
            f"{prefix} senders {len(unique)} txs {record['router_transactions']}",
        )
        _check(
            checks,
            f"events_gte_tx_{prefix}",
            int(record["event_count"]) >= int(record["router_transactions"]),
            f"{prefix} events",
        )
        _check(
            checks,
            f"blocks_{prefix}",
            int(record["from_block"]) < int(record["to_block_exclusive"]),
            f"{prefix} block span",
        )
        bad_address = next((item for item in unique if not ADDRESS.match(item)), None)
        _check(checks, f"addresses_{prefix}", bad_address is None, f"{prefix} address {bad_address}")
        if int(record["router_transactions"]) == 0:
            _check(checks, f"zero_hour_{prefix}", len(unique) == 0 and int(record["event_count"]) == 0, prefix)

    for left, right in zip(labels, labels[1:]):
        if _hour_dt(right) - _hour_dt(left) != timedelta(hours=1):
            continue
        same = int(by_hour[left]["to_block_exclusive"]) == int(by_hour[right]["from_block"])
        _check(checks, f"block_continuity_{left}", same, f"{left} -> {right}")

    overview = docs["overview"]
    series = docs["daily_activity"]["series"]
    complete_points = [point for point in series if point["status"] == "complete"]
    missing_points = [point for point in series if point["status"] == "missing"]
    _check(
        checks,
        "series_complete_values",
        all(point["router_transactions"] is not None for point in complete_points),
        "complete points have counts",
    )
    _check(
        checks,
        "series_missing_values",
        all(
            point["router_transactions"] is None
            and point["transaction_senders"] is None
            and point["event_count"] is None
            for point in missing_points
        ),
        "missing points are not zero-filled",
    )
    _check(checks, "window_type", overview.get("window_type") == "finalized_utc_hour", overview.get("window_type"))
    _check(
        checks,
        "coverage_matches_hours",
        overview["coverage_start"] == by_hour[labels[0]]["period_start"]
        and overview["coverage_end"] == by_hour[labels[-1]]["period_end"]
        and overview["last_complete_hour"]["hour"] == labels[-1],
        "coverage bounds",
    )
    _check(
        checks,
        "coverage_order",
        overview["coverage_start"] < overview["coverage_end"],
        f"{overview['coverage_start']} .. {overview['coverage_end']}",
    )
    last = by_hour[labels[-1]]
    _check(
        checks,
        "last_hour_matches",
        overview["last_complete_hour"]["router_transactions"] == int(last["router_transactions"])
        and overview["last_complete_hour"]["transaction_senders"] == int(last["transaction_senders"]),
        "overview last hour",
    )
    window = overview["verified_window"]
    union: set[str] = set()
    for record in hour_records:
        union.update(record["senders"])
    _check(
        checks,
        "window_union",
        window["router_transactions"] == sum(int(record["router_transactions"]) for record in hour_records)
        and window["transaction_senders"] == len(union)
        and window["complete_hours"] == len(hour_records),
        "verified window is a sum of transactions and a union of senders",
    )
    previous_label = (_hour_dt(labels[-1]) - timedelta(hours=1)).strftime("%Y-%m-%dT%H")
    previous = by_hour.get(previous_label)
    change = overview["last_complete_hour"]["transaction_change_vs_previous_complete_hour"]
    if previous is None or int(previous["router_transactions"]) == 0:
        _check(checks, "hour_change", change is None, "hour-over-hour change withheld")
    else:
        expected = (int(last["router_transactions"]) - int(previous["router_transactions"])) / int(previous["router_transactions"])
        _check(checks, "hour_change", change == expected, "hour-over-hour change")

    enabled = [rule for rule in rules if rule.get("enabled_for_metrics")]
    _check(checks, "enabled_rules", len(enabled) >= 1, f"{len(enabled)} enabled rules")
    for rule in enabled:
        evidence = bool(rule.get("source_urls")) and rule.get("confidence_level") == "high"
        address_ok = ADDRESS.match(rule.get("contract_address", "").lower())
        topic_ok = isinstance(rule.get("event_topic0"), str) and rule["event_topic0"].startswith("0x")
        _check(
            checks,
            f"rule_{rule['rule_id']}",
            evidence and address_ok and topic_ok and rule.get("chain_id") == 56,
            rule["rule_id"],
        )
    low_enabled = [rule["rule_id"] for rule in enabled if rule.get("confidence_level") == "low"]
    _check(checks, "low_confidence_excluded", not low_enabled, ",".join(low_enabled) or "none")
    _check(
        checks,
        "single_service_share_hidden",
        docs["chain_distribution"]["chains"][0]["share_of_tracked_chains"] is None,
        "one-chain share is null",
    )
    _check(checks, "usd_not_published", overview.get("usd_volume_published") is False, "no USD volume")

    samples = [item for item in audit.get("samples", []) if item.get("passed")]
    _check(checks, "sample_count", len(samples) >= 10, f"{len(samples)} passed in-window samples")
    bad_sample = False
    for sample in samples:
        record = by_hour.get(sample.get("date"))
        block = sample.get("block_number")
        if sample.get("status") != "0x1" or int(sample.get("router_log_count") or 0) < 1:
            bad_sample = True
        if not TX.match(str(sample.get("tx_hash", ""))):
            bad_sample = True
        sender = str(sample.get("tx_from", ""))
        if not ADDRESS.match(sender):
            bad_sample = True
        if record is None or sender not in record["senders"]:
            bad_sample = True
        if record is None or not isinstance(block, int) or not (int(record["from_block"]) <= block < int(record["to_block_exclusive"])):
            bad_sample = True
    _check(checks, "sample_semantics", not bad_sample, "samples are successful in-window router-event transactions")

    manifest = docs["manifest"]
    _check(
        checks,
        "manifest_counts",
        manifest["record_counts"]["router_transactions"] == sum(int(record["router_transactions"]) for record in hour_records)
        and manifest["record_counts"]["complete_hours"] == len(hour_records)
        and manifest["window_type"] == "finalized_utc_hour",
        "manifest totals",
    )
    ok = all(item["passed"] for item in checks)
    return {"ok": ok, "checks": checks}
