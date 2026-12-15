#!/usr/bin/env python3
"""One tiny streaming chat completion per provider, recording the raw SSE structure.

Purpose (UPSTREAM-1215-003, approved by 孟 on 2026-12-15: three real calls, one
per provider, no retries): learn how each provider ends a stream — whether a
normal completion always carries finish_reason, what shape the closing chunk
has (delta {} vs null), whether a usage chunk follows, whether [DONE] arrives.

Key handling: the key is resolved inside this process through the application's
own resolver (auth_service.get_user_provider_api_key) and handed straight to
the HTTP client. It is never printed, logged or returned. The database is a
throwaway snapshot taken with SQLite's online backup API from a read-only
connection, so the production files are never opened read-write.

Usage: python raw_stream_probe.py <output_json>
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile
import time

import httpx

REPO = "/Users/maybee/TradingAgents-AShare"
OUT = pathlib.Path(sys.argv[1])

TARGETS = [
    ("zhipu-coding", "openai", "https://open.bigmodel.cn/api/coding/paas/v4", "glm-5.3-flash"),
    ("mimo-token-plan", "mimo", "https://token-plan-cn.xiaomimimo.com/v1", "mimo-v2.5"),
    ("deepseek", "openai", "https://api.deepseek.com/v1", "deepseek-flash"),
]
PAYLOAD_MESSAGE = "只回复两个字：收到"
MAX_TOKENS = 1024


def _scrub(text, key):
    """Remove any accidental echo of the key from a string before it is recorded."""
    return text.replace(key, "<redacted>") if key and key in text else text


def _shape(delta):
    if delta is None:
        return None
    if not isinstance(delta, dict):
        return f"<{type(delta).__name__}>"
    out = {}
    for key, value in delta.items():
        if isinstance(value, str):
            out[key] = f"str(len={len(value)})"
        elif value is None:
            out[key] = None
        else:
            out[key] = type(value).__name__
    return out


def capture(label: str, base_url: str, model: str, key: str) -> dict:
    record = {
        "label": label,
        "base_url": base_url,
        "model": model,
        "request": {
            "stream": True,
            "max_tokens": MAX_TOKENS,
            "temperature": 0,
            "message": PAYLOAD_MESSAGE,
        },
    }
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": PAYLOAD_MESSAGE}],
        "stream": True,
        "max_tokens": MAX_TOKENS,
        "temperature": 0,
    }
    events = []
    content_parts = []
    reasoning_chars = 0
    done_marker = False
    non_data_lines = 0
    started = time.time()
    first_line_at = None
    try:
        timeout = httpx.Timeout(connect=20.0, read=90.0, write=30.0, pool=10.0)
        with httpx.Client(timeout=timeout) as client:
            with client.stream(
                "POST",
                base_url.rstrip("/") + "/chat/completions",
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                },
                json=payload,
            ) as response:
                record["http_status"] = response.status_code
                record["content_type"] = response.headers.get("content-type", "")
                if response.status_code != 200:
                    body = response.read().decode("utf-8", "replace")
                    record["error_body"] = _scrub(body, key)[:400]
                for raw in response.iter_lines():
                    if first_line_at is None:
                        first_line_at = time.time()
                    if not raw.startswith("data:"):
                        if raw.strip():
                            non_data_lines += 1
                            events.append({"line": _scrub(raw, key)[:120]})
                        continue
                    data = raw[5:].strip()
                    if data == "[DONE]":
                        done_marker = True
                        events.append({"done_marker": True})
                        continue
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        events.append({"unparsed": _scrub(data, key)[:120]})
                        continue
                    choice = (chunk.get("choices") or [{}])[0] if isinstance(chunk.get("choices"), list) else {}
                    delta = choice.get("delta") if isinstance(choice, dict) else None
                    finish = choice.get("finish_reason") if isinstance(choice, dict) else None
                    item = {
                        "keys": sorted(chunk.keys()),
                        "object": chunk.get("object"),
                        "n_choices": len(chunk.get("choices") or []) if isinstance(chunk.get("choices"), list) else None,
                        "delta": _shape(delta),
                        "finish_reason": finish,
                    }
                    if chunk.get("usage") is not None:
                        item["usage"] = chunk.get("usage")
                    if isinstance(delta, dict):
                        if isinstance(delta.get("content"), str) and delta["content"]:
                            content_parts.append(delta["content"])
                        if isinstance(delta.get("reasoning_content"), str):
                            reasoning_chars += len(delta["reasoning_content"])
                    events.append(item)
    except Exception as exc:  # report, never leak the request
        record["exception"] = _scrub(f"{type(exc).__name__}: {str(exc)[:300]}", key)
    record["elapsed_sec"] = round(time.time() - started, 2)
    record["time_to_first_line_sec"] = round(first_line_at - started, 2) if first_line_at else None
    record["n_events"] = len(events)
    record["done_marker"] = done_marker
    record["non_data_lines"] = non_data_lines
    record["finish_reasons_seen"] = [e.get("finish_reason") for e in events if e.get("finish_reason")]
    record["delta_none_events"] = sum(1 for e in events if "delta" in e and e["delta"] is None)
    record["delta_empty_dict_events"] = sum(1 for e in events if e.get("delta") == {})
    record["usage_events"] = sum(1 for e in events if "usage" in e)
    record["content"] = _scrub("".join(content_parts), key)[:200]
    record["reasoning_chars"] = reasoning_chars
    record["events"] = events
    return record


def main() -> int:
    os.chdir(REPO)
    sys.dont_write_bytecode = True
    from dotenv import load_dotenv

    load_dotenv(os.path.join(REPO, ".env"))  # same as api/main.py; explicit path because this script lives outside the repo

    tmpdir = pathlib.Path(tempfile.mkdtemp(prefix="ta-live-db-"))
    db = SessionLocal = auth_service = None
    results = []
    try:
        snapshot = tmpdir / "snapshot.db"
        source = sqlite3.connect(f"file:{REPO}/tradingagents.db?mode=ro", uri=True, timeout=5)
        try:
            destination = sqlite3.connect(str(snapshot))
            source.backup(destination)
            destination.close()
        finally:
            source.close()
        os.environ["DATABASE_URL"] = f"sqlite:///{snapshot}"
        sys.path.insert(0, REPO)
        from api.database import SessionLocal
        from api.services import auth_service

        db = SessionLocal()
        user_ids = sorted({row.user_id for row in db.query(auth_service.UserLLMProviderKeyDB).all()})
        if len(user_ids) != 1:
            print(json.dumps({"abort": f"expected exactly one user with provider keys, found {len(user_ids)}"}))
            return 2
        user_id = user_ids[0]
        for label, provider, base_url, model in TARGETS:
            key = auth_service.get_user_provider_api_key(db, user_id, provider, base_url)
            if not key:
                results.append({"label": label, "base_url": base_url, "model": model, "key": "NO_KEY"})
                print(f"{label}: NO_KEY for this scope, skipped")
                continue
            print(f"{label}: calling {model} at {base_url} …", flush=True)
            record = capture(label, base_url, model, key)
            key = None
            print(
                "  status={} events={} finish={} done={} delta_none={} delta_empty={} usage_events={} "
                "elapsed={}s exception={}".format(
                    record.get("http_status"),
                    record.get("n_events"),
                    record.get("finish_reasons_seen"),
                    record.get("done_marker"),
                    record.get("delta_none_events"),
                    record.get("delta_empty_dict_events"),
                    record.get("usage_events"),
                    record.get("elapsed_sec"),
                    record.get("exception"),
                ),
                flush=True,
            )
            results.append(record)
            OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        if db is not None:
            db.close()
        shutil.rmtree(tmpdir, ignore_errors=True)
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", OUT, "| temp db removed:", not tmpdir.exists())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
