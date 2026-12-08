#!/usr/bin/env python3
"""One-shot cleanup of test-written signals in the production tradeflow.db.

背景
----
2026-12-07 的测试事故把测试信号写进了生产 ``tradeflow.db`` 的
``tradeflow_signals`` 表：``tests/test_tf_p0_001_runtime_fix.py`` 里的
``test_observe_run_returns_json_not_405`` 每次运行都会对真实库执行一次
2026-06-02 的盘中观察，每次写入 4 行（601689.SH / 000938.SZ /
600522.SH / 601869.SH 各 1 行，source=observe_runner）。用户已决定删除
这批测试信号；候选行（``tradeflow_candidates``）保持不动。

选择范围（a–d 必须同时满足，任何一项对不上即视为「形态不符」并放弃）
----------------------------------------------------------------------
a. source='observe_runner' 且 signal_type ∈ {observe_triggered,
   observe_invalidated} 且 status='new'；
b. created_at 落在 9 个目标秒之一：2026-12-07T22:33:35 /
   2026-12-07T22:34:12 两个精确到秒的前缀，加上 7 个历史日期
   （2026-07-07、2026-07-09、2026-07-10、2026-07-14、2026-07-16、
   2026-07-29、2026-09-16）中满足 c/d 的那一批；
c. 该秒内满足 a 的行恰好 4 行，且股票集合恰好是上述 4 只；
d. 历史日期上，当天满足 a 的批次必须恰好 1 批；多于 1 批则整天放弃
   并报告（fail closed，不删除）。

明确不在范围
------------
- 证据交易日同为 2026-06-02、这 4 只标的、但不在上述 9 个目标秒内的
  同类测试写入（2026-12-08 只读核对：共 472 行，其中 412 行写于
  2026-06-04 至 2026-07-15，含 2026-07-15 一批 4 行；另 60 行写于
  2026-06-02 当天，按日期无法区分是真实运行还是同日开发运行）：不在
  用户已授权的清理范围内，本脚本不选中、不删除、也不在输出中报告；
  是否清理由用户另行决定；
- ``tradeflow_candidates`` 及其他任何表（本脚本只删
  ``tradeflow_signals`` 的行）；
- 不落在上述 9 个目标秒内的任何行。

行为
----
- 默认只预演：以只读方式（``file:...?mode=ro``）打开库，逐行列出将
  被删除的 id/symbol/signal_time/signal_type 与被放弃的日期及原因，
  不输出 evidence_json 等业务内容；库文件字节不变。
- 预期合计 36 行（9 批 x 4 行）；实际不等于预期时退出码 2，且
  ``--apply`` 拒绝执行（确有依据时可用 ``--expect-rows N`` 改写预期）。
- 空选择是空操作：选中 0 行且 ``--expect-rows 0`` 时，``--apply`` 不建
  备份、不开事务，直接打印 ``nothing_selected`` 的 JSON 报告并以退出
  码 0 结束。
- ``--apply``：先用 SQLite 在线备份 API 备份到
  ``var/db_backups/tradeflow.pre-test-signal-cleanup-<YYYYMMDD-HHMMSS-
  ffffff>.db``（文件名精确到微秒，且绝不覆盖已存在的备份文件：目标
  先以 ``O_CREAT|O_EXCL`` 独占创建，再经 ``mode=rwc`` URI 打开）并做
  ``PRAGMA quick_check``；备份的源库与副本校验连接均以只读方式打开，
  整个脚本只在删除事务这一步以可写方式打开库。任一步失败立即停止
  （零删除，退出码 1）；然后在单个事务里按 id 执行 ``DELETE FROM
  tradeflow_signals WHERE id IN (...)``，提交后复核这些 id 已不存在、
  删除行数等于预期，最后打印含 ``committed: True`` 的 JSON 报告。
- 备份落盘之后的失败（写连接打不开、删除事务或提交后复核）不再吐
  traceback：先回滚（事务阶段；写连接尚未建立时无需回滚），打印带
  ``error_phase``、``committed``、``deleted_ids`` 与 ``backup_path`` 的
  JSON 报告和一行 ``ERROR:`` 提示，备份保留在原处供恢复；事务阶段失
  败时 ``deleted_rows``/``deleted_ids`` 恒为 0/``[]``，提交后复核失败
  时报告列出已删除的 id。退出码除「事务内重选结果与计划不一致」为
  2 外均为 1。
- 已知限制：默认预演与 ``--apply`` 备份阶段的只读连接对 WAL 模式的库
  会在库旁生成 ``-shm`` / ``-wal`` 附属文件（生产库是 rollback-journal
  模式，不受影响）。
- 本脚本不读取、不打印任何密钥。
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sqlite3
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterator, Sequence


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = PROJECT_ROOT / "tradeflow.db"
DEFAULT_BACKUP_DIR = PROJECT_ROOT / "var" / "db_backups"

TABLE = "tradeflow_signals"

# 规则 a：基础形态。
SOURCE_OBSERVE_RUNNER = "observe_runner"
OBSERVE_SIGNAL_TYPES = ("observe_triggered", "observe_invalidated")
STATUS_NEW = "new"

# 规则 b：2026-12-07 晚上两批，精确到秒的 created_at 前缀。
TONIGHT_SECONDS = (
    "2026-12-07T22:33:35",
    "2026-12-07T22:34:12",
)
# 规则 b/d：历史上单批出现的日期；每天必须恰好 1 批满足形态。
HISTORICAL_DATES = (
    "2026-07-07",
    "2026-07-09",
    "2026-07-10",
    "2026-07-14",
    "2026-07-16",
    "2026-07-29",
    "2026-09-16",
)
# 规则 c：每批恰好 4 行、股票集合固定。
EXPECTED_SYMBOLS = frozenset({"601689.SH", "000938.SZ", "600522.SH", "601869.SH"})
EXPECTED_BATCH_ROWS = 4

DEFAULT_EXPECTED_ROWS = (len(TONIGHT_SECONDS) + len(HISTORICAL_DATES)) * EXPECTED_BATCH_ROWS
assert DEFAULT_EXPECTED_ROWS == 36  # (2 今晚 + 7 历史) 批 x 4 行

# 候选日期集合（含今晚），用于把 created_at 异常的行报出来而不是悄悄忽略。
_CANDIDATE_DATE_PREFIXES = frozenset({sec[:10] for sec in TONIGHT_SECONDS} | set(HISTORICAL_DATES))

_DELETE_CHUNK = 500


class CleanupError(RuntimeError):
    """Operational error that should abort with exit code 1."""


@dataclass(frozen=True)
class CandidateRow:
    id: int
    symbol: str
    signal_time: str | None
    signal_type: str
    created_at: str | None


@dataclass
class Abandonment:
    scope: str
    reason: str
    detail: str


@dataclass
class CleanupPlan:
    rows: list[CandidateRow] = field(default_factory=list)
    abandoned: list[Abandonment] = field(default_factory=list)
    target_seconds: list[str] = field(default_factory=list)


def connect_ro(db_path: Path) -> sqlite3.Connection:
    """Open the DB strictly read-only; a dry run must never write bytes."""
    uri = db_path.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, isolation_level=None)


def _load_base_rows(conn: sqlite3.Connection) -> list[CandidateRow]:
    """Rows matching rule (a) only; evidence_json is deliberately not read."""
    sql = f"""
        SELECT id, symbol, signal_time, signal_type, created_at
        FROM {TABLE}
        WHERE source = ? AND signal_type IN (?, ?) AND status = ?
        ORDER BY id
    """
    try:
        cursor = conn.execute(sql, (SOURCE_OBSERVE_RUNNER, *OBSERVE_SIGNAL_TYPES, STATUS_NEW))
    except sqlite3.OperationalError as exc:
        raise CleanupError(f"cannot read {TABLE}: {exc}") from exc
    return [
        CandidateRow(
            id=int(row[0]),
            symbol=str(row[1]),
            signal_time=row[2],
            signal_type=str(row[3]),
            created_at=row[4],
        )
        for row in cursor.fetchall()
    ]


def _check_batch_shape(group: list[CandidateRow]) -> Abandonment | None:
    """Rule (c): exactly 4 rows with exactly the expected symbol set."""
    symbols = {row.symbol for row in group}
    if len(group) != EXPECTED_BATCH_ROWS:
        return Abandonment(
            scope="",
            reason="batch_row_count_mismatch",
            detail=(
                f"expected exactly {EXPECTED_BATCH_ROWS} rows in this second, "
                f"found {len(group)} (symbols: {sorted(symbols)})"
            ),
        )
    if symbols != set(EXPECTED_SYMBOLS):
        return Abandonment(
            scope="",
            reason="batch_symbol_set_mismatch",
            detail=(
                f"expected symbols {sorted(EXPECTED_SYMBOLS)}, "
                f"found {sorted(symbols)}"
            ),
        )
    return None


def build_plan(conn: sqlite3.Connection) -> CleanupPlan:
    """Apply rules (a)-(d) on top of an open connection (read or write tx)."""
    base_rows = _load_base_rows(conn)
    by_second: dict[str, list[CandidateRow]] = {}
    plan = CleanupPlan()

    for row in base_rows:
        created_at = row.created_at or ""
        prefix = created_at[:19]
        if len(created_at) < 19:
            # Fail closed: malformed created_at on a candidate date is
            # reported instead of silently ignored.
            if prefix[:10] in _CANDIDATE_DATE_PREFIXES or created_at[:10] in _CANDIDATE_DATE_PREFIXES:
                plan.abandoned.append(
                    Abandonment(
                        scope=f"id={row.id}",
                        reason="unparseable_created_at",
                        detail=f"created_at too short to locate a second: {created_at!r}",
                    )
                )
            continue
        by_second.setdefault(prefix, []).append(row)

    # 今晚两批：精确到秒的前缀，直接按规则 (c) 校验。
    for second in TONIGHT_SECONDS:
        group = by_second.get(second, [])
        problem = _check_batch_shape(group)
        if problem is None:
            plan.rows.extend(group)
            plan.target_seconds.append(second)
        else:
            problem.scope = second
            plan.abandoned.append(problem)

    # 历史日期：当天满足 (a) 的批次必须恰好 1 批（规则 d），再按 (c) 校验。
    for date in HISTORICAL_DATES:
        date_seconds = sorted(prefix for prefix in by_second if prefix.startswith(date))
        if not date_seconds:
            plan.abandoned.append(
                Abandonment(
                    scope=date,
                    reason="no_matching_rows",
                    detail="no rows matching rule (a) on this candidate date",
                )
            )
            continue
        if len(date_seconds) > 1:
            summary = "; ".join(
                f"{prefix}: {len(by_second[prefix])} row(s)" for prefix in date_seconds
            )
            plan.abandoned.append(
                Abandonment(
                    scope=date,
                    reason="multiple_batches_on_date",
                    detail=f"expected exactly 1 batch, found {len(date_seconds)}: {summary}",
                )
            )
            continue
        second = date_seconds[0]
        group = by_second[second]
        problem = _check_batch_shape(group)
        if problem is None:
            plan.rows.extend(group)
            plan.target_seconds.append(second)
        else:
            problem.scope = second
            plan.abandoned.append(problem)

    plan.rows.sort(key=lambda row: row.id)
    plan.target_seconds.sort()
    return plan


def _plan_summary_lines(plan: CleanupPlan, db_path: Path, expected_rows: int) -> list[str]:
    lines = [
        f"db: {db_path}",
        f"target seconds ({len(plan.target_seconds)}):",
    ]
    lines.extend(f"  {second}" for second in plan.target_seconds)
    lines.append(f"would delete {len(plan.rows)} row(s):")
    lines.extend(
        f"  id={row.id} symbol={row.symbol} signal_time={row.signal_time} "
        f"signal_type={row.signal_type}"
        for row in plan.rows
    )
    lines.append("abandoned (not deleted):")
    if plan.abandoned:
        lines.extend(
            f"  scope={item.scope} reason={item.reason} detail={item.detail}"
            for item in plan.abandoned
        )
    else:
        lines.append("  (none)")
    if len(plan.rows) == expected_rows:
        lines.append(f"total: {len(plan.rows)} selected (expected {expected_rows}): MATCH")
    else:
        lines.append(
            f"total: {len(plan.rows)} selected (expected {expected_rows}): MISMATCH "
            f"-> exit 2; --apply will refuse "
            f"(override only with --expect-rows N if you understand why)"
        )
    return lines


def _chunks(ids: Sequence[int], size: int) -> Iterator[list[int]]:
    for start in range(0, len(ids), size):
        yield list(ids[start : start + size])


def run_dry_run(db_path: Path, expected_rows: int) -> int:
    if not db_path.exists():
        print(f"ERROR: database not found: {db_path}")
        return 1
    try:
        with contextlib.closing(connect_ro(db_path)) as conn:
            plan = build_plan(conn)
    except (sqlite3.Error, CleanupError) as exc:
        print(f"ERROR: {exc}")
        return 1
    for line in _plan_summary_lines(plan, db_path, expected_rows):
        print(line)
    print("dry run: no writes performed; rerun with --apply to delete exactly these rows")
    return 0 if len(plan.rows) == expected_rows else 2


def _backup_database(db_path: Path, backup_dir: Path) -> tuple[Path, str]:
    """Online backup + PRAGMA quick_check on the backup copy.

    The source database and the quick_check connection are both opened
    strictly read-only via :func:`connect_ro` (the online backup API only
    needs a readable source), so the production database is opened
    read-write exactly once in this script: for the delete transaction.
    The timestamp reaches down to microseconds and the target is reserved
    with ``O_CREAT|O_EXCL`` before being opened through a ``mode=rwc``
    URI, so an existing backup file is never opened for writing: if the
    path already exists the caller sees a :class:`CleanupError` and
    deletes nothing.
    """
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_path = backup_dir / f"{db_path.stem}.pre-test-signal-cleanup-{timestamp}.db"
    try:
        fd = os.open(str(backup_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError as exc:
        raise CleanupError(
            f"backup target already exists, refusing to overwrite: {backup_path}"
        ) from exc
    os.close(fd)
    with contextlib.closing(
        sqlite3.connect(backup_path.resolve().as_uri() + "?mode=rwc", uri=True)
    ) as target:
        with contextlib.closing(connect_ro(db_path)) as source:
            source.backup(target)
    with contextlib.closing(connect_ro(backup_path)) as check:
        row = check.execute("PRAGMA quick_check").fetchone()
    quick_check = str(row[0]) if row else "unknown"
    return backup_path, quick_check


def _post_backup_failure_report(
    *,
    executed: bool,
    error_phase: str,
    error: str,
    deleted_rows: int,
    deleted_ids: list[int],
    db_path: Path,
    backup_path: Path,
    quick_check: str,
    expected_rows: int,
    selected_rows: int,
    abandoned: list[Abandonment],
) -> dict:
    """JSON report for a failure that happened after the backup landed.

    ``committed`` mirrors ``executed`` in both covered phases: a failed
    delete transaction committed nothing, and a failed post-commit check
    runs after a successful commit. ``deleted_ids`` lists the rows that
    were actually removed: ``[]`` when the transaction phase failed
    (nothing deleted), the full selection after a commit whose post-commit
    verification failed.
    """
    return {
        "mode": "apply",
        "executed": executed,
        "committed": executed,
        "error_phase": error_phase,
        "error": error,
        "db_path": str(db_path),
        "backup_path": str(backup_path),
        "backup_quick_check": quick_check,
        "expected_rows": expected_rows,
        "selected_rows": selected_rows,
        "deleted_rows": deleted_rows,
        "deleted_ids": deleted_ids,
        "abandoned": [asdict(item) for item in abandoned],
        "verified": False,
    }


def _rollback_quietly(conn: sqlite3.Connection | None) -> None:
    """Roll back the delete transaction if the write connection was opened."""
    if conn is None:
        return
    with contextlib.suppress(sqlite3.Error):
        conn.execute("ROLLBACK")


def _print_delete_transaction_failure(
    *,
    error: str,
    db_path: Path,
    backup_path: Path,
    quick_check: str,
    expected_rows: int,
    selected_rows: int,
    abandoned: list[Abandonment],
) -> None:
    """Print the Phase-3 failure contract: JSON report + one ERROR line.

    Shared by the three explicit failure branches (re-plan CleanupError,
    selection change, deleted-count mismatch) and the unexpected
    ``sqlite3.Error`` branch inside the delete transaction; each caller
    keeps its own exit code.
    """
    print(
        json.dumps(
            _post_backup_failure_report(
                executed=False,
                error_phase="delete_transaction",
                error=error,
                deleted_rows=0,
                deleted_ids=[],
                db_path=db_path,
                backup_path=backup_path,
                quick_check=quick_check,
                expected_rows=expected_rows,
                selected_rows=selected_rows,
                abandoned=abandoned,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
    print(
        f"ERROR: delete failed, nothing committed; "
        f"pre-deletion backup kept at {backup_path}"
    )


def run_apply(db_path: Path, expected_rows: int, backup_dir: Path) -> int:
    if not db_path.exists():
        print(f"ERROR: database not found: {db_path}")
        return 1

    # Phase 1: plan on a read-only connection; refuse before any side effect.
    try:
        with contextlib.closing(connect_ro(db_path)) as conn:
            plan = build_plan(conn)
    except (sqlite3.Error, CleanupError) as exc:
        print(f"ERROR: {exc}")
        return 1
    selected_ids = [row.id for row in plan.rows]
    if len(selected_ids) != expected_rows:
        print(
            json.dumps(
                {
                    "mode": "apply",
                    "executed": False,
                    "refused": "selected_row_count_mismatch",
                    "db_path": str(db_path),
                    "expected_rows": expected_rows,
                    "selected_rows": len(selected_ids),
                    "backup_path": None,
                    "backup_quick_check": None,
                    "deleted_rows": 0,
                    "deleted_ids": [],
                    "abandoned": [asdict(item) for item in plan.abandoned],
                    "verified": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    if not selected_ids:
        # Empty selection (only reachable with --expect-rows 0): a no-op.
        # No backup is created, no transaction is opened, nothing deleted.
        print(
            json.dumps(
                {
                    "mode": "apply",
                    "executed": False,
                    "nothing_selected": True,
                    "db_path": str(db_path),
                    "expected_rows": expected_rows,
                    "selected_rows": 0,
                    "backup_path": None,
                    "backup_quick_check": None,
                    "deleted_rows": 0,
                    "deleted_ids": [],
                    "abandoned": [asdict(item) for item in plan.abandoned],
                    "verified": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    # Phase 2: backup + quick_check; stop on failure before deleting anything.
    try:
        backup_path, quick_check = _backup_database(db_path, backup_dir)
    except (sqlite3.Error, OSError, CleanupError) as exc:
        print(f"ERROR: backup failed, nothing deleted: {exc}")
        return 1
    if quick_check != "ok":
        print(
            json.dumps(
                {
                    "mode": "apply",
                    "executed": False,
                    "refused": "backup_quick_check_failed",
                    "db_path": str(db_path),
                    "backup_path": str(backup_path),
                    "backup_quick_check": quick_check,
                    "deleted_rows": 0,
                    "deleted_ids": [],
                    "abandoned": [asdict(item) for item in plan.abandoned],
                    "verified": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    # Phase 3: open the write connection, re-plan inside a single write
    # transaction, then delete by id. Opening the write connection happens
    # inside the try block: if it fails there (lock, permissions, corrupt
    # file) the backup has already landed, so the same post-backup JSON
    # contract below applies instead of a traceback.
    deleted = 0
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(db_path), isolation_level=None)
        conn.execute("BEGIN IMMEDIATE")
        try:
            plan_tx = build_plan(conn)
        except CleanupError as exc:
            _rollback_quietly(conn)
            _print_delete_transaction_failure(
                error=f"re-plan inside transaction failed, nothing deleted: {exc}",
                db_path=db_path,
                backup_path=backup_path,
                quick_check=quick_check,
                expected_rows=expected_rows,
                selected_rows=len(selected_ids),
                abandoned=plan.abandoned,
            )
            return 1
        ids_tx = [row.id for row in plan_tx.rows]
        if ids_tx != selected_ids:
            _rollback_quietly(conn)
            _print_delete_transaction_failure(
                error=(
                    "selection changed between plan and transaction, "
                    f"nothing deleted (planned {len(selected_ids)}, saw {len(ids_tx)})"
                ),
                db_path=db_path,
                backup_path=backup_path,
                quick_check=quick_check,
                expected_rows=expected_rows,
                selected_rows=len(selected_ids),
                abandoned=plan.abandoned,
            )
            return 2
        for chunk in _chunks(selected_ids, _DELETE_CHUNK):
            placeholders = ",".join("?" * len(chunk))
            cursor = conn.execute(
                f"DELETE FROM {TABLE} WHERE id IN ({placeholders})", chunk
            )
            deleted += int(cursor.rowcount or 0)
        if deleted != len(selected_ids):
            _rollback_quietly(conn)
            _print_delete_transaction_failure(
                error=(
                    f"deleted {deleted} row(s), expected {len(selected_ids)}; "
                    "transaction rolled back"
                ),
                db_path=db_path,
                backup_path=backup_path,
                quick_check=quick_check,
                expected_rows=expected_rows,
                selected_rows=len(selected_ids),
                abandoned=plan.abandoned,
            )
            return 1
        conn.execute("COMMIT")
    except sqlite3.Error as exc:
        _rollback_quietly(conn)
        _print_delete_transaction_failure(
            error=f"{type(exc).__name__}: {exc}",
            db_path=db_path,
            backup_path=backup_path,
            quick_check=quick_check,
            expected_rows=expected_rows,
            selected_rows=len(selected_ids),
            abandoned=plan.abandoned,
        )
        return 1
    except Exception:
        _rollback_quietly(conn)
        raise
    finally:
        if conn is not None:
            conn.close()

    # Phase 4: verify after commit.
    remaining = 0
    try:
        with contextlib.closing(connect_ro(db_path)) as conn:
            for chunk in _chunks(selected_ids, _DELETE_CHUNK):
                placeholders = ",".join("?" * len(chunk))
                row = conn.execute(
                    f"SELECT COUNT(*) FROM {TABLE} WHERE id IN ({placeholders})", chunk
                ).fetchone()
                remaining += int(row[0] or 0)
    except sqlite3.Error as exc:
        print(
            json.dumps(
                _post_backup_failure_report(
                    executed=True,
                    error_phase="post_commit_verification",
                    error=f"{type(exc).__name__}: {exc}",
                    deleted_rows=deleted,
                    deleted_ids=selected_ids,
                    db_path=db_path,
                    backup_path=backup_path,
                    quick_check=quick_check,
                    expected_rows=expected_rows,
                    selected_rows=len(selected_ids),
                    abandoned=plan.abandoned,
                ),
                ensure_ascii=False,
                indent=2,
            )
        )
        print(
            f"ERROR: post-commit check failed; "
            f"pre-deletion backup kept at {backup_path}"
        )
        return 1
    verified = remaining == 0 and deleted == expected_rows
    report = {
        "mode": "apply",
        "executed": True,
        "committed": True,
        "db_path": str(db_path),
        "backup_path": str(backup_path),
        "backup_quick_check": quick_check,
        "expected_rows": expected_rows,
        "selected_rows": len(selected_ids),
        "deleted_rows": deleted,
        "deleted_ids": selected_ids,
        "abandoned": [asdict(item) for item in plan.abandoned],
        "verified": verified,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not verified:
        print(
            f"ERROR: post-commit verification failed "
            f"(remaining={remaining}, deleted={deleted}); "
            f"restore from {backup_path} if needed"
        )
        return 1
    return 0


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="One-shot cleanup of test signals in tradeflow.db (dry-run by default).",
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite DB path")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Backup then delete the selected rows; default is dry-run only",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=DEFAULT_BACKUP_DIR,
        help="Directory for the pre-cleanup backup (only used with --apply)",
    )
    parser.add_argument(
        "--expect-rows",
        type=int,
        default=DEFAULT_EXPECTED_ROWS,
        help=f"Expected number of rows to delete (default {DEFAULT_EXPECTED_ROWS})",
    )
    args = parser.parse_args(argv)
    if args.expect_rows < 0:
        parser.error("--expect-rows must be >= 0")
    return args


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    if args.apply:
        return run_apply(args.db, args.expect_rows, args.backup_dir)
    return run_dry_run(args.db, args.expect_rows)


if __name__ == "__main__":
    raise SystemExit(main())
