# [TF-OPS cleanup-test-signals]
"""Tests for scripts/cleanup_tradeflow_test_signals.py.

Every test builds its own throwaway sqlite DB inside ``tmp_path`` and
points the script at it via ``--db``; the production ``tradeflow.db`` /
``tradingagents.db`` in the repo root are never opened. CLI behaviour
(exit codes, byte-for-byte no-op dry runs, backup/deletion) is exercised
through a subprocess running ``sys.executable`` on the script, matching
the style of ``tests/test_isolated_pytest_script.py``; the selection
rules are additionally exercised by importing the script module and
calling ``build_plan`` directly.
"""

from __future__ import annotations

import contextlib
import importlib.util
import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "cleanup_tradeflow_test_signals.py"

TARGET_SYMBOLS = ["601689.SH", "000938.SZ", "600522.SH", "601869.SH"]
TONIGHT_SECONDS = ("2026-12-07T22:33:35", "2026-12-07T22:34:12")
HISTORICAL_DATES = (
    "2026-07-07",
    "2026-07-09",
    "2026-07-10",
    "2026-07-14",
    "2026-07-16",
    "2026-07-29",
    "2026-09-16",
)
TARGET_SECONDS = TONIGHT_SECONDS + tuple(f"{date}T09:31:00" for date in HISTORICAL_DATES)
EXPECTED_ROWS = len(TARGET_SECONDS) * 4

JUNE_SYMBOLS = [
    "600000.SH",
    "000001.SZ",
    "600036.SH",
    "000333.SZ",
    "601318.SH",
    "600519.SH",
    "000858.SZ",
    "601899.SH",
]

CREATE_SIGNALS_TABLE = """
CREATE TABLE IF NOT EXISTS tradeflow_signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    signal_time TEXT NOT NULL,
    symbol TEXT NOT NULL,
    signal_type TEXT NOT NULL,
    signal_level TEXT DEFAULT 'info',
    source TEXT DEFAULT 'tradeflow',
    evidence_json TEXT DEFAULT '{}',
    action_hint TEXT DEFAULT 'OBSERVE',
    status TEXT DEFAULT 'new',
    created_at TEXT
);
"""

CREATE_CANDIDATES_TABLE = """
CREATE TABLE IF NOT EXISTS tradeflow_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trade_date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    created_at TEXT,
    UNIQUE(trade_date, symbol)
);
"""

