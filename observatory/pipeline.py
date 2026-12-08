"""Build, check, and publish a snapshot without replacing a good one on failure."""

from __future__ import annotations

import argparse
import shutil
import subprocess
from datetime import datetime, timezone
from urllib.parse import urlsplit

from observatory.collect import (
    Chain,
    audit_samples,
    collect_hour,
    find_log_horizon,
    load_hour_records,
    load_json,
    load_registry,
    plan_hours,
    recollect_hours,
    utc_now,
    write_json,
)
from observatory.compute import build_hour_dataset, hour_csv
from observatory.config import (
    DATA,
    FINALITY_BLOCKS,
    LATEST_DIR,
    MANIFEST_DIR,
    QUALITY_DIR,
    ROOT,
    SITE_DATA,
    STATE_DIR,
    bsc_rpc_urls,
)
from observatory.quality import evaluate_hours
from observatory.rpc import RpcPool

V2 = "0xbc1d9760bd6ca468ca9fb5ff2cfbeac35d86c973"


def _commit() -> str | None:
    try:
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    dirty = subprocess.call(["git", "diff", "--quiet"], cwd=ROOT)
    if dirty != 0:
        return sha + "-dirty"
    return sha


def _hosts(pool: RpcPool) -> list[str]:
    hosts = sorted({urlsplit(url).netloc for url in pool.used})
    return hosts or [urlsplit(url).netloc for url in pool.urls[:1]]


def publish(docs: dict, csv_text: str, report: dict) -> None:
    staging = DATA / "staging"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    names = {
        "overview": "overview.json",
        "daily_activity": "daily_activity.json",
        "chain_distribution": "chain_distribution.json",
        "contract_activity": "contract_activity.json",
        "data_health": "data_health.json",
        "manifest": "manifest.json",
    }
    passed = sum(1 for item in report["checks"] if item["passed"])
    docs["data_health"]["quality_checks"].append(
        {
            "id": "automated_checks",
            "passed": True,
            "detail": f"{passed} automated checks passed",
        }
    )
    docs["data_health"]["status"] = "pass"
    docs["manifest"]["quality_status"] = "pass"
    for key, filename in names.items():
        write_json(staging / filename, docs[key])
    (staging / "daily_activity.csv").write_text(csv_text, encoding="utf-8")

    replacement = DATA / "latest.next"
    previous = DATA / "latest.prev"
    if replacement.exists():
        shutil.rmtree(replacement)
    shutil.copytree(staging, replacement)
    if LATEST_DIR.exists():
        if previous.exists():
            shutil.rmtree(previous)
        LATEST_DIR.rename(previous)
    replacement.rename(LATEST_DIR)
    if previous.exists():
        shutil.rmtree(previous)
    shutil.rmtree(staging)

    if SITE_DATA.exists():
        shutil.rmtree(SITE_DATA)
    shutil.copytree(LATEST_DIR, SITE_DATA)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    write_json(MANIFEST_DIR / f"{stamp}.json", docs["manifest"])
    write_json(QUALITY_DIR / "quality_report.json", report)


def build_and_publish(
    records,
    contracts,
    rules,
    audit,
    collected_at,
    head_block,
    head_time,
    hosts,
    deployment,
    previous_failure,
    horizon,
) -> None:
    docs = build_hour_dataset(
        records,
        generated_at=utc_now(),
        collected_at=collected_at,
        head_block=head_block,
        head_time=head_time,
        source_commit=_commit(),
        contracts=contracts,
        rules=rules,
        audit=audit,
        previous_failure=previous_failure,
        rpc_hosts=hosts,
        deployment_block=deployment,
        log_horizon_block=horizon,
    )
    report = evaluate_hours(docs, records, rules, audit)
    write_json(QUALITY_DIR / "quality_report.json", report)
    if not report["ok"]:
        failed = [item["id"] for item in report["checks"] if not item["passed"]]
        raise RuntimeError("quality checks failed: " + ", ".join(failed[:12]))
    publish(docs, hour_csv(docs["daily_activity"]), report)


def _clear_tmp() -> None:
    tmp = DATA / "tmp"
    if not tmp.exists():
        return
    for path in tmp.iterdir():
        if path.is_file():
            path.unlink()


def run(recollect_labels: list[str], skip_collect: bool) -> int:
    _wallets, contracts, rules = load_registry()
    error_path = STATE_DIR / "last_error.json"
    state_path = STATE_DIR / "collection.json"
    state = load_json(state_path, {})
    previous_failure = load_json(error_path, None)
    try:
        if skip_collect:
            records = load_hour_records()
            audit = load_json(QUALITY_DIR / "sample_audit.json", {"samples": []})
            if not state.get("last_successful_collection_at"):
                raise RuntimeError("no successful collection to rebuild")
            if not records:
                raise RuntimeError("no hour files to rebuild")
            build_and_publish(
                records,
                contracts,
                rules,
                audit,
                state["last_successful_collection_at"],
                state.get("head_block"),
                state.get("head_time"),
                state.get("rpc_hosts") or ["cached"],
                state.get("deployment_block"),
                previous_failure,
                state.get("log_horizon_block"),
            )
        else:
            if recollect_labels:
                recollect_hours(recollect_labels)
            _clear_tmp()
            pool = RpcPool(bsc_rpc_urls(), min_interval=0.15)
            chain = Chain(pool)
            cached = load_json(STATE_DIR / "deployment.json", {})
            deployment = state.get("deployment_block")
            cached_block = (cached.get(V2) or {}).get("block")
            if cached_block is not None:
                deployment = int(cached_block)
            finalized = chain.head_block - FINALITY_BLOCKS
            horizon = find_log_horizon(pool, finalized)
            planned = plan_hours(chain, horizon, finalized)
            if not planned:
                raise RuntimeError("no complete UTC hour inside the verified log horizon")
            latest = planned[-1][0]
            for label, start, end in planned:
                collect_hour(pool, label, start, end, rules, force=(label == latest))
            records = load_hour_records()
            audit = audit_samples(pool, records, rules)
            collected_at = utc_now()
            hosts = _hosts(pool)
            head_time = datetime.fromtimestamp(chain.head_time, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            build_and_publish(
                records,
                contracts,
                rules,
                audit,
                collected_at,
                chain.head_block,
                head_time,
                hosts,
                deployment,
                previous_failure,
                horizon,
            )
            write_json(
                state_path,
                {
                    "last_successful_collection_at": collected_at,
                    "head_block": chain.head_block,
                    "head_time": head_time,
                    "finalized_block": finalized,
                    "log_horizon_block": horizon,
                    "rpc_hosts": hosts,
                    "deployment_block": deployment,
                    "published_hours": len(records),
                },
            )
        if error_path.exists():
            error_path.unlink()
        print("published snapshot", flush=True)
        return 0
    except Exception as exc:
        write_json(error_path, {"at": utc_now(), "message": str(exc)[:800]})
        print(f"pipeline failed: {exc}", flush=True)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect BNB Chain router activity and publish a snapshot")
    parser.add_argument("--recollect", action="append", default=[], help="UTC hour to rescan, YYYY-MM-DDTHH")
    parser.add_argument("--skip-collect", action="store_true")
    args = parser.parse_args(argv)
    for value in args.recollect:
        datetime.strptime(value, "%Y-%m-%dT%H")
    return run(args.recollect, args.skip_collect)
