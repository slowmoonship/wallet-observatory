"""Pure metric calculations. No network and no clock reads."""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from typing import Any

from observatory.config import (
    ATTRIBUTION_VERSION,
    FINALITY_BLOCKS,
    FRESH_HOURS,
    METHODOLOGY_VERSION,
    PROJECT_VERSION,
    SCHEMA_VERSION,
    STALE_HOURS,
)


def dedupe_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[str, int]] = set()
    output: list[dict[str, Any]] = []
    for event in events:
        key = (event["t"], int(event["i"]))
        if key in seen:
            continue
        seen.add(key)
        output.append(event)
    return output


def iter_block_chunks(start: int, end: int, size: int) -> list[tuple[int, int]]:
    """Half-open block chunks covering [start, end)."""
    if size < 1:
        raise ValueError("chunk size must be positive")
    if end < start:
        raise ValueError("end before start")
    chunks: list[tuple[int, int]] = []
    cursor = start
    while cursor < end:
        chunks.append((cursor, min(end, cursor + size)))
        cursor = chunks[-1][1]
    return chunks


def change_ratio(current: int, previous: int | None) -> float | None:
    """Same-length window change. A zero baseline is undefined, not infinity."""
    if previous is None:
        return None
    if previous == 0:
        return None
    return (current - previous) / previous


def tracked_share(totals: dict[str, int]) -> dict[str, float] | None:
    """Share among tracked services. One service is not a market share."""
    if len(totals) < 2:
        return None
    total = sum(totals.values())
    if total <= 0:
        return None
    return {key: value / total for key, value in totals.items()}


def _parse_day(value: str) -> date:
    return date.fromisoformat(value)


def trailing_window(records: dict[str, dict[str, Any]], end: date, days: int) -> list[dict[str, Any]] | None:
    if days < 1:
        raise ValueError("days must be positive")
    window: list[dict[str, Any]] = []
    for offset in range(days - 1, -1, -1):
        key = (end - timedelta(days=offset)).isoformat()
        record = records.get(key)
        if record is None:
            return None
        window.append(record)
    return window


def _sum_tx(window: list[dict[str, Any]]) -> int:
    return sum(int(day["router_transactions"]) for day in window)


def _sum_events(window: list[dict[str, Any]]) -> int:
    return sum(int(day["event_count"]) for day in window)


def _unique_senders(window: list[dict[str, Any]]) -> int:
    found: set[str] = set()
    for day in window:
        found.update(day["senders"])
    return len(found)


def _window_payload(records: dict[str, dict[str, Any]], end: date, days: int) -> dict[str, Any] | None:
    current = trailing_window(records, end, days)
    if current is None:
        return None
    prior_end = end - timedelta(days=days)
    prior = trailing_window(records, prior_end, days)
    prior_tx = _sum_tx(prior) if prior is not None else None
    prior_senders = _unique_senders(prior) if prior is not None else None
    return {
        "start": current[0]["date"],
        "end": current[-1]["date"],
        "router_transactions": _sum_tx(current),
        "transaction_senders": _unique_senders(current),
        "event_count": _sum_events(current),
        "transaction_change_vs_prior_window": change_ratio(_sum_tx(current), prior_tx),
        "sender_change_vs_prior_window": change_ratio(_unique_senders(current), prior_senders),
    }


