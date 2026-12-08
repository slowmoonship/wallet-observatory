"""Incremental BNB Chain log collection for enabled attribution rules."""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from observatory.config import (
    CANARY_PAIR,
    CANARY_SPAN,
    CANARY_TOPIC,
    DAILY_DIR,
    DATA,
    FINALITY_BLOCKS,
    HORIZON_SEARCH_BLOCKS,
    HOUR_DIR,
    HOUR_SENDER_DIR,
    LOG_CHUNK_BLOCKS,
    MIN_LOG_CHUNK_BLOCKS,
    MIN_SAMPLE_AUDITS,
    REGISTRY,
    SCHEMA_VERSION,
    SENDER_DIR,
    STATE_DIR,
    TMP_DIR,
    TOPIC0,
    TX_BATCH_SIZE,
)
from observatory.compute import dedupe_events
from observatory.rpc import RpcError, RpcLimitError, RpcPool

INCLUDED_TOPIC = TOPIC0


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def write_json(path: Path, payload: Any) -> None:
    atomic_write(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_registry() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    wallets = json.loads((REGISTRY / "wallets.json").read_text(encoding="utf-8"))
    contracts = json.loads((REGISTRY / "contracts.json").read_text(encoding="utf-8"))
    rules = json.loads((REGISTRY / "attribution_rules.json").read_text(encoding="utf-8"))
    return wallets, contracts, rules


class Chain:
    def __init__(self, pool: RpcPool):
        self.pool = pool
        self._time: dict[int, int] = {}
        self._code: dict[tuple[str, int], str] = {}
        self.head_block, self.head_time = self._read_head()

    def _read_head(self) -> tuple[int, int]:
        block_number = int(self.pool.call("eth_blockNumber", []), 16)
        # Stay a little behind the absolute tip when reading the timestamp.
        stable = max(1, block_number - 20)
        stamp = self.time(stable)
        return stable, stamp

    def time(self, block: int) -> int:
        if block not in self._time:
            payload = self.pool.call("eth_getBlockByNumber", [hex(block), False])
            if not payload:
                raise RpcError(f"block {block} is not available")
            self._time[block] = int(payload["timestamp"], 16)
        return self._time[block]

    def code_at(self, address: str, block: int) -> str:
        key = (address.lower(), block)
        if key not in self._code:
            self._code[key] = self.pool.call("eth_getCode", [address, hex(block)])
        return self._code[key]

    def block_at_or_after(self, timestamp: int) -> int:
        head = self.head_block
        if self.time(head) < timestamp:
            raise RpcError("chain head is older than the requested timestamp")
        guess = min(head, max(1, head - int((self.time(head) - timestamp) / 0.45)))
        low = 1
        high = head
        for _ in range(6):
            stamp = self.time(guess)
            if stamp < timestamp:
                low = max(low, guess)
            else:
                high = min(high, guess)
            if high <= low + 1:
                break
            delta = int(round((timestamp - stamp) / 0.45))
            if delta == 0:
                delta = 1 if stamp < timestamp else -1
            guess = min(high - 1, max(low + 1, guess + delta))
        while low + 1 < high:
            mid = (low + high) // 2
            if self.time(mid) < timestamp:
                low = mid
            else:
                high = mid
        if self.time(high) < timestamp or (high > 1 and self.time(high - 1) >= timestamp):
            raise RpcError(f"block boundary is not exact at {high}")
        return high


def _append_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, separators=(",", ":")) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _raw_logs(pool: RpcPool, address: str, topic0: str, start: int, end: int) -> list[dict[str, Any]]:
    """Logs in [start, end). An empty list is returned as-is and is not proof of inactivity."""
    size = min(LOG_CHUNK_BLOCKS, max(1, end - start))
    cursor = start
    found: list[dict[str, Any]] = []
    while cursor < end:
        upper = min(end, cursor + size)
        try:
            logs = pool.call(
                "eth_getLogs",
                [
                    {
                        "fromBlock": hex(cursor),
                        "toBlock": hex(upper - 1),
                        "address": address,
                        "topics": [topic0],
                    }
                ],
                timeout=60,
                attempts=4,
            )
        except RpcLimitError:
            if size <= MIN_LOG_CHUNK_BLOCKS:
                raise
            size = max(MIN_LOG_CHUNK_BLOCKS, size // 2)
            print(f"  log range limited, chunk={size} block={cursor}", flush=True)
            continue
        found.extend(logs or [])
        cursor = upper
        if size < LOG_CHUNK_BLOCKS:
            size = min(LOG_CHUNK_BLOCKS, size * 2)
    return found


def _canary_count(pool: RpcPool, start: int, end: int) -> int:
    return len(_raw_logs(pool, CANARY_PAIR, CANARY_TOPIC, start, end))


def get_logs(pool: RpcPool, address: str, topic0: str, start: int, end: int) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    size = LOG_CHUNK_BLOCKS
    cursor = start
    while cursor < end:
        upper = min(end, cursor + size)
        try:
            logs = pool.call(
                "eth_getLogs",
                [
                    {
                        "fromBlock": hex(cursor),
                        "toBlock": hex(upper - 1),
                        "address": address,
                        "topics": [topic0],
                    }
                ],
                timeout=60,
                attempts=4,
            )
        except RpcLimitError:
            if size <= MIN_LOG_CHUNK_BLOCKS:
                raise
            size = max(MIN_LOG_CHUNK_BLOCKS, size // 2)
            print(f"  log range limited, chunk={size} block={cursor}", flush=True)
            continue
        batch = []
        for log in logs or []:
            topics = log.get("topics") or []
            topic3 = None
            if len(topics) > 3:
                topic3 = "0x" + topics[3][-40:].lower()
            batch.append(
                {
                    "b": int(log["blockNumber"], 16),
                    "t": log["transactionHash"].lower(),
                    "i": int(log["logIndex"], 16),
                    "c": log["address"].lower(),
                    "s3": topic3,
                }
            )
        if not batch:
            proof = _canary_count(pool, cursor, upper)
            if proof <= 0:
                raise RpcError(
                    f"empty logs at {cursor}-{upper - 1} and the activity canary is also empty; refusing a false zero"
                )
            print(f"  logs {cursor}-{upper - 1} +0 canary {proof}", flush=True)
        else:
            print(f"  logs {cursor}-{upper - 1} +{len(batch)} total {len(events) + len(batch)}", flush=True)
        events.extend(batch)
        cursor = upper
        if size < LOG_CHUNK_BLOCKS:
            size = min(LOG_CHUNK_BLOCKS, size * 2)
    return events


def find_log_horizon(pool: RpcPool, finalized_block: int) -> int:
    """Oldest block, within the search window, where the canary pair still returns logs."""
    span = CANARY_SPAN

    def positive(start: int) -> bool:
        if start < 1:
            return False
        count = _canary_count(pool, start, start + span)
        if count <= 0:
            count = _canary_count(pool, start, start + span)
        print(f"canary {start}-{start + span - 1} n={count}", flush=True)
        return count > 0

    recent = max(1, finalized_block - 20_000)
    if not positive(recent):
        raise RpcError("canary found no recent logs; refusing to treat empty router logs as zero")
    low = max(1, finalized_block - HORIZON_SEARCH_BLOCKS)
    high = recent
    if positive(low):
        print(f"log horizon at or before block {low}", flush=True)
        return low
    while high - low > span:
        mid = (low + high) // 2
        if positive(mid):
            high = mid
        else:
            low = mid
    print(f"log horizon block {high}", flush=True)
    return high


def hour_id(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H")


def parse_hour(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc)


def plan_hours(chain: Chain, horizon_block: int, finalized_block: int) -> list[tuple[str, int, int]]:
    """Complete UTC hours fully inside [horizon_block, finalized_block]."""
    if finalized_block <= horizon_block:
        return []
    cache_path = STATE_DIR / "block_bounds.json"
    cache: dict[str, int] = load_json(cache_path, {})
    start_ts = chain.time(horizon_block)
    end_ts = chain.time(finalized_block)
    first = datetime.fromtimestamp(start_ts, timezone.utc).replace(minute=0, second=0, microsecond=0)
    if start_ts > int(first.timestamp()):
        first += timedelta(hours=1)
    last_end = datetime.fromtimestamp(end_ts, timezone.utc).replace(minute=0, second=0, microsecond=0)
    planned: list[tuple[str, int, int]] = []
    cursor = first
    while cursor < last_end:
        nxt = cursor + timedelta(hours=1)
        start_key = str(int(cursor.timestamp()))
        end_key = str(int(nxt.timestamp()))
        if start_key not in cache:
            cache[start_key] = chain.block_at_or_after(int(cursor.timestamp()))
        if end_key not in cache:
            cache[end_key] = chain.block_at_or_after(int(nxt.timestamp()))
        start_block = cache[start_key]
        end_block = cache[end_key]
        label = hour_id(cursor)
        if start_block >= horizon_block and end_block <= finalized_block and start_block < end_block:
            planned.append((label, start_block, end_block))
            print(f"bound {label} blocks {start_block}-{end_block - 1}", flush=True)
        else:
            print(f"skip partial {label} blocks {start_block}-{end_block - 1}", flush=True)
        cursor = nxt
    write_json(cache_path, cache)
    return planned


def fetch_senders(
    pool: RpcPool,
    transactions: list[str],
    on_batch: Any | None = None,
) -> dict[str, str]:
    pending = list(dict.fromkeys(transactions))
    found: dict[str, str] = {}
    tries: dict[str, int] = defaultdict(int)
    batch_size = TX_BATCH_SIZE
    done = 0
    while pending:
        chunk = pending[:batch_size]
        try:
            results = pool.batch([("eth_getTransactionByHash", [tx]) for tx in chunk], timeout=45)
        except RpcError as exc:
            if batch_size > 1:
                batch_size = max(1, batch_size // 2)
                print(f"  sender batch reduced to {batch_size}: {exc}", flush=True)
                continue
            raise
        retry: list[str] = []
        for tx, result in zip(chunk, results):
            if not result or not result.get("from"):
                tries[tx] += 1
                if tries[tx] >= 4:
                    raise RpcError(f"transaction unavailable after retries: {tx}")
                retry.append(tx)
                continue
            found[tx] = result["from"].lower()
        fresh = {tx: found[tx] for tx in chunk if tx in found and tx not in retry}
        if fresh and on_batch is not None:
            on_batch(fresh)
        done += len(chunk) - len(retry)
        if done and done % 2000 < batch_size:
            print(f"  senders {done}/{done + len(retry) + len(pending) - len(chunk)}", flush=True)
        pending = retry + pending[len(chunk) :]
    return found


def _pick_samples(transactions: list[str], limit: int = 12) -> list[str]:
    ordered = sorted(set(transactions))
    if len(ordered) <= limit:
        return ordered
    last = len(ordered) - 1
    indexes = {round(index * last / (limit - 1)) for index in range(limit)}
    return [ordered[index] for index in sorted(indexes)]


def target_days(chain: Chain, lookback: int) -> list[tuple[date, int, int]]:
    cache_path = STATE_DIR / "block_bounds.json"
    cache: dict[str, int] = load_json(cache_path, {})
    head_day = datetime.fromtimestamp(chain.head_time, timezone.utc).date()
    targets: list[tuple[date, int, int]] = []
    for offset in range(lookback, 0, -1):
        day = head_day - timedelta(days=offset)
        start_ts = int(datetime.combine(day, time.min, tzinfo=timezone.utc).timestamp())
        end_ts = int(datetime.combine(day + timedelta(days=1), time.min, tzinfo=timezone.utc).timestamp())
        end_key = str(end_ts)
        start_key = str(start_ts)
        if end_key not in cache:
            cache[end_key] = chain.block_at_or_after(end_ts)
        if start_key not in cache:
            cache[start_key] = chain.block_at_or_after(start_ts)
        end_block = cache[end_key]
        start_block = cache[start_key]
        print(f"bound {day.isoformat()} blocks {start_block}-{end_block - 1}", flush=True)
        if chain.head_block < end_block + FINALITY_BLOCKS:
            print(f"skip {day.isoformat()} until finality ({chain.head_block} < {end_block + FINALITY_BLOCKS})", flush=True)
            continue
        if start_block >= end_block:
            raise RpcError(f"empty block span for {day.isoformat()}")
        targets.append((day, start_block, end_block))
    write_json(cache_path, cache)
    return targets


def _day_paths(day: date) -> tuple[Path, Path]:
    return DAILY_DIR / f"{day.isoformat()}.json", SENDER_DIR / f"{day.isoformat()}.txt"


def collect_day(
    pool: RpcPool,
    day: date,
    start_block: int,
    end_block: int,
    rules: list[dict[str, Any]],
) -> None:
    meta_path, sender_path = _day_paths(day)
    if meta_path.exists() and sender_path.exists():
        print(f"keep {day.isoformat()}", flush=True)
        return
    print(f"collect {day.isoformat()} blocks {start_block}-{end_block - 1}", flush=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    cursor_path = TMP_DIR / f"{day.isoformat()}.cursor.json"
    log_path = TMP_DIR / f"{day.isoformat()}.logs.jsonl"
    sender_tmp = TMP_DIR / f"{day.isoformat()}.senders.jsonl"
    cursor = load_json(cursor_path, {"start": start_block, "end": end_block, "rules_complete": False})
    if cursor.get("start") != start_block or cursor.get("end") != end_block:
        log_path.unlink(missing_ok=True)
        sender_tmp.unlink(missing_ok=True)
        cursor = {"start": start_block, "end": end_block, "rules_complete": False}
    scan_rules = [rule for rule in rules if rule.get("scan") and rule.get("chain_id") == 56]
    included = {rule["contract_address"].lower() for rule in rules if rule.get("enabled_for_metrics")}
    if cursor.get("rules_complete") is not True or not log_path.exists():
        log_path.unlink(missing_ok=True)
        for rule in scan_rules:
            print(f"  rule {rule['rule_id']}", flush=True)
            events = get_logs(pool, rule["contract_address"], rule["event_topic0"], start_block, end_block)
            _append_jsonl(log_path, events)
        cursor["rules_complete"] = True
        write_json(cursor_path, cursor)

    raw = dedupe_events(_read_jsonl(log_path))
    per_contract_events: dict[str, int] = defaultdict(int)
    per_contract_txs: dict[str, set[str]] = defaultdict(set)
    included_txs: list[str] = []
    seen_included: set[str] = set()
    for event in raw:
        address = event["c"]
        per_contract_events[address] += 1
        per_contract_txs[address].add(event["t"])
        if address in included and event["t"] not in seen_included:
            seen_included.add(event["t"])
            included_txs.append(event["t"])
    included_event_count = sum(1 for event in raw if event["c"] in included)
    print(f"  {day.isoformat()} included txs {len(included_txs)} events {included_event_count}", flush=True)
    known_rows = _read_jsonl(sender_tmp)
    senders_by_tx = {row["t"]: row["from"] for row in known_rows if row.get("from")}
    missing = [tx for tx in included_txs if tx not in senders_by_tx]
    if missing:
        fetch_senders(
            pool,
            missing,
            on_batch=lambda mapping: _append_jsonl(
                sender_tmp, [{"t": tx, "from": sender} for tx, sender in mapping.items()]
            ),
        )
        senders_by_tx = {row["t"]: row["from"] for row in _read_jsonl(sender_tmp) if row.get("from")}
    if set(senders_by_tx) != set(included_txs):
        raise RpcError(f"sender lookup incomplete for {day.isoformat()}")
    unique_senders = sorted(set(senders_by_tx.values()))
    contracts_payload = {}
    for rule in scan_rules:
        address = rule["contract_address"].lower()
        contracts_payload[address] = {
            "event_count": per_contract_events.get(address, 0),
            "router_transactions": len(per_contract_txs.get(address, set())),
            "included_in_metrics": address in included,
        }
    record = {
        "schema_version": SCHEMA_VERSION,
        "date": day.isoformat(),
        "chain_id": 56,
        "wallet_id": "bitget_wallet",
        "from_block": start_block,
        "to_block_exclusive": end_block,
        "status": "complete",
        "collected_at": utc_now(),
        "router_transactions": len(included_txs),
        "event_count": included_event_count,
        "transaction_senders": len(unique_senders),
        "contracts": contracts_payload,
        "sample_transactions": _pick_samples(included_txs),
    }
    atomic_write(sender_path, "".join(f"{item}\n" for item in unique_senders))
    write_json(meta_path, record)
    log_path.unlink(missing_ok=True)
    sender_tmp.unlink(missing_ok=True)
    cursor_path.unlink(missing_ok=True)
    print(f"stored {day.isoformat()} txs={record['router_transactions']} senders={record['transaction_senders']}", flush=True)


def _hour_paths(label: str) -> tuple[Path, Path]:
    return HOUR_DIR / f"{label}.json", HOUR_SENDER_DIR / f"{label}.txt"


def collect_hour(
    pool: RpcPool,
    label: str,
    start_block: int,
    end_block: int,
    rules: list[dict[str, Any]],
    *,
    force: bool = False,
) -> None:
    meta_path, sender_path = _hour_paths(label)
    if meta_path.exists() and sender_path.exists() and not force:
        print(f"keep {label}", flush=True)
        return
    print(f"collect {label} blocks {start_block}-{end_block - 1}", flush=True)
    scan_rules = [rule for rule in rules if rule.get("scan") and rule.get("chain_id") == 56]
    included = {rule["contract_address"].lower() for rule in rules if rule.get("enabled_for_metrics")}
    raw_events: list[dict[str, Any]] = []
    for rule in scan_rules:
        print(f"  rule {rule['rule_id']}", flush=True)
        raw_events.extend(get_logs(pool, rule["contract_address"], rule["event_topic0"], start_block, end_block))
    raw = dedupe_events(raw_events)
    per_contract_events: dict[str, int] = defaultdict(int)
    per_contract_txs: dict[str, set[str]] = defaultdict(set)
    included_txs: list[str] = []
    seen_included: set[str] = set()
    for event in raw:
        address = event["c"]
        per_contract_events[address] += 1
        per_contract_txs[address].add(event["t"])
        if address in included and event["t"] not in seen_included:
            seen_included.add(event["t"])
            included_txs.append(event["t"])
    included_event_count = sum(1 for event in raw if event["c"] in included)
    print(f"  {label} included txs {len(included_txs)} events {included_event_count}", flush=True)
    senders_by_tx = fetch_senders(pool, included_txs) if included_txs else {}
    if set(senders_by_tx) != set(included_txs):
        raise RpcError(f"sender lookup incomplete for {label}")
    unique_senders = sorted(set(senders_by_tx.values()))
    contracts_payload = {}
    for rule in scan_rules:
        address = rule["contract_address"].lower()
        contracts_payload[address] = {
            "event_count": per_contract_events.get(address, 0),
            "router_transactions": len(per_contract_txs.get(address, set())),
            "included_in_metrics": address in included,
        }
    start_dt = parse_hour(label)
    record = {
        "schema_version": SCHEMA_VERSION,
        "hour": label,
        "date": label,
        "period_start": start_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "period_end": (start_dt + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "chain_id": 56,
        "wallet_id": "bitget_wallet",
        "from_block": start_block,
        "to_block_exclusive": end_block,
        "status": "complete",
        "collected_at": utc_now(),
        "router_transactions": len(included_txs),
        "event_count": included_event_count,
        "transaction_senders": len(unique_senders),
        "contracts": contracts_payload,
        "sample_transactions": _pick_samples(included_txs),
    }
    atomic_write(sender_path, "".join(f"{item}\n" for item in unique_senders))
    write_json(meta_path, record)
    print(f"stored {label} txs={record['router_transactions']} senders={record['transaction_senders']}", flush=True)


def load_hour_records() -> list[dict[str, Any]]:
    records = []
    if not HOUR_DIR.exists():
        return records
    for path in sorted(HOUR_DIR.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        label = record["hour"]
        sender_path = HOUR_SENDER_DIR / f"{label}.txt"
        if not sender_path.exists():
            raise FileNotFoundError(f"missing sender file for {label}")
        senders = [line.strip() for line in sender_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        record["senders"] = senders
        record["date"] = label
        records.append(record)
    return records


def recollect_hours(labels: list[str]) -> None:
    for value in labels:
        parse_hour(value)
        meta, senders = _hour_paths(value)
        meta.unlink(missing_ok=True)
        senders.unlink(missing_ok=True)


def load_day_records() -> list[dict[str, Any]]:
    records = []
    if not DAILY_DIR.exists():
        return records
    for path in sorted(DAILY_DIR.glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        sender_path = SENDER_DIR / f"{record['date']}.txt"
        if not sender_path.exists():
            raise FileNotFoundError(f"missing sender file for {record['date']}")
        senders = [line.strip() for line in sender_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        record["senders"] = senders
        records.append(record)
    return records


def probe_deployment(chain: Chain, address: str) -> int | None:
    cache_path = STATE_DIR / "deployment.json"
    cache = load_json(cache_path, {})
    key = address.lower()
    if key in cache and cache[key].get("block") is not None:
        return int(cache[key]["block"])
    head = chain.head_block
    if chain.code_at(address, head) in ("0x", "0x0"):
        cache[key] = {"block": None, "probed_at": utc_now()}
        write_json(cache_path, cache)
        return None
    low = 0
    high = head
    probe = head
    step = 1_000_000
    while probe > 0 and chain.code_at(address, probe) not in ("0x", "0x0"):
        high = probe
        probe -= step
        step = min(step * 2, 50_000_000)
    low = max(0, probe)
    while low + 1 < high:
        mid = (low + high) // 2
        if chain.code_at(address, mid) in ("0x", "0x0"):
            low = mid
        else:
            high = mid
    stamp = datetime.fromtimestamp(chain.time(high), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    cache[key] = {"block": high, "timestamp": stamp, "probed_at": utc_now()}
    write_json(cache_path, cache)
    print(f"deployment {address} block {high} at {stamp}", flush=True)
    return high


def audit_samples(pool: RpcPool, records: list[dict[str, Any]], rules: list[dict[str, Any]]) -> dict[str, Any]:
    path = DATA / "quality" / "sample_audit.json"
    existing = load_json(path, {"schema_version": SCHEMA_VERSION, "samples": []})
    by_period = {record["date"]: record for record in records}
    samples = []
    for item in existing.get("samples", []):
        if not item.get("passed"):
            continue
        record = by_period.get(item.get("date"))
        sender = str(item.get("tx_from", "")).lower()
        block = item.get("block_number")
        if record is None or not isinstance(block, int):
            continue
        if sender not in set(record["senders"]):
            continue
        if not (int(record["from_block"]) <= block < int(record["to_block_exclusive"])):
            continue
        samples.append(item)
    known = {item["tx_hash"] for item in samples}
    included = {rule["contract_address"].lower() for rule in rules if rule.get("enabled_for_metrics")}
    topic = INCLUDED_TOPIC
    needed = MIN_SAMPLE_AUDITS - len(samples)
    if needed <= 0:
        return {"schema_version": SCHEMA_VERSION, "samples": samples}

    candidates: list[tuple[dict[str, Any], str]] = []
    for record in sorted(records, key=lambda item: item["date"], reverse=True):
        for tx in record.get("sample_transactions", []):
            if tx not in known:
                candidates.append((record, tx))
    if len(samples) + len(candidates) < MIN_SAMPLE_AUDITS:
        raise RpcError("not enough in-window sample transactions to audit")

    from observatory.config import KNOWN_AMM_SWAP_TOPICS

    for record, tx in candidates:
        if len(samples) >= MIN_SAMPLE_AUDITS:
            break
        tx_payload, receipt = pool.batch(
            [
                ("eth_getTransactionByHash", [tx]),
                ("eth_getTransactionReceipt", [tx]),
            ]
        )
        if not tx_payload or not receipt:
            raise RpcError(f"sample transaction missing: {tx}")
        router_logs = []
        amm = 0
        for log in receipt.get("logs") or []:
            topics = [item.lower() for item in log.get("topics") or []]
            if not topics:
                continue
            if log.get("address", "").lower() in included and topics[0] == topic:
                router_logs.append(log)
            if topics[0] in KNOWN_AMM_SWAP_TOPICS:
                amm += 1
        tx_from = tx_payload.get("from", "").lower()
        block = int(receipt["blockNumber"], 16)
        status = receipt.get("status")
        in_senders = tx_from in set(record["senders"])
        in_range = int(record["from_block"]) <= block < int(record["to_block_exclusive"])
        passed = status == "0x1" and len(router_logs) >= 1 and in_senders and in_range and bool(tx_from)
        topic3 = None
        if router_logs and len(router_logs[0].get("topics") or []) > 3:
            topic3 = "0x" + router_logs[0]["topics"][3][-40:].lower()
        code = pool.call("eth_getCode", [tx_from, "latest"]) if tx_from else "0x"
        sample = {
            "tx_hash": tx,
            "date": record["date"],
            "block_number": block,
            "status": status,
            "tx_from": tx_from,
            "tx_to": (tx_payload.get("to") or "").lower() or None,
            "selector": (tx_payload.get("input") or "0x")[:10],
            "router_log_count": len(router_logs),
            "topic3": topic3,
            "topic3_equals_tx_from": topic3 == tx_from if topic3 else None,
            "known_amm_swap_logs": amm,
            "tx_from_is_contract": code not in ("0x", "0x0"),
            "in_day_sender_set": in_senders,
            "in_day_block_range": in_range,
            "passed": passed,
            "audited_at": utc_now(),
        }
        if not passed:
            write_json(path, {"schema_version": SCHEMA_VERSION, "samples": samples, "rejected": sample})
            raise RpcError(f"sample audit failed for {tx} on {record['date']}")
        samples.append(sample)
        known.add(tx)
        print(f"audit pass {tx}", flush=True)
    document = {"schema_version": SCHEMA_VERSION, "samples": samples}
    write_json(path, document)
    return document


def recollect(days: list[str]) -> None:
    for value in days:
        meta, senders = _day_paths(date.fromisoformat(value))
        meta.unlink(missing_ok=True)
        senders.unlink(missing_ok=True)
        for path in TMP_DIR.glob(f"{value}.*"):
            path.unlink(missing_ok=True)