INSERT_SIGNAL_SQL = """
INSERT INTO tradeflow_signals
    (signal_time, symbol, signal_type, signal_level, source, evidence_json,
     action_hint, status, created_at)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def _signal_row(
    symbol: str,
    created_at: str,
    *,
    signal_time: str = "2026-06-02T10:30:00",
    signal_type: str = "observe_triggered",
    source: str = "observe_runner",
    status: str = "new",
) -> tuple:
    return (
        signal_time,
        symbol,
        signal_type,
        "info",
        source,
        "{}",
        "OBSERVE",
        status,
        created_at,
    )


def _batch_rows(
    second: str,
    *,
    symbols: list[str] | None = None,
    status: str = "new",
    signal_type: str = "observe_triggered",
    source: str = "observe_runner",
) -> list[tuple]:
    chosen = list(symbols) if symbols is not None else TARGET_SYMBOLS
    return [
        _signal_row(
            symbol,
            f"{second}.{100000 + index:06d}",
            status=status,
            signal_type=signal_type,
            source=source,
        )
        for index, symbol in enumerate(chosen)
    ]


def _all_target_rows() -> list[tuple]:
    rows: list[tuple] = []
    for second in TARGET_SECONDS:
        rows.extend(_batch_rows(second))
    return rows


def _june_multibatch_rows() -> list[tuple]:
    """Out-of-scope rows from 2026-06-26: a multi-batch day (4+8+4 rows)."""
    rows: list[tuple] = []
    for second, count in (
        ("2026-06-26T10:14:51", 4),
        ("2026-06-26T10:14:52", 8),
        ("2026-06-26T10:15:30", 4),
    ):
        rows.extend(
            _signal_row(
                JUNE_SYMBOLS[i % len(JUNE_SYMBOLS)],
                f"{second}.{200000 + i:06d}",
            )
            for i in range(count)
        )
    return rows


def _other_source_noise_rows() -> list[tuple]:
    """Rows that share a target second but must fail rule (a)."""
    return [
        # right second, wrong source
        _signal_row(
            JUNE_SYMBOLS[0],
            "2026-12-07T22:33:35.900000",
            source="tradeflow",
        ),
        # right source at a historical second, wrong status
        _signal_row(
            JUNE_SYMBOLS[1],
            "2026-07-07T09:31:00.900000",
            status="done",
        ),
        # right source/status at a tonight second, wrong signal_type
        _signal_row(
            JUNE_SYMBOLS[2],
            "2026-12-07T22:34:12.900000",
            signal_type="manual_entry",
        ),
    ]


def _build_db(tmp_path: Path, rows: list[tuple], *, with_candidates: bool = False) -> Path:
    db = tmp_path / "tradeflow.db"
    conn = sqlite3.connect(str(db))
    try:
        conn.execute(CREATE_SIGNALS_TABLE)
        if with_candidates:
            conn.execute(CREATE_CANDIDATES_TABLE)
            conn.executemany(
                "INSERT INTO tradeflow_candidates (trade_date, symbol) VALUES (?, ?)",
                [("2026-06-02", "601689.SH"), ("2026-06-02", "000938.SZ")],
            )
        conn.executemany(INSERT_SIGNAL_SQL, rows)
        conn.commit()
    finally:
        conn.close()
    return db


def _run_script(db: Path, *extra_args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--db", str(db), *extra_args],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
        timeout=120,
        check=False,
    )


def _selected_ids_by_oracle(db: Path, seconds: set[str]) -> list[int]:
    """Test oracle: re-derive which rows rule (a)+(b) should select."""
    conn = sqlite3.connect(str(db))
    try:
        rows = conn.execute(
            "SELECT id, created_at, source, signal_type, status FROM tradeflow_signals"
        ).fetchall()
    finally:
        conn.close()
    ids = []
    for row_id, created_at, source, signal_type, status in rows:
        prefix = (created_at or "")[:19]
        if (
            prefix in seconds
            and source == "observe_runner"
            and signal_type in ("observe_triggered", "observe_invalidated")
            and status == "new"
        ):
            ids.append(int(row_id))
    return sorted(ids)


def _listed_ids(stdout: str) -> list[int]:
    return sorted(int(match) for match in re.findall(r"^\s+id=(\d+) ", stdout, re.M))


def _load_script_module():
    spec = importlib.util.spec_from_file_location(
        "cleanup_tradeflow_test_signals_under_test", str(SCRIPT)
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolves string annotations via sys.modules
    spec.loader.exec_module(module)
    return module


def _abandoned_scopes(stdout: str) -> set[str]:
    return set(re.findall(r"^  scope=(\S+) reason=", stdout, re.M))


def _split_report_and_error(stdout: str) -> tuple[dict, str]:
    """Split mixed stdout into (JSON report, trailing ERROR line).

    Failure reports printed after the backup has landed are a JSON
    document followed by exactly one ``ERROR: ...`` line.
    """
    lines = stdout.rstrip("\n").split("\n")
    assert lines and lines[-1].startswith("ERROR:"), stdout
    return json.loads("\n".join(lines[:-1])), lines[-1]


def _signal_row_count(db: Path) -> int:
    with contextlib.closing(sqlite3.connect(str(db))) as conn:
        return int(conn.execute("SELECT COUNT(*) FROM tradeflow_signals").fetchone()[0])


# ---------------------------------------------------------------------------
# dry run: exact selection + byte-for-byte no-op
# ---------------------------------------------------------------------------


def test_dry_run_selects_exactly_nine_batches_and_leaves_db_bytes_untouched(
    tmp_path: Path,
) -> None:
    rows = _all_target_rows() + _june_multibatch_rows() + _other_source_noise_rows()
    db = _build_db(tmp_path, rows)

    expected_ids = _selected_ids_by_oracle(db, set(TARGET_SECONDS))
    assert len(expected_ids) == EXPECTED_ROWS == 36

    bytes_before = db.read_bytes()
    proc = _run_script(db)
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    assert "MATCH" in proc.stdout, combined
    assert f"would delete {EXPECTED_ROWS} row(s)" in proc.stdout, combined

    listed = _listed_ids(proc.stdout)
    assert listed == expected_ids

    # June multi-batch rows and other-source rows are never listed.
    june_ids = _selected_ids_by_oracle(db, {"2026-06-26T10:14:51", "2026-06-26T10:14:52", "2026-06-26T10:15:30"})
    assert june_ids
    assert not set(june_ids) & set(listed)
    assert "abandoned (not deleted):" in proc.stdout
    assert _abandoned_scopes(proc.stdout) == set()

    # Dry run must not modify the DB file nor leave side files behind.
    assert db.read_bytes() == bytes_before
    leftovers = [
        name
        for name in tmp_path.iterdir()
        if name.name.startswith("tradeflow.db-")
    ]
    assert leftovers == []


def test_build_plan_import_matches_expected_selection(tmp_path: Path) -> None:
    module = _load_script_module()
    rows = _all_target_rows() + _june_multibatch_rows() + _other_source_noise_rows()
    db = _build_db(tmp_path, rows)

    with contextlib.closing(sqlite3.connect(str(db))) as conn:
        plan = module.build_plan(conn)

    assert len(plan.rows) == 36
    assert [row.id for row in plan.rows] == _selected_ids_by_oracle(db, set(TARGET_SECONDS))
    assert plan.abandoned == []
    assert len(plan.target_seconds) == 9


def test_june_multibatch_days_and_other_sources_are_never_selected(tmp_path: Path) -> None:
    rows = _june_multibatch_rows() + _other_source_noise_rows()
    db = _build_db(tmp_path, rows)

    proc = _run_script(db)
    combined = proc.stdout + proc.stderr
    # 0 selected != expected 36 -> exit 2.
    assert proc.returncode == 2, combined
    assert "would delete 0 row(s)" in proc.stdout, combined
    assert _listed_ids(proc.stdout) == []
    # Fail-closed visibility: every candidate second (tonight) and candidate
    # date (historical) reports zero rows, while the out-of-scope June date
    # is never mentioned at all.
    assert _abandoned_scopes(proc.stdout) == set(TONIGHT_SECONDS) | set(HISTORICAL_DATES)
    assert "2026-06-26" not in proc.stdout
    assert "reason=no_matching_rows" in proc.stdout


# ---------------------------------------------------------------------------
# shape mismatches: abandon + refuse apply
# ---------------------------------------------------------------------------


def test_extra_fifth_row_abandons_batch_and_apply_refuses(tmp_path: Path) -> None:
    rows = _all_target_rows() + _june_multibatch_rows()
    rows.append(
        _signal_row("601689.SH", "2026-12-07T22:33:35.999999")
    )  # 5th row, duplicate symbol
    db = _build_db(tmp_path, rows)
    bad_second = "2026-12-07T22:33:35"

    bytes_before = db.read_bytes()

    proc = _run_script(db)
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 2, combined
    expected_ids = _selected_ids_by_oracle(db, set(TARGET_SECONDS) - {bad_second})
    assert len(expected_ids) == 32
    assert _listed_ids(proc.stdout) == expected_ids
    assert "batch_row_count_mismatch" in proc.stdout, combined
    assert f"scope={bad_second} reason=batch_row_count_mismatch" in proc.stdout, combined

    backup_dir = tmp_path / "backups"
    proc_apply = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    combined_apply = proc_apply.stdout + proc_apply.stderr
    assert proc_apply.returncode == 2, combined_apply
    assert '"executed": false' in proc_apply.stdout, combined_apply
    # Refused before any side effect: DB untouched, no backup created.
    assert db.read_bytes() == bytes_before
    assert not backup_dir.exists()


def test_wrong_symbol_set_abandons_batch_and_apply_refuses(tmp_path: Path) -> None:
    rows = _all_target_rows() + _june_multibatch_rows()
    # Replace the whole 2026-07-14 batch: still 4 rows, but 600522.SH
    # swapped for 300750.SZ so only the symbol-set rule fails.
    bad_second = "2026-07-14T09:31:00"
    rows = [row for row in rows if not row[8].startswith(bad_second)]
    rows.extend(_batch_rows(bad_second, symbols=["601689.SH", "000938.SZ", "300750.SZ", "601869.SH"]))
    db = _build_db(tmp_path, rows)

    bytes_before = db.read_bytes()

    proc = _run_script(db)
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 2, combined
    expected_ids = _selected_ids_by_oracle(db, set(TARGET_SECONDS) - {bad_second})
    assert len(expected_ids) == 32
    assert _listed_ids(proc.stdout) == expected_ids
    assert "batch_symbol_set_mismatch" in proc.stdout, combined
    assert f"scope={bad_second} reason=batch_symbol_set_mismatch" in proc.stdout, combined

    backup_dir = tmp_path / "backups"
    proc_apply = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    combined_apply = proc_apply.stdout + proc_apply.stderr
    assert proc_apply.returncode == 2, combined_apply
    assert '"executed": false' in proc_apply.stdout, combined_apply
    assert db.read_bytes() == bytes_before
    assert not backup_dir.exists()


def test_two_batches_on_historical_date_abandons_whole_day_and_apply_refuses(
    tmp_path: Path,
) -> None:
    rows = _all_target_rows() + _june_multibatch_rows()
    rows.extend(_batch_rows("2026-07-09T11:45:00"))  # 2nd batch that day
    db = _build_db(tmp_path, rows)
    bad_date = "2026-07-09"
    bad_seconds = {"2026-07-09T09:31:00", "2026-07-09T11:45:00"}

    bytes_before = db.read_bytes()

    proc = _run_script(db)
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 2, combined
    expected_ids = _selected_ids_by_oracle(db, set(TARGET_SECONDS) - bad_seconds)
    assert len(expected_ids) == 32
    assert _listed_ids(proc.stdout) == expected_ids
    # The whole DAY is abandoned (both its batches), not just one second.
    assert f"scope={bad_date} reason=multiple_batches_on_date" in proc.stdout, combined
    assert f"scope=2026-07-09T09:31:00 reason=" not in proc.stdout, combined
    assert f"scope=2026-07-09T11:45:00 reason=" not in proc.stdout, combined

    backup_dir = tmp_path / "backups"
    proc_apply = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    combined_apply = proc_apply.stdout + proc_apply.stderr
    assert proc_apply.returncode == 2, combined_apply
    assert '"executed": false' in proc_apply.stdout, combined_apply
    assert db.read_bytes() == bytes_before
    assert not backup_dir.exists()


# ---------------------------------------------------------------------------
# --expect-rows contract
# ---------------------------------------------------------------------------


def test_expect_rows_override_and_mismatch_exit_codes(tmp_path: Path) -> None:
    rows = _all_target_rows()
    db_full = _build_db(tmp_path, rows)

    assert _run_script(db_full, "--expect-rows", "36").returncode == 0
    assert _run_script(db_full, "--expect-rows", "35").returncode == 2

    bytes_before = db_full.read_bytes()
    backup_dir = tmp_path / "backups"
    proc_apply = _run_script(db_full, "--apply", "--expect-rows", "35", "--backup-dir", str(backup_dir))
    combined = proc_apply.stdout + proc_apply.stderr
    assert proc_apply.returncode == 2, combined
    assert '"executed": false' in proc_apply.stdout, combined
    assert db_full.read_bytes() == bytes_before
    assert not backup_dir.exists()

    # A DB holding only 2 batches (8 rows) passes with the matching override.
    small_dir = tmp_path / "small"
    small_dir.mkdir()
    db_small = _build_db(small_dir, _all_target_rows()[:8])
    assert _run_script(db_small).returncode == 2
    assert _run_script(db_small, "--expect-rows", "8").returncode == 0


# ---------------------------------------------------------------------------
# --apply: backup, delete, preserve everything else
# ---------------------------------------------------------------------------


def test_apply_backs_up_deletes_selected_rows_and_preserves_other_rows(
    tmp_path: Path,
) -> None:
    rows = _all_target_rows() + _june_multibatch_rows() + _other_source_noise_rows()
    db = _build_db(tmp_path, rows, with_candidates=True)

    all_ids_before = set()
    with contextlib.closing(sqlite3.connect(str(db))) as conn:
        all_ids_before = {
            int(row[0]) for row in conn.execute("SELECT id FROM tradeflow_signals")
        }
    target_ids = set(_selected_ids_by_oracle(db, set(TARGET_SECONDS)))
    other_ids = all_ids_before - target_ids
    assert len(target_ids) == 36 and other_ids

    backup_dir = tmp_path / "backups"
    proc = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined

    report = json.loads(proc.stdout)
    assert report["executed"] is True
    assert report["committed"] is True
    assert report["deleted_rows"] == 36
    assert set(report["deleted_ids"]) == target_ids
    assert report["backup_quick_check"] == "ok"
    assert report["abandoned"] == []
    assert report["verified"] is True

    backup_path = Path(report["backup_path"])
    assert backup_path.exists()
    assert backup_path.parent == backup_dir
    assert re.fullmatch(
        r"tradeflow\.pre-test-signal-cleanup-\d{8}-\d{6}-\d{6}\.db", backup_path.name
    )

    # Backup still holds the deleted rows (and everything else).
    with contextlib.closing(sqlite3.connect(str(backup_path))) as conn:
        backup_ids = {
            int(row[0]) for row in conn.execute("SELECT id FROM tradeflow_signals")
        }
    assert target_ids <= backup_ids
    assert backup_ids == all_ids_before

    # Main DB: selected rows gone, every other row and table untouched.
    with contextlib.closing(sqlite3.connect(str(db))) as conn:
        ids_after = {
            int(row[0]) for row in conn.execute("SELECT id FROM tradeflow_signals")
        }
        candidates = conn.execute(
            "SELECT trade_date, symbol FROM tradeflow_candidates"
        ).fetchall()
    assert ids_after == other_ids
    assert not target_ids & ids_after
    assert sorted(candidates) == [("2026-06-02", "000938.SZ"), ("2026-06-02", "601689.SH")]

    # One-shot semantics: a rerun finds nothing and exits 2 (0 != 36).
    proc_rerun = _run_script(db)
    assert proc_rerun.returncode == 2
    assert "would delete 0 row(s)" in proc_rerun.stdout


# ---------------------------------------------------------------------------
# failure paths after a successful --apply: refuse reruns, no-op empty run
# ---------------------------------------------------------------------------


def test_second_apply_after_success_is_refused_and_keeps_single_backup(
    tmp_path: Path,
) -> None:
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"
    proc = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    assert len(list(backup_dir.iterdir())) == 1
    bytes_after_success = db.read_bytes()

    proc2 = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    combined2 = proc2.stdout + proc2.stderr
    assert proc2.returncode == 2, combined2
    assert '"executed": false' in proc2.stdout, combined2
    # No second backup appeared and the DB was not touched by the refused run.
    assert len(list(backup_dir.iterdir())) == 1
    assert db.read_bytes() == bytes_after_success


def test_apply_expect_rows_zero_after_success_is_noop_and_plain_rerun_refused(
    tmp_path: Path,
) -> None:
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"
    proc = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 0, combined
    bytes_after_success = db.read_bytes()

    # Plain rerun (0 selected vs expected 36) is still refused with exit 2.
    proc_plain = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    assert proc_plain.returncode == 2, proc_plain.stdout + proc_plain.stderr
    assert db.read_bytes() == bytes_after_success

    # Explicit --expect-rows 0: empty selection is a no-op (exit 0), with no
    # backup, no transaction and no byte change.
    proc_zero = _run_script(
        db, "--apply", "--expect-rows", "0", "--backup-dir", str(backup_dir)
    )
    combined_zero = proc_zero.stdout + proc_zero.stderr
    assert proc_zero.returncode == 0, combined_zero
    report = json.loads(proc_zero.stdout)
    assert report["executed"] is False
    assert report["nothing_selected"] is True
    assert report["selected_rows"] == 0
    assert report["backup_path"] is None
    assert report["backup_quick_check"] is None
    assert report["deleted_rows"] == 0
    assert report["deleted_ids"] == []
    assert report["verified"] is False
    assert len(list(backup_dir.iterdir())) == 1
    assert db.read_bytes() == bytes_after_success


def test_backup_target_is_never_overwritten(tmp_path: Path, monkeypatch) -> None:
    """A second backup attempt at the SAME microsecond must fail, not overwrite."""
    module = _load_script_module()
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[override]
            return cls(2026, 12, 8, 12, 0, 0, 123456)

    monkeypatch.setattr(module, "datetime", FrozenDatetime)
    first_path, first_check = module._backup_database(db, backup_dir)
    assert first_check == "ok"
    assert list(backup_dir.iterdir()) == [first_path]

    with pytest.raises(module.CleanupError, match="refusing to overwrite"):
        module._backup_database(db, backup_dir)
    # The existing backup still holds all 36 rows: untouched by the second call.
    assert _signal_row_count(first_path) == 36
    assert list(backup_dir.iterdir()) == [first_path]


# ---------------------------------------------------------------------------
# unusable DB targets: one-line ERROR, no traceback, no backup dir
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["missing", "empty_file", "text_file", "directory"])
def test_unusable_db_targets_fail_cleanly_without_traceback(tmp_path: Path, kind: str) -> None:
    db = tmp_path / "target.db"
    if kind == "empty_file":
        db.touch()
    elif kind == "text_file":
        db.write_text("definitely not a sqlite database\n")
    elif kind == "directory":
        db.mkdir()
    # "missing": leave the path absent.
    backup_dir = tmp_path / "backups"

    proc_dry = _run_script(db)
    proc_apply = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    for proc in (proc_dry, proc_apply):
        combined = proc.stdout + proc.stderr
        assert proc.returncode == 1, combined
        assert "ERROR:" in proc.stdout, combined
        assert "Traceback" not in proc.stderr, combined
    assert not backup_dir.exists()


def test_backup_dir_being_a_regular_file_fails_without_deleting(tmp_path: Path) -> None:
    db = _build_db(tmp_path, _all_target_rows())
    occupied = tmp_path / "not-a-dir"
    occupied.write_text("occupied path\n")
    bytes_before = db.read_bytes()

    proc = _run_script(db, "--apply", "--backup-dir", str(occupied))
    combined = proc.stdout + proc.stderr
    assert proc.returncode == 1, combined
    assert "nothing deleted" in proc.stdout, combined
    assert "Traceback" not in proc.stderr, combined
    assert _signal_row_count(db) == 36
    assert db.read_bytes() == bytes_before


def test_apply_with_held_write_lock_reports_json_and_keeps_pre_delete_backup(
    tmp_path: Path,
) -> None:
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"

    holder = sqlite3.connect(str(db), check_same_thread=False)
    try:
        holder.execute("BEGIN IMMEDIATE")
        proc = _run_script(db, "--apply", "--backup-dir", str(backup_dir))
    finally:
        holder.rollback()
        holder.close()

    combined = proc.stdout + proc.stderr
    assert proc.returncode == 1, combined
    assert "Traceback" not in proc.stderr, combined
    report, error_line = _split_report_and_error(proc.stdout)
    assert report["executed"] is False
    assert report["committed"] is False
    assert report["error_phase"] == "delete_transaction"
    assert "locked" in report["error"]
    assert report["deleted_rows"] == 0
    assert "nothing committed" in error_line

    # The backup landed before the lock was hit and is a pre-deletion copy.
    backup_path = Path(report["backup_path"])
    assert backup_path.exists() and backup_path.parent == backup_dir
    assert _signal_row_count(backup_path) == 36
    # Nothing was deleted from the original DB.
    assert _signal_row_count(db) == 36


# ---------------------------------------------------------------------------
# in-process failure paths (run_apply called directly, monkeypatched)
# ---------------------------------------------------------------------------


def test_selection_change_inside_transaction_rolls_back(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    module = _load_script_module()
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"

    real_build_plan = module.build_plan
    calls = {"count": 0}

    def shrink_after_first_call(conn):
        calls["count"] += 1
        plan = real_build_plan(conn)
        if calls["count"] > 1:
            plan.rows = plan.rows[:-1]  # in-transaction re-plan sees one row less
        return plan

    monkeypatch.setattr(module, "build_plan", shrink_after_first_call)
    returncode = module.run_apply(db, EXPECTED_ROWS, backup_dir)

    assert returncode == 2
    assert calls["count"] == 2

    # Post-backup failure contract: JSON report + exactly one ERROR line.
    captured = capsys.readouterr()
    report, error_line = _split_report_and_error(captured.out)
    assert report["executed"] is False
    assert report["committed"] is False
    assert report["error_phase"] == "delete_transaction"
    assert report["deleted_rows"] == 0
    assert report["deleted_ids"] == []
    assert "selection changed between plan and transaction" in report["error"]
    backup_path = Path(report["backup_path"])
    assert backup_path.exists() and backup_path.parent == backup_dir
    assert str(backup_path) in error_line
    assert "nothing committed" in error_line

    # Rollback: all 36 rows are still in the original DB.
    assert _signal_row_count(db) == 36


def test_deleted_count_mismatch_rolls_back(tmp_path: Path, monkeypatch, capsys) -> None:
    module = _load_script_module()
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"

    real_chunks = module._chunks

    def chunks_minus_last(ids, size):
        return list(real_chunks(ids, size))[:-1]

    monkeypatch.setattr(module, "_chunks", chunks_minus_last)
    returncode = module.run_apply(db, EXPECTED_ROWS, backup_dir)

    assert returncode == 1

    # Post-backup failure contract: JSON report + exactly one ERROR line.
    captured = capsys.readouterr()
    report, error_line = _split_report_and_error(captured.out)
    assert report["executed"] is False
    assert report["committed"] is False
    assert report["error_phase"] == "delete_transaction"
    assert report["deleted_rows"] == 0
    assert report["deleted_ids"] == []
    assert f"deleted 0 row(s), expected {EXPECTED_ROWS}" in report["error"]
    backup_path = Path(report["backup_path"])
    assert backup_path.exists() and backup_path.parent == backup_dir
    assert str(backup_path) in error_line
    assert "nothing committed" in error_line

    # Rollback: all 36 rows are still in the original DB.
    assert _signal_row_count(db) == 36


def test_post_commit_verification_failure_points_at_backup(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    module = _load_script_module()
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"

    real_connect_ro = module.connect_ro
    # run_apply opens read-only connections at four sites: (1) Phase-1
    # planning, (2) the Phase-2 backup SOURCE, (3) the Phase-2 quick_check
    # on the backup copy (called with the backup path), (4) the Phase-4
    # post-commit verification. Sites 1-2 must see the real DB (planning
    # selects 36 rows, the backup must be a copy of it); site 3 sees the
    # copy as-is; only site 4 is redirected to the backup to simulate a
    # verification that cannot observe the committed deletions.
    db_reads = {"count": 0}

    def verify_against_backup(path):
        if path.resolve() != db.resolve():
            # Phase-2 quick_check on the freshly created backup copy.
            return real_connect_ro(path)
        db_reads["count"] += 1
        if db_reads["count"] <= 2:
            return real_connect_ro(path)  # planning + backup source: real DB
        backups = sorted(backup_dir.glob("*.pre-test-signal-cleanup-*.db"))
        assert len(backups) == 1
        return real_connect_ro(backups[0])  # post-commit check sees the backup

    monkeypatch.setattr(module, "connect_ro", verify_against_backup)
    returncode = module.run_apply(db, EXPECTED_ROWS, backup_dir)
    assert returncode == 1

    captured = capsys.readouterr()
    report, error_line = _split_report_and_error(captured.out)
    assert report["executed"] is True
    assert report["committed"] is True
    assert report["verified"] is False
    assert report["deleted_rows"] == EXPECTED_ROWS == 36
    assert len(report["deleted_ids"]) == 36
    assert report["backup_path"] in error_line
    assert "ERROR: post-commit verification failed" in error_line

    # The deletion really was committed: none of the deleted ids survive.
    deleted_ids = set(report["deleted_ids"])
    assert len(deleted_ids) == 36
    with contextlib.closing(sqlite3.connect(str(db))) as conn:
        ids_after = {
            int(row[0]) for row in conn.execute("SELECT id FROM tradeflow_signals")
        }
    assert not deleted_ids & ids_after
    assert _signal_row_count(db) == 0
    # The backup still holds every row for recovery.
    assert _signal_row_count(Path(report["backup_path"])) == 36


def test_unopenable_write_connection_reports_json_and_keeps_rows(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    """A failed write connect after the backup must follow the JSON contract.

    Only the delete-transaction write connection is refused: it is the one
    ``sqlite3.connect`` call that opens a plain path (no ``uri=True``) with
    ``isolation_level=None``. Every other call in the script (read-only
    planning/backup/verification via ``connect_ro`` with ``uri=True``) and
    in the test helpers goes through to the real connect untouched, so the
    backup phase still runs and the report can point at the backup.
    """
    module = _load_script_module()
    db = _build_db(tmp_path, _all_target_rows())
    backup_dir = tmp_path / "backups"

    real_connect = module.sqlite3.connect

    def refuse_write_connect(database, *args, **kwargs):
        if (
            database == str(db)
            and not kwargs.get("uri")
            and "isolation_level" in kwargs
            and kwargs["isolation_level"] is None
        ):
            raise sqlite3.OperationalError(
                "unable to open database file (simulated by test)"
            )
        return real_connect(database, *args, **kwargs)

    monkeypatch.setattr(module.sqlite3, "connect", refuse_write_connect)
    returncode = module.run_apply(db, EXPECTED_ROWS, backup_dir)

    assert returncode == 1

    captured = capsys.readouterr()
    report, error_line = _split_report_and_error(captured.out)
    assert report["executed"] is False
    assert report["committed"] is False
    assert report["error_phase"] == "delete_transaction"
    assert report["deleted_rows"] == 0
    assert report["deleted_ids"] == []
    assert "nothing committed" in error_line

    # The backup landed before the refused connect and is a pre-deletion copy.
    backup_path = Path(report["backup_path"])
    assert backup_path.exists() and backup_path.parent == backup_dir
    assert _signal_row_count(backup_path) == 36
    # The original DB is intact: nothing was deleted.
    assert _signal_row_count(db) == 36