def _iso_z(day: date) -> str:
    return datetime(day.year, day.month, day.day, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_daily_series(records: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    if not records:
        return []
    start = min(_parse_day(key) for key in records)
    end = max(_parse_day(key) for key in records)
    series: list[dict[str, Any]] = []
    cursor = start
    ordered: list[dict[str, Any] | None] = []
    while cursor <= end:
        ordered.append(records.get(cursor.isoformat()))
        cursor += timedelta(days=1)
    for index, record in enumerate(ordered):
        if record is None:
            day = start + timedelta(days=index)
            series.append(
                {
                    "date": day.isoformat(),
                    "status": "missing",
                    "router_transactions": None,
                    "transaction_senders": None,
                    "event_count": None,
                    "trailing_7d_average_router_transactions": None,
                    "from_block": None,
                    "to_block_exclusive": None,
                }
            )
            continue
        average = None
        if index >= 6:
            window = ordered[index - 6 : index + 1]
            if all(item is not None for item in window):
                average = sum(int(item["router_transactions"]) for item in window) / 7
        series.append(
            {
                "date": record["date"],
                "status": "complete",
                "router_transactions": int(record["router_transactions"]),
                "transaction_senders": int(record["transaction_senders"]),
                "event_count": int(record["event_count"]),
                "trailing_7d_average_router_transactions": average,
                "from_block": int(record["from_block"]),
                "to_block_exclusive": int(record["to_block_exclusive"]),
            }
        )
    return series


def _contract_rows(records: list[dict[str, Any]], registry_contracts: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_address = {item["contract_address"].lower(): item for item in registry_contracts}
    totals: dict[str, dict[str, int]] = {}
    for record in records:
        for address, stats in record.get("contracts", {}).items():
            bucket = totals.setdefault(address.lower(), {"router_transactions": 0, "event_count": 0})
            bucket["router_transactions"] += int(stats["router_transactions"])
            bucket["event_count"] += int(stats["event_count"])
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rule in rules:
        address = rule["contract_address"].lower()
        if rule.get("chain_id") != 56 or address in seen:
            continue
        if not rule.get("scan") and address not in totals:
            continue
        seen.add(address)
        contract = by_address.get(address, {})
        stats = totals.get(address, {"router_transactions": 0, "event_count": 0})
        rows.append(
            {
                "wallet_id": rule["wallet_id"],
                "chain_id": 56,
                "chain_name": "BNB Chain",
                "contract_address": address,
                "contract_name": contract.get("contract_name"),
                "contract_type": contract.get("contract_type"),
                "contract_version": contract.get("contract_version"),
                "included_in_metrics": bool(rule.get("enabled_for_metrics")),
                "confidence_level": rule.get("confidence_level"),
                "router_transactions": stats["router_transactions"],
                "event_count": stats["event_count"],
                "explorer_url": f"https://bscscan.com/address/{address}",
                "source_urls": rule.get("source_urls") or contract.get("source_urls") or [],
                "evidence_summary": contract.get("evidence_description"),
                "deployment_block": contract.get("deployment_block"),
                "known_limitations": rule.get("limitations"),
            }
        )
    rows.sort(key=lambda item: (not item["included_in_metrics"], item["contract_address"]))
    return rows


def build_dataset(
    day_records: list[dict[str, Any]],
    *,
    generated_at: str,
    collected_at: str,
    head_block: int | None,
    head_time: str | None,
    source_commit: str | None,
    contracts: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    audit: dict[str, Any],
    previous_failure: dict[str, Any] | None,
    rpc_hosts: list[str],
    deployment_block: int | None = None,
) -> dict[str, Any]:
    """Build the public JSON documents from complete day records."""
    if deployment_block is not None:
        contracts = [dict(item) for item in contracts]
        for item in contracts:
            if item.get("contract_address", "").lower() == "0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973":
                item["deployment_block"] = deployment_block

    by_date = {record["date"]: record for record in day_records}
    series = build_daily_series(by_date)
    complete = [record for record in day_records]
    complete.sort(key=lambda item: item["date"])

    if not complete:
        raise ValueError("no complete days")

    end = _parse_day(complete[-1]["date"])
    start = _parse_day(complete[0]["date"])
    coverage_start = _iso_z(start)
    coverage_end = _iso_z(end + timedelta(days=1))
    source_as_of = coverage_end

    last = complete[-1]
    previous = by_date.get((end - timedelta(days=1)).isoformat())
    last_payload = {
        "date": last["date"],
        "router_transactions": int(last["router_transactions"]),
        "transaction_senders": int(last["transaction_senders"]),
        "event_count": int(last["event_count"]),
        "transaction_change_vs_previous_complete_day": change_ratio(
            int(last["router_transactions"]),
            int(previous["router_transactions"]) if previous else None,
        ),
        "sender_change_vs_previous_complete_day": change_ratio(
            int(last["transaction_senders"]),
            int(previous["transaction_senders"]) if previous else None,
        ),
    }

    included_rules = [rule for rule in rules if rule.get("enabled_for_metrics")]
    verified_contracts = len({rule["contract_address"].lower() for rule in included_rules})
    contract_rows = _contract_rows(complete, contracts, [rule for rule in rules if rule.get("scan") or rule.get("enabled_for_metrics")])

    overview = {
        "schema_version": SCHEMA_VERSION,
        "project_version": PROJECT_VERSION,
        "wallet_id": "bitget_wallet",
        "display_name": "Bitget Wallet",
        "metric_kind": "attributed_router_transactions",
        "window_type": "complete_utc_day",
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
        "complete_day_count": len(complete),
        "generated_at": generated_at,
        "source_data_as_of": source_as_of,
        "last_successful_collection_at": collected_at,
        "last_complete_day": last_payload,
        "last_7_complete_days": _window_payload(by_date, end, 7),
        "last_30_complete_days": _window_payload(by_date, end, 30),
        "tracked_chains": 1,
        "verified_contracts": verified_contracts,
        "tracked_services": ["bitget_wallet"],
        "usd_volume_published": False,
    }

    daily = {
        "schema_version": SCHEMA_VERSION,
        "project_version": PROJECT_VERSION,
        "timezone": "UTC",
        "window_type": "complete_utc_day",
        "wallet_id": "bitget_wallet",
        "chain_id": 56,
        "series": series,
    }
    dataset_version = hashlib.sha256(
        json.dumps(
            [
                {
                    "date": point["date"],
                    "status": point["status"],
                    "router_transactions": point["router_transactions"],
                    "transaction_senders": point["transaction_senders"],
                    "event_count": point["event_count"],
                }
                for point in series
            ],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()

    total_tx = sum(int(record["router_transactions"]) for record in complete)
    total_events = sum(int(record["event_count"]) for record in complete)
    all_senders: set[str] = set()
    for record in complete:
        all_senders.update(record["senders"])

    chain = {
        "schema_version": SCHEMA_VERSION,
        "chains": [
            {
                "chain_id": 56,
                "chain_name": "BNB Chain",
                "status": "measured",
                "coverage_start": coverage_start,
                "coverage_end": coverage_end,
                "router_transactions": total_tx,
                "transaction_senders": len(all_senders),
                "event_count": total_events,
                "verified_contracts": verified_contracts,
                "monitored_contracts": len(contract_rows),
                "share_of_tracked_chains": None,
                "note": "Only BNB Chain is measured in V0.1. A one-chain share is not shown.",
            }
        ],
    }
    contracts_doc = {"schema_version": SCHEMA_VERSION, "contracts": contract_rows}

    passed_audits = [item for item in audit.get("samples", []) if item.get("passed")]
    health_checks = [
        {"id": "complete_days", "passed": len(complete) > 0, "detail": f"{len(complete)} complete UTC days"},
        {"id": "sample_audit", "passed": len(passed_audits) >= 10, "detail": f"{len(passed_audits)} passed samples"},
        {"id": "usd_volume_withheld", "passed": True, "detail": "USD volume is not published"},
    ]
    health = {
        "schema_version": SCHEMA_VERSION,
        "status": "pass",
        "staleness_basis": "last_successful_collection_at",
        "fresh_within_hours": FRESH_HOURS,
        "stale_after_hours": STALE_HOURS,
        "last_successful_collection_at": collected_at,
        "last_successful_build_at": generated_at,
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
        "head_block": head_block,
        "head_time": head_time,
        "chains": ["BNB Chain"],
        "wallets": ["Bitget Wallet"],
        "verified_contracts": verified_contracts,
        "methodology_version": METHODOLOGY_VERSION,
        "attribution_version": ATTRIBUTION_VERSION,
        "sources": [
            {
                "id": host,
                "role": "bnb_chain_json_rpc",
                "status": "used",
            }
            for host in rpc_hosts
        ],
        "failed_sources": [],
        "previous_failure": previous_failure,
        "quality_checks": health_checks,
        "notes": [
            "Counts use complete UTC days. The current UTC day is excluded until it is over and finalized.",
            "Router transactions are successful transactions that emitted the measured aggregator event. They are not decoded USD swaps.",
            "Transaction senders are transaction from-addresses. Some are contracts or relayers, not wallet end users.",
        ],
    }
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "project_version": PROJECT_VERSION,
        "dataset_version": dataset_version,
        "generated_at": generated_at,
        "source_data_as_of": source_as_of,
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
        "covered_chains": [56],
        "covered_wallets": ["bitget_wallet"],
        "enabled_attribution_rules": [rule["rule_id"] for rule in included_rules],
        "successful_sources": rpc_hosts,
        "failed_sources": [],
        "record_counts": {
            "complete_days": len(complete),
            "router_transactions": total_tx,
            "events": total_events,
            "transaction_senders": len(all_senders),
            "sample_audits_passed": len(passed_audits),
        },
        "quality_status": "pass",
        "methodology_version": METHODOLOGY_VERSION,
        "attribution_version": ATTRIBUTION_VERSION,
        "source_code_commit": source_commit,
        "finality_blocks": FINALITY_BLOCKS,
        "window_type": "complete_utc_day",
    }
    return {
        "overview": overview,
        "daily_activity": daily,
        "chain_distribution": chain,
        "contract_activity": contracts_doc,
        "data_health": health,
        "manifest": manifest,
    }


def _parse_hour(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)


def build_hour_series(records: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    if not records:
        return []
    start = min(_parse_hour(key) for key in records)
    end = max(_parse_hour(key) for key in records)
    ordered: list[dict[str, Any] | None] = []
    cursor = start
    while cursor <= end:
        ordered.append(records.get(cursor.strftime("%Y-%m-%dT%H")))
        cursor += timedelta(hours=1)
    series: list[dict[str, Any]] = []
    for index, record in enumerate(ordered):
        moment = start + timedelta(hours=index)
        label = moment.strftime("%Y-%m-%dT%H")
        if record is None:
            series.append(
                {
                    "hour": label,
                    "date": label,
                    "period_start": moment.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "period_end": (moment + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "status": "missing",
                    "router_transactions": None,
                    "transaction_senders": None,
                    "event_count": None,
                    "trailing_7h_average_router_transactions": None,
                    "from_block": None,
                    "to_block_exclusive": None,
                }
            )
            continue
        average = None
        if index >= 6:
            window = ordered[index - 6 : index + 1]
            if all(item is not None for item in window):
                average = sum(int(item["router_transactions"]) for item in window) / 7
        series.append(
            {
                "hour": label,
                "date": label,
                "period_start": record["period_start"],
                "period_end": record["period_end"],
                "status": "complete",
                "router_transactions": int(record["router_transactions"]),
                "transaction_senders": int(record["transaction_senders"]),
                "event_count": int(record["event_count"]),
                "trailing_7h_average_router_transactions": average,
                "from_block": int(record["from_block"]),
                "to_block_exclusive": int(record["to_block_exclusive"]),
            }
        )
    return series


def build_hour_dataset(
    hour_records: list[dict[str, Any]],
    *,
    generated_at: str,
    collected_at: str,
    head_block: int | None,
    head_time: str | None,
    source_commit: str | None,
    contracts: list[dict[str, Any]],
    rules: list[dict[str, Any]],
    audit: dict[str, Any],
    previous_failure: dict[str, Any] | None,
    rpc_hosts: list[str],
    deployment_block: int | None = None,
    log_horizon_block: int | None = None,
) -> dict[str, Any]:
    """Public documents for complete UTC hours inside a verified log window."""
    if deployment_block is not None:
        contracts = [dict(item) for item in contracts]
        for item in contracts:
            if item.get("contract_address", "").lower() == "0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973":
                item["deployment_block"] = deployment_block

    by_hour = {record["hour"]: record for record in hour_records}
    series = build_hour_series(by_hour)
    complete = sorted(hour_records, key=lambda item: item["hour"])
    if not complete:
        raise ValueError("no complete hours")

    first = complete[0]
    last = complete[-1]
    previous = by_hour.get((_parse_hour(last["hour"]) - timedelta(hours=1)).strftime("%Y-%m-%dT%H"))
    coverage_start = first["period_start"]
    coverage_end = last["period_end"]
    last_payload = {
        "hour": last["hour"],
        "date": last["hour"],
        "period_start": last["period_start"],
        "period_end": last["period_end"],
        "router_transactions": int(last["router_transactions"]),
        "transaction_senders": int(last["transaction_senders"]),
        "event_count": int(last["event_count"]),
        "transaction_change_vs_previous_complete_hour": change_ratio(
            int(last["router_transactions"]),
            int(previous["router_transactions"]) if previous else None,
        ),
        "sender_change_vs_previous_complete_hour": change_ratio(
            int(last["transaction_senders"]),
            int(previous["transaction_senders"]) if previous else None,
        ),
    }
    total_tx = sum(int(record["router_transactions"]) for record in complete)
    total_events = sum(int(record["event_count"]) for record in complete)
    all_senders: set[str] = set()
    for record in complete:
        all_senders.update(record["senders"])

    included_rules = [rule for rule in rules if rule.get("enabled_for_metrics")]
    verified_contracts = len({rule["contract_address"].lower() for rule in included_rules})
    contract_rows = _contract_rows(complete, contracts, [rule for rule in rules if rule.get("scan") or rule.get("enabled_for_metrics")])

    overview = {
        "schema_version": SCHEMA_VERSION,
        "project_version": PROJECT_VERSION,
        "wallet_id": "bitget_wallet",
        "display_name": "Bitget Wallet",
        "metric_kind": "attributed_router_transactions",
        "window_type": "finalized_utc_hour",
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
        "complete_hour_count": len(complete),
        "generated_at": generated_at,
        "source_data_as_of": coverage_end,
        "last_successful_collection_at": collected_at,
        "log_horizon_block": log_horizon_block,
        "verified_window": {
            "start": coverage_start,
            "end": coverage_end,
            "router_transactions": total_tx,
            "transaction_senders": len(all_senders),
            "event_count": total_events,
            "complete_hours": len(complete),
        },
        "last_complete_hour": last_payload,
        "tracked_chains": 1,
        "verified_contracts": verified_contracts,
        "tracked_services": ["bitget_wallet"],
        "usd_volume_published": False,
    }
    activity = {
        "schema_version": SCHEMA_VERSION,
        "project_version": PROJECT_VERSION,
        "timezone": "UTC",
        "window_type": "finalized_utc_hour",
        "wallet_id": "bitget_wallet",
        "chain_id": 56,
        "series": series,
    }
    dataset_version = hashlib.sha256(
        json.dumps(
            [
                {
                    "hour": point["hour"],
                    "status": point["status"],
                    "router_transactions": point["router_transactions"],
                    "transaction_senders": point["transaction_senders"],
                    "event_count": point["event_count"],
                }
                for point in series
            ],
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    chain = {
        "schema_version": SCHEMA_VERSION,
        "chains": [
            {
                "chain_id": 56,
                "chain_name": "BNB Chain",
                "status": "measured",
                "coverage_start": coverage_start,
                "coverage_end": coverage_end,
                "router_transactions": total_tx,
                "transaction_senders": len(all_senders),
                "event_count": total_events,
                "verified_contracts": verified_contracts,
                "monitored_contracts": len(contract_rows),
                "share_of_tracked_chains": None,
                "note": "Only BNB Chain is measured in V0.1, and only inside the public RPC log horizon. A one-chain share is not shown.",
            }
        ],
    }
    passed_audits = [item for item in audit.get("samples", []) if item.get("passed")]
    health = {
        "schema_version": SCHEMA_VERSION,
        "status": "pass",
        "staleness_basis": "last_successful_collection_at",
        "fresh_within_hours": FRESH_HOURS,
        "stale_after_hours": STALE_HOURS,
        "last_successful_collection_at": collected_at,
        "last_successful_build_at": generated_at,
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
        "log_horizon_block": log_horizon_block,
        "head_block": head_block,
        "head_time": head_time,
        "chains": ["BNB Chain"],
        "wallets": ["Bitget Wallet"],
        "verified_contracts": verified_contracts,
        "methodology_version": METHODOLOGY_VERSION,
        "attribution_version": ATTRIBUTION_VERSION,
        "sources": [{"id": host, "role": "bnb_chain_json_rpc", "status": "used"} for host in rpc_hosts],
        "failed_sources": [],
        "previous_failure": previous_failure,
        "quality_checks": [
            {"id": "complete_hours", "passed": len(complete) > 0, "detail": f"{len(complete)} complete UTC hours"},
            {"id": "sample_audit", "passed": len(passed_audits) >= 10, "detail": f"{len(passed_audits)} passed samples"},
            {"id": "usd_volume_withheld", "passed": True, "detail": "USD volume is not published"},
        ],
        "notes": [
            "Counts use complete UTC hours that sit entirely inside the node's retained log window and at least 1,200 blocks behind the chain head.",
            "Public BNB Chain endpoints return an empty log array outside that window. Those ranges are not stored as zero.",
            "Router transactions are successful transactions that emitted the measured aggregator event. They are not decoded USD swaps.",
            "Transaction senders are transaction from-addresses. Some are contracts or relayers, not wallet end users.",
        ],
    }
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "project_version": PROJECT_VERSION,
        "dataset_version": dataset_version,
        "generated_at": generated_at,
        "source_data_as_of": coverage_end,
        "coverage_start": coverage_start,
        "coverage_end": coverage_end,
        "covered_chains": [56],
        "covered_wallets": ["bitget_wallet"],
        "enabled_attribution_rules": [rule["rule_id"] for rule in included_rules],
        "successful_sources": rpc_hosts,
        "failed_sources": [],
        "record_counts": {
            "complete_hours": len(complete),
            "router_transactions": total_tx,
            "events": total_events,
            "transaction_senders": len(all_senders),
            "sample_audits_passed": len(passed_audits),
        },
        "quality_status": "pass",
        "methodology_version": METHODOLOGY_VERSION,
        "attribution_version": ATTRIBUTION_VERSION,
        "source_code_commit": source_commit,
        "finality_blocks": FINALITY_BLOCKS,
        "log_horizon_block": log_horizon_block,
        "window_type": "finalized_utc_hour",
    }
    return {
        "overview": overview,
        "daily_activity": activity,
        "chain_distribution": chain,
        "contract_activity": {"schema_version": SCHEMA_VERSION, "contracts": contract_rows},
        "data_health": health,
        "manifest": manifest,
    }


def hour_csv(activity: dict[str, Any]) -> str:
    lines = ["hour,status,router_transactions,transaction_senders,event_count"]
    for point in activity["series"]:
        if point["status"] != "complete":
            lines.append(f"{point['hour']},missing,,,")
            continue
        lines.append(
            ",".join(
                [
                    point["hour"],
                    "complete",
                    str(point["router_transactions"]),
                    str(point["transaction_senders"]),
                    str(point["event_count"]),
                ]
            )
        )
    return "\n".join(lines) + "\n"


def daily_csv(daily: dict[str, Any]) -> str:
    lines = ["date,status,router_transactions,transaction_senders,event_count"]
    for point in daily["series"]:
        if point["status"] != "complete":
            lines.append(f"{point['date']},missing,,,")
            continue
        lines.append(
            ",".join(
                [
                    point["date"],
                    "complete",
                    str(point["router_transactions"]),
                    str(point["transaction_senders"]),
                    str(point["event_count"]),
                ]
            )
        )
    return "\n".join(lines) + "\n"
