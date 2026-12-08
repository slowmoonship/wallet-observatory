"""Small JSON-RPC client with rotation, backoff, and adaptive batches."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = "wallet-observatory/0.1 (+https://github.com/slowmoonship/wallet-observatory)"


class RpcError(Exception):
    def __init__(self, message: str, code: int | None = None):
        super().__init__(message)
        self.code = code


class RpcLimitError(RpcError):
    """The node rejected the block span or response size."""


def _is_range_limit(message: str) -> bool:
    text = message.lower()
    needles = (
        "limit exceeded",
        "block range",
        "query returned more",
        "response size",
        "too large",
        "more than",
        "exceed maximum",
        "log response size exceeded",
    )
    return any(needle in text for needle in needles)


class RpcPool:
    def __init__(self, urls: list[str], min_interval: float = 0.12):
        if not urls:
            raise ValueError("at least one RPC URL is required")
        self.urls = list(urls)
        self.min_interval = min_interval
        self._i = 0
        self._last = {url: 0.0 for url in self.urls}
        self._lock = threading.Lock()
        self.used: set[str] = set()

    def _acquire(self) -> str:
        with self._lock:
            url = self.urls[self._i % len(self.urls)]
            self._i += 1
            earliest = self._last[url] + self.min_interval
            now = time.time()
            self._last[url] = max(now, earliest)
            delay = self._last[url] - now
        if delay > 0:
            time.sleep(delay)
        return url

    def _post(self, url: str, payload: Any, timeout: float) -> Any:
        body = json.dumps(payload).encode()
        request = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)

    def call(self, method: str, params: list[Any], timeout: float = 30, attempts: int = 6) -> Any:
        backoff = 0.4
        last: Exception | None = None
        for _ in range(attempts):
            url = self._acquire()
            try:
                data = self._post(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}, timeout)
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code in (403, 408, 429, 500, 502, 503, 504):
                    print(f"rpc {exc.code} {method}, retry in {backoff:.1f}s", flush=True)
                    time.sleep(backoff)
                    backoff = min(backoff * 2, 5)
                    continue
                raise RpcError(f"HTTP {exc.code} from {url}") from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last = exc
                print(f"rpc {type(exc).__name__} {method}, retry in {backoff:.1f}s", flush=True)
                time.sleep(backoff)
                backoff = min(backoff * 2, 5)
                continue
            if "error" in data:
                message = str(data["error"].get("message", data["error"]))
                code = data["error"].get("code")
                if _is_range_limit(message):
                    raise RpcLimitError(message, code)
                last = RpcError(message, code)
                time.sleep(backoff)
                backoff = min(backoff * 2, 12)
                continue
            if "result" not in data:
                last = RpcError(f"missing result from {url}")
                time.sleep(backoff)
                continue
            self.used.add(url)
            return data["result"]
        raise RpcError(f"{method} failed after retries: {last}")

    def batch(self, calls: list[tuple[str, list[Any]]], timeout: float = 40, attempts: int = 5) -> list[Any]:
        if not calls:
            return []
        payload = [
            {"jsonrpc": "2.0", "id": index, "method": method, "params": params}
            for index, (method, params) in enumerate(calls)
        ]
        backoff = 0.6
        last: Exception | None = None
        for _ in range(attempts):
            url = self._acquire()
            try:
                data = self._post(url, payload, timeout)
            except urllib.error.HTTPError as exc:
                last = exc
                if exc.code in (403, 408, 429, 500, 502, 503, 504):
                    time.sleep(backoff)
                    backoff = min(backoff * 2, 24)
                    continue
                raise RpcError(f"HTTP {exc.code} from {url}") from exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last = exc
                time.sleep(backoff)
                backoff = min(backoff * 2, 24)
                continue
            if isinstance(data, dict):
                if "error" in data:
                    message = str(data["error"].get("message", data["error"]))
                    if _is_range_limit(message):
                        raise RpcLimitError(message, data["error"].get("code"))
                    last = RpcError(message)
                    time.sleep(backoff)
                    continue
                if len(calls) == 1 and "result" in data:
                    self.used.add(url)
                    return [data["result"]]
                last = RpcError("unexpected batch object")
                time.sleep(backoff)
                continue
            if not isinstance(data, list):
                last = RpcError("unexpected batch response")
                time.sleep(backoff)
                continue
            by_id = {item.get("id"): item for item in data}
            output: list[Any] = []
            failed = False
            for index in range(len(calls)):
                item = by_id.get(index)
                if not item or "error" in item:
                    failed = True
                    last = RpcError(str((item or {}).get("error", "missing batch item")))
                    break
                output.append(item.get("result"))
            if failed:
                time.sleep(backoff)
                backoff = min(backoff * 2, 12)
                continue
            self.used.add(url)
            return output
        raise RpcError(f"batch failed after retries: {last}")
