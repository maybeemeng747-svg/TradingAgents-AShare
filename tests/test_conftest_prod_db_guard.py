# [ZCODE-GUARD conftest-prod-db-guard]
"""Regression pins for the tests/conftest.py production-DB guard.

On 2026-12-07 a by-the-book ``scripts/isolated_pytest.sh`` run wrote to the
production ``tradeflow.db``: the script isolated only ``DATABASE_URL`` and
``api/services/tradeflow_service.py`` fell back to the repo-root
``tradeflow.db`` when ``TRADEFLOW_DB_PATH`` was unset, so a TestClient test
executed a real intraday observe against production data.

These tests pin:
  - the ``sqlite3.connect`` audit hook (production files, relative paths,
    ``file:`` URIs are all blocked; temp DBs still connect);
  - default isolation of ``TRADEFLOW_DB_PATH`` and ``DATABASE_URL``;
  - and, end to end through the real script in a subprocess, that the exact
    test which caused the incident leaves the production ``tradeflow.db``
    untouched (size + mtime_ns metadata only — content is never read).
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
from pathlib import Path

import pytest

from tests.conftest import PROD_DB, PROD_TF_DB

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "isolated_pytest.sh"


# ── audit hook: production targets are refused ───────────────────────────────


def test_connect_to_prod_tradeflow_db_is_blocked():
    with pytest.raises(RuntimeError, match="TA_PYTEST_PROD_DB_GUARD"):
        sqlite3.connect(str(PROD_TF_DB))


def test_connect_to_prod_tradingagents_db_is_blocked():
    with pytest.raises(RuntimeError, match="TA_PYTEST_PROD_DB_GUARD"):
        sqlite3.connect(str(PROD_DB))


def test_connect_to_relative_prod_tradeflow_db_is_blocked(monkeypatch):
    # A relative "tradeflow.db" launched from the repo root must resolve to
    # the production file and be blocked.
    monkeypatch.chdir(REPO_ROOT)
    with pytest.raises(RuntimeError, match="TA_PYTEST_PROD_DB_GUARD"):
        sqlite3.connect("tradeflow.db")


def test_connect_to_prod_tradeflow_file_uri_is_blocked():
    uri = "file:" + PROD_TF_DB.as_posix() + "?mode=ro"
    with pytest.raises(RuntimeError, match="TA_PYTEST_PROD_DB_GUARD"):
        sqlite3.connect(uri, uri=True)


def test_connect_to_temp_db_is_allowed(tmp_path):
    conn = sqlite3.connect(str(tmp_path / "allowed.db"))
    try:
        conn.execute("CREATE TABLE ok (x INTEGER)")
        conn.execute("INSERT INTO ok VALUES (1)")
        assert conn.execute("SELECT x FROM ok").fetchone() == (1,)
    finally:
        conn.close()


# ── default isolation of the env-driven DB paths ─────────────────────────────


def test_tradeflow_db_path_resolves_away_from_prod():
    from api.services.tradeflow_service import _get_tradeflow_db_path

    assert Path(_get_tradeflow_db_path()).resolve() != PROD_TF_DB


def test_sqlalchemy_database_url_resolves_away_from_prod():
    from api.database import DATABASE_URL

    assert DATABASE_URL.startswith("sqlite")
    raw_path = DATABASE_URL.replace("sqlite:///", "").replace("sqlite://", "")
    assert raw_path not in ("", ":memory:")
    assert Path(raw_path).resolve() != PROD_DB


# ── end-to-end regression pin for the 2026-12-07 incident ────────────────────


def test_isolated_pytest_run_leaves_prod_tradeflow_db_untouched():
    # 检出或 rsync 副本里可能没有生产 tradeflow.db（副本配方排除 *.db）；
    # 此时无从比对元数据，跳过而不是 FileNotFoundError 失败。
    if not PROD_TF_DB.exists():
        pytest.skip(
            "生产 tradeflow.db 不存在于本次检出/副本（无法比对 size+mtime_ns）"
        )

    def _snap() -> tuple[int, int]:
        st = os.stat(PROD_TF_DB)
        return (st.st_size, st.st_mtime_ns)

    before = _snap()
    try:
        proc = subprocess.run(
            [
                "bash",
                str(SCRIPT),
                "tests/test_tf_p0_001_runtime_fix.py",
                "-q",
                "-k",
                "test_observe_run_returns_json_not_405",
            ],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("isolated_pytest.sh subprocess exceeded the 600s timeout")
    after = _snap()

    assert proc.returncode == 0, (
        f"exit={proc.returncode}\nstdout tail:\n{proc.stdout[-2000:]}\n"
        f"stderr tail:\n{proc.stderr[-2000:]}"
    )
    assert before == after, (
        "production tradeflow.db changed (size or mtime_ns) during an "
        "isolated test run — this is the 2026-12-07 incident regression pin"
    )
