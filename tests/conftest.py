"""Pytest-wide safeguards.

Why the hard production-DB guard exists: on 2026-12-07 a by-the-book
``scripts/isolated_pytest.sh`` run wrote to the production ``tradeflow.db``
— the script isolated only ``DATABASE_URL``, while
``api/services/tradeflow_service.py`` falls back to the repo-root
``tradeflow.db`` when ``TRADEFLOW_DB_PATH`` is unset, and one TestClient
test then ran a real intraday observe against it.

What this module does:

  - default isolation: when ``DATABASE_URL`` / ``TRADEFLOW_DB_PATH`` are
    unset (or point at the repo-root production DBs) they are redirected to
    throwaway sqlite files inside one temp dir;
  - a hard guard: a ``sys.addaudithook`` listens on ``sqlite3.connect`` and
    raises ``RuntimeError("TA_PYTEST_PROD_DB_GUARD: ...")`` whenever a
    connection target resolves to the repo-root ``tradingagents.db`` or
    ``tradeflow.db``. There is no off switch on purpose.

What it does NOT block: only ``sqlite3.connect`` calls targeting those two
production files are intercepted. Renaming/copying a production DB to
another path, or connecting through a driver other than ``sqlite3``, is
outside this guard; those remain the job of
``scripts/subagent_guard.py protected`` metadata comparisons. An
interpreter started in a SUBPROCESS does not load this file either, so
writes it makes to the production DBs are not blocked here — they are only
caught after the fact by ``scripts/subagent_guard.py protected``.
"""

from __future__ import annotations

import os
import sys
import tempfile
import urllib.parse
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROD_DB = (PROJECT_ROOT / "tradingagents.db").resolve()
PROD_TF_DB = (PROJECT_ROOT / "tradeflow.db").resolve()

_PROD_DB_GUARD_PREFIX = "TA_PYTEST_PROD_DB_GUARD"
_PROD_DB_PATHS = frozenset({PROD_DB, PROD_TF_DB})


def _is_prod_sqlite_url(url: str | None) -> bool:
    if not url or not url.startswith("sqlite"):
        return False
    raw_path = url.replace("sqlite:///", "").replace("sqlite://", "")
    if raw_path in (":memory:", ""):
        return False
    return Path(raw_path).resolve() == PROD_DB


def _path_resolves_to(raw: str, target: Path) -> bool:
    # Relative env values resolve against the current directory, so a plain
    # ``TRADEFLOW_DB_PATH=tradeflow.db`` launched from the repo root is caught.
    try:
        return Path(raw).resolve() == target
    except OSError:
        return False


def _sqlite_target_is_prod(database: object) -> bool:
    """True when a ``sqlite3.connect`` target resolves to a production DB."""
    if isinstance(database, bytes):
        try:
            database = os.fsdecode(database)
        except UnicodeDecodeError:
            return False
    if not isinstance(database, (str, os.PathLike)):
        return False
    raw = os.fspath(database)
    if raw in ("", ":memory:"):
        return False
    if raw.startswith("file:"):
        # URI form: keep the path before query (?mode=ro) / fragment, then
        # URL-decode (paths may come percent-encoded via pathname2url).
        path_part = raw[len("file:"):].split("?", 1)[0].split("#", 1)[0]
        path_part = urllib.parse.unquote(path_part)
        if path_part in ("", ":memory:"):
            return False
        candidate = Path(path_part)
    else:
        candidate = Path(raw)
    try:
        resolved = candidate.resolve()
    except OSError:
        return False
    return resolved in _PROD_DB_PATHS


def _prod_db_audit_hook(event: str, args: tuple) -> None:
    if event == "sqlite3.connect" and args and _sqlite_target_is_prod(args[0]):
        raise RuntimeError(
            f"{_PROD_DB_GUARD_PREFIX}: refusing sqlite3.connect to a "
            f"production database file ({args[0]!r}); tests must use the "
            "isolated fixture DB (scripts/isolated_pytest.sh)."
        )


def _install_prod_db_guard() -> None:
    # Audit hooks cannot be removed and no flag disables this one on purpose:
    # a guard with an off switch is not a guard.
    sys.addaudithook(_prod_db_audit_hook)


def _install_isolated_databases() -> None:
    temp_dir: Path | None = None

    def _temp() -> Path:
        nonlocal temp_dir
        if temp_dir is None:
            temp_dir = Path(tempfile.mkdtemp(prefix="tradingagents-pytest-"))
        return temp_dir

    current = os.environ.get("DATABASE_URL")
    if not current or _is_prod_sqlite_url(current):
        os.environ["DATABASE_URL"] = f"sqlite:///{_temp() / 'tradingagents-test.db'}"

    current_tf = os.environ.get("TRADEFLOW_DB_PATH")
    if not current_tf or _path_resolves_to(current_tf, PROD_TF_DB):
        os.environ["TRADEFLOW_DB_PATH"] = str(_temp() / "tradeflow-test.db")


_install_isolated_databases()
_install_prod_db_guard()


@pytest.fixture(autouse=True)
def _isolated_delta_log(tmp_path, monkeypatch):
    """[UPSTREAM-1215-006] short_filter_test_isolation: keep the C-005 delta log out of the package tree.

    ``delta_check.DELTA_LOG_DIR`` is resolved from the package directory, so without this every
    test that runs the risk manager node writes its conclusion next to the real ones — the files
    the live service reads to detect a flipped conclusion — and the next test reads that back.
    That is why ``TestRiskManagerStreamNoLeak`` only failed when it ran after another
    risk-manager test: the C-005 flip warning it then carried mentions a buy. Each test gets an
    empty log of its own.
    """
    monkeypatch.setattr(
        "tradingagents.agents.utils.delta_check.DELTA_LOG_DIR", str(tmp_path / "delta_log")
    )


@pytest.fixture(autouse=True)
def _em_throttle_does_not_wait(monkeypatch):
    """[UPSTREAM-1208-005] em_throttle_test_isolation: Eastmoney pacing must not wait on the
    real clock in tests.

    ``cn_astock_provider._em_get`` lets Eastmoney requests through 1.1–1.5 s apart on a
    clock and a sleep the module looks up by name. The provider tests replace
    ``requests.get`` with a double, so a real wait there protects nothing and only slows
    the run down (``test_data015_zt_pool.py`` alone would take over a minute longer); a
    sleep that did nothing would be worse still, since the pacing loop reads the clock
    again after every sleep: on the real clock it would spin for the whole interval, and
    on a clock that never moved it would give up with an error after a thousand rounds. The
    sleep here keeps count of waits of no length in a row and gives up itself after as
    many, so that guard broken is a red test and not a hang.
    Every test therefore gets a clock that moves only when the module sleeps; the pacing
    tests put their own clock on top.
    """
    from tradingagents.dataflows.providers import cn_astock_provider

    now, idle = [0.0], [0]

    def sleep(seconds: float) -> None:
        if seconds > 0:
            idle[0] = 0
            now[0] += seconds
            return
        # A wait of exactly nothing, slept on: the clock would never move. The pacing loop
        # has its own guard for that; were that guard broken too, the test is to fail here.
        idle[0] += 1
        if idle[0] > cn_astock_provider._EM_MAX_STALLED_SLEEPS + 5:
            raise AssertionError(f"{idle[0]} sleeps of no length in a row: the clock would never move")

    monkeypatch.setattr(cn_astock_provider, "_em_next_at", 0.0)
    monkeypatch.setattr(cn_astock_provider, "_em_clock", lambda: now[0])
    monkeypatch.setattr(cn_astock_provider, "_em_sleep", sleep)
