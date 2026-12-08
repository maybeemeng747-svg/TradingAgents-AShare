# [SCORE-005B] stage_api_persistence_contract
"""七阶段裁决字段 API 与持久化往返契约（SCORE-005B）。

SCORE-005A 在 create 路径把 ``playbook_stage_adjudication`` 写入报告
``result_data``（JSON 列）。SCORE-005B 契约：

1. 保存时使用 SCORE-005A 已计算值并补 ``version`` 戳；读取（详情/列表/
   重启）原样恢复——字段为空、0、空数组或旧记录不得错误回填，读取层
   不得二次重算覆盖已裁决字段。
2. ``reports`` 表新增 ``playbook_stage_adjudication`` JSON 投影列（列表
   查询 defer ``result_data``，没有独立列就会丢字段），旧库自动迁移，
   只在隔离 tmp_path / temp DB 验证。
3. 未知旧枚举不得崩溃，必须以 ``unsupported_enums`` 显式标记
   unknown/unsupported，绝不洗成合法值。
4. API schema（ReportResponse / ReportSummaryResponse）暴露的
   ``playbook_stage_adjudication`` 与 service 持久化输出逐键一致；
   ``execution_action`` 仍以既有安全契约为底层真源。

测试红线：全部使用 tmp_path 文件型隔离 SQLite，每个 fixture 显式断言
连接的是临时路径且不是生产 tradingagents.db / tradeflow.db；全程
fixture/mock，无 live LLM / 行情 / 飞书。
"""

from __future__ import annotations

import copy
import sqlite3
import threading
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROD_TA_DB = (PROJECT_ROOT / "tradingagents.db").resolve()
PROD_TF_DB = (PROJECT_ROOT / "tradeflow.db").resolve()

# [SCORE-005B] build_stage_adjudication / map_playbook_stage 输出的完整键集
ADJUDICATION_KEYS = (
    "playbook_stage",
    "playbook_action_label",
    "execution_action",
    "stage_reason_codes",
    "upgrade_conditions",
    "downgrade_conditions",
    "invalidation_conditions",
    "stage_data_status",
    "input_status",
)
ALLOWED_EXECUTION_ACTIONS = {"WAIT", "ENTER", "HOLD", "REDUCE", "EXIT"}


def _assert_isolated(db_path: Path) -> None:
    """测试红线自检：连接必须是 tmp_path 下的隔离库，绝不碰生产 DB。"""
    resolved = db_path.resolve()
    assert tmp_root_check(resolved), f"DB 不在隔离 tmp 目录内: {resolved}"
    assert resolved != PROD_TA_DB, "测试试图打开生产 tradingagents.db"
    assert resolved != PROD_TF_DB, "测试试图打开生产 tradeflow.db"


def tmp_root_check(resolved: Path) -> bool:
    parts = set(resolved.parts)
    return "tmp" in parts or "pytest-" in resolved.name or "score005b" in resolved.name


def _make_sessionmaker(tmp_path: Path, name: str = "score005b.db"):
    """隔离 tmp_path 文件型 SQLite（可重启往返），显式断言非生产路径。"""
    db_path = Path(tmp_path) / name
    _assert_isolated(db_path)
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    assert str(db_path) in str(engine.url), f"engine 未连接隔离库: {engine.url}"
    from api.database import Base

    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(bind=engine), db_path


def _production_style_snapshot() -> dict:
    """[SCORE-001B] HAS_DATA 形态快照，让 create 链产出确定性的七阶段载荷。"""
    return {
        "status": "HAS_DATA",
        "snapshot": {
            "symbol": "600519.SH",
            "scores": {
                "research_evidence_confidence": 82,
                "thesis_quality": 78,
            },
        },
    }


def _production_style_result_data() -> dict:
    """带显式两卡 + 快照的报告 result_data（SCORE-005A create 链输入形态）。"""
    return {
        "research_score_snapshot": _production_style_snapshot(),
        "entry_timing_card": {"data_status": "ok", "entry_timing": 80.0},
        "portfolio_fit_card": {
            "data_status": "ok",
            "tradable_by_user": True,
            "position_overweight": False,
            "insufficient_cash": False,
            "context_unknown": False,
        },
        "playbook_contract": {
            "playbook_stage": "observe",
            "current_position_pct": 0,
            "core_position_qty": 0,
            "tactical_position_qty": 0,
        },
        "research_direction": "中性",
        "execution_action": "WAIT",
        "action_label": "观察",
    }


def _insert_report_row(Session, *, report_id: str, result_data, with_column=True):
    """直接插入 ReportDB 行（绕过 create_report，模拟历史写入者）。

    ``with_column=True`` 模拟 SCORE-005B 时代写入者：result_data 与投影列
    同时落库；``with_column=False`` 模拟旧写入者：新列保持 NULL。
    """
    from api.database import ReportDB

    column_payload = (
        result_data.get("playbook_stage_adjudication")
        if isinstance(result_data, dict)
        else None
    )
    if not isinstance(column_payload, dict):
        column_payload = None
    db = Session()
    try:
        row = ReportDB(
            id=report_id,
            user_id="u-score005b",
            symbol="600519.SH",
            trade_date="2026-10-19",
            status="completed",
            decision="WAIT",
            direction="中性",
            research_direction="中性",
            execution_action="WAIT",
            action_label="观察",
            result_data=result_data,
            playbook_stage_adjudication=column_payload if with_column else None,
        )
        db.add(row)
        db.commit()
        return report_id
    finally:
        db.close()


# ─────────────────────────── 隔离性自检 ───────────────────────────


def test_conftest_global_database_url_is_isolated():
    """全局 DATABASE_URL（conftest 隔离）绝不指向生产 tradingagents.db。"""
    from api import database as api_database

    url = api_database.DATABASE_URL
    assert url.startswith("sqlite"), url
    raw = url.replace("sqlite:///", "").replace("sqlite://", "")
    if raw in ("", ":memory:"):
        return
    assert Path(raw).resolve() != PROD_TA_DB
    assert Path(raw).resolve() != PROD_TF_DB


def test_fixture_db_is_temp_and_not_prod(tmp_path):
    """fixture 显式断言连接临时路径（本红线测试的活证明）。"""
    engine, Session, db_path = _make_sessionmaker(tmp_path)
    try:
        _assert_isolated(db_path)
        assert db_path.exists()
    finally:
        engine.dispose()


# ─────────────────────────── schema 迁移 ───────────────────────────


def test_new_column_in_fresh_schema(tmp_path):
    """全新库：reports 表必须有 playbook_stage_adjudication JSON 列。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "fresh.db")
    try:
        conn = sqlite3.connect(str(engine.url).replace("sqlite:///", ""))
        cols = {r[1] for r in conn.execute("PRAGMA table_info(reports)").fetchall()}
        conn.close()
        assert "playbook_stage_adjudication" in cols
    finally:
        engine.dispose()


def test_legacy_db_without_column_auto_migrates(tmp_path, monkeypatch):
    """旧 schema（无新列）自动迁移：加列且旧数据原样保留。"""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE reports (
            id VARCHAR(36) PRIMARY KEY,
            user_id VARCHAR(64),
            symbol VARCHAR(20) NOT NULL,
            trade_date VARCHAR(10) NOT NULL,
            decision VARCHAR(50),
            direction VARCHAR(50),
            execution_action VARCHAR(20),
            action_label VARCHAR(50),
            confidence INTEGER,
            target_price FLOAT,
            stop_loss_price FLOAT,
            result_data JSON,
            risk_items JSON,
            key_metrics JSON,
            analyst_traces JSON,
            market_report TEXT,
            sentiment_report TEXT,
            news_report TEXT,
            fundamentals_report TEXT,
            created_at DATETIME,
            updated_at DATETIME
        );
        INSERT INTO reports (id, symbol, trade_date, result_data)
        VALUES ('legacy-1', '600519.SH', '2026-01-05', '{"decision": "WAIT"}');
        """
    )
    conn.commit()
    conn.close()

    from api import database as api_database

    legacy_engine = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    monkeypatch.setattr(api_database, "engine", legacy_engine)
    try:
        api_database._ensure_report_schema()
        conn = sqlite3.connect(str(db_path))
        cols = {r[1] for r in conn.execute("PRAGMA table_info(reports)").fetchall()}
        row = conn.execute(
            "SELECT id, result_data FROM reports WHERE id = 'legacy-1'"
        ).fetchone()
        conn.close()
        assert "playbook_stage_adjudication" in cols
        assert row == ("legacy-1", '{"decision": "WAIT"}'), "迁移不得动旧数据"
    finally:
        legacy_engine.dispose()


# ─────────────────────── create / read / list / restart ───────────────────────


def _create_report(Session, *, report_id=None, result_data=None, playbook_contract=None):
    from api.services import report_service

    db = Session()
    try:
        return report_service.create_report(
            db=db,
            symbol="600519.SH",
            trade_date="2026-10-19",
            decision="WAIT",
            result_data=result_data or _production_style_result_data(),
            user_id="u-score005b",
            report_id=report_id,
            playbook_contract=playbook_contract,
        )
    finally:
        db.close()


def _require_payload(obj, where: str) -> dict:
    payload = getattr(obj, "playbook_stage_adjudication", None)
    assert isinstance(payload, dict), f"{where} 丢失七阶段载荷: {payload!r}"
    for key in ADJUDICATION_KEYS:
        assert key in payload, f"{where} 缺键 {key}: keys={sorted(payload)}"
    assert payload.get("version") == 1, f"{where} version 戳错误: {payload.get('version')!r}"
    return payload


def test_create_report_uses_explicit_confirmation_plan(tmp_path, monkeypatch):
    from api.services import stage_service_adapter

    received = {}
    build = stage_service_adapter.build_stage_adjudication

    def capture(**kwargs):
        received.update(kwargs)
        return build(**kwargs)

    monkeypatch.setattr(stage_service_adapter, "build_stage_adjudication", capture)
    engine, Session, _ = _make_sessionmaker(tmp_path, "confirmation-plan.db")
    try:
        data = _production_style_result_data()
        data["has_confirm_status"] = "true"
        plan = {
            "confirm_evidence_count": 0,
            "has_confirm_status": False,
            "has_retreat_condition": True,
        }
        row = _create_report(Session, result_data=data, playbook_contract=plan)
        stored = row.result_data["playbook_contract"]
        assert {key: stored[key] for key in plan} == plan
        assert received["confirm_evidence_count"] == 0
        assert received["has_confirm_status"] is False
        assert received["has_retreat_condition"] is True
        reasons = _require_payload(row, "create")["stage_reason_codes"]
        assert "CONFIRM_STATUS_INVALID" not in reasons
    finally:
        engine.dispose()


def test_create_persists_adjudication_with_version(tmp_path):
    """create 后：行级投影列 + result_data 都带完整载荷与 version=1。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "create.db")
    try:
        row = _create_report(Session)
        payload = _require_payload(row, "create 返回行")
        in_result = row.result_data.get("playbook_stage_adjudication")
        assert in_result == payload, "投影列必须与 result_data 载荷逐键一致"
        assert row.execution_action in ALLOWED_EXECUTION_ACTIONS
        assert row.execution_action == payload["execution_action"]
    finally:
        engine.dispose()


def test_get_report_roundtrip_preserves_payload_verbatim(tmp_path):
    """read（详情）：原样恢复，无重算漂移。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "read.db")
    try:
        row = _create_report(Session)
        saved = copy.deepcopy(row.playbook_stage_adjudication)

        from api.services import report_service

        db = Session()
        try:
            loaded = report_service.get_report(db, row.id, user_id="u-score005b")
        finally:
            db.close()
        assert loaded is not None
        assert loaded.playbook_stage_adjudication == saved
        assert loaded.result_data.get("playbook_stage_adjudication") == saved
    finally:
        engine.dispose()


def test_read_paths_never_recompute_adjudication(tmp_path, monkeypatch):
    """读取层（get_report / get_reports_by_user / 响应适配）禁止二次重算：
    把重算入口换成炸弹，读路径不得触发。"""
    from api.services import report_service, stage_service_adapter

    engine, Session, _ = _make_sessionmaker(tmp_path, "norecompute.db")
    try:
        row = _create_report(Session)
        saved = copy.deepcopy(row.playbook_stage_adjudication)

        def _bomb(*args, **kwargs):  # pragma: no cover - 触发即失败
            raise AssertionError("读取层重算了七阶段裁决（禁止）")

        monkeypatch.setattr(stage_service_adapter, "build_stage_adjudication", _bomb)
        monkeypatch.setattr(
            report_service, "attach_report_stage_adjudication", _bomb
        )

        db = Session()
        try:
            detail = report_service.get_report(db, row.id)
            listed = report_service.get_reports_by_user(db, user_id="u-score005b")
        finally:
            db.close()
        assert detail.playbook_stage_adjudication == saved
        assert len(listed) == 1
        assert listed[0].playbook_stage_adjudication == saved

        # 响应适配层同样不得触发重算
        from api.main import _attach_report_data_blockers_for_response

        enriched = _attach_report_data_blockers_for_response(detail)
        assert enriched.playbook_stage_adjudication == saved
    finally:
        engine.dispose()


def test_list_reports_carries_persisted_adjudication(tmp_path):
    """list：summary 查询 defer result_data，投影列必须补上载荷。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "list.db")
    try:
        row = _create_report(Session)
        saved = copy.deepcopy(row.playbook_stage_adjudication)

        from api.services import report_service

        db = Session()
        try:
            reports = report_service.get_reports_by_user(
                db, user_id="u-score005b", symbol="600519.SH"
            )
            latest = report_service.get_latest_reports_by_symbols(
                db, symbols=["600519.SH"], user_id="u-score005b"
            )
        finally:
            db.close()
        assert len(reports) == 1
        assert reports[0].playbook_stage_adjudication == saved
        assert len(latest) == 1
        assert latest[0].playbook_stage_adjudication == saved
    finally:
        engine.dispose()


def test_restart_reopens_same_db_payload_intact(tmp_path):
    """restart：dispose 后重开同一 tmp 库，载荷逐键一致。"""
    engine, Session, db_path = _make_sessionmaker(tmp_path, "restart.db")
    try:
        row = _create_report(Session)
        saved = copy.deepcopy(row.playbook_stage_adjudication)
    finally:
        engine.dispose()

    engine2 = create_engine(
        f"sqlite:///{db_path}", connect_args={"check_same_thread": False}
    )
    _assert_isolated(db_path)
    Session2 = sessionmaker(bind=engine2)
    try:
        from api.services import report_service

        db = Session2()
        try:
            loaded = report_service.get_report(db, row.id)
        finally:
            db.close()
        _require_payload(loaded, "restart 后")
        assert loaded.playbook_stage_adjudication == saved
    finally:
        engine2.dispose()


# ─────────────────────────── 旧记录 / 空值 ───────────────────────────


def _response_adapter():
    from api.main import _attach_report_data_blockers_for_response

    return _attach_report_data_blockers_for_response


def test_pre005a_row_without_adjudication_reads_none_no_backfill(tmp_path):
    """旧记录（SCORE-005A 之前，完全无载荷）：读取不得编造/回填。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "pre005a.db")
    try:
        rid = _insert_report_row(
            Session, report_id="pre005a-1", result_data={"decision": "WAIT"}
        )
        from api.services import report_service

        db = Session()
        try:
            loaded = report_service.get_report(db, rid)
            loaded = _response_adapter()(loaded)
            assert loaded.playbook_stage_adjudication is None
        finally:
            db.close()

        # 无错误回填：重开查询，列仍是 NULL
        db = Session()
        try:
            fresh = db.query(report_service.ReportDB).filter_by(id=rid).first()
            assert fresh.playbook_stage_adjudication is None
            assert "playbook_stage_adjudication" not in (fresh.result_data or {})
        finally:
            db.close()
    finally:
        engine.dispose()


def test_score005a_row_without_version_restored_from_result_data(tmp_path):
    """SCORE-005A 旧行（载荷在 result_data、投影列 NULL）：详情读取时
    原样恢复（不补 version、不写回列），列表侧不丢列值也不编造。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "pre005b.db")
    try:
        legacy_payload = {
            "playbook_stage": "observe",
            "playbook_action_label": "观察",
            "execution_action": "WAIT",
            "stage_reason_codes": ["VETO_STRUCTURE_CONFLICT"],
            "upgrade_conditions": [],
            "downgrade_conditions": [],
            "invalidation_conditions": [],
            "stage_data_status": "veto_missing",
            "input_status": {"veto_result": "missing"},
        }
        rid = _insert_report_row(
            Session,
            report_id="pre005b-1",
            result_data={"decision": "WAIT", "playbook_stage_adjudication": legacy_payload},
            with_column=False,
        )
        from api.services import report_service

        db = Session()
        try:
            loaded = report_service.get_report(db, rid)
            loaded = _response_adapter()(loaded)
            # 原样恢复：不加 version、不重算
            assert loaded.playbook_stage_adjudication == legacy_payload
        finally:
            db.close()

        db = Session()
        try:
            fresh = db.query(report_service.ReportDB).filter_by(id=rid).first()
            assert fresh.playbook_stage_adjudication is None, "读取不得回填投影列"
            assert fresh.result_data["playbook_stage_adjudication"] == legacy_payload
        finally:
            db.close()
    finally:
        engine.dispose()


def test_zero_version_and_empty_arrays_survive_roundtrip(tmp_path):
    """version=0、空数组、空串：读取原样恢复，不得错误回填默认值。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "emptyvals.db")
    try:
        odd_payload = {
            "playbook_stage": "observe",
            "playbook_action_label": "观察",
            "execution_action": "WAIT",
            "stage_reason_codes": [],
            "upgrade_conditions": [],
            "downgrade_conditions": [],
            "invalidation_conditions": [],
            "stage_data_status": "",
            "input_status": {},
            "version": 0,
        }
        rid = _insert_report_row(
            Session,
            report_id="odd-1",
            result_data={"decision": "WAIT", "playbook_stage_adjudication": odd_payload},
        )
        from api.services import report_service

        db = Session()
        try:
            loaded = report_service.get_report(db, rid)
            listed = report_service.get_reports_by_user(db, user_id="u-score005b")
        finally:
            db.close()
        assert loaded.playbook_stage_adjudication == odd_payload
        assert listed[0].playbook_stage_adjudication == odd_payload
        marked = _response_adapter()(loaded).playbook_stage_adjudication
        assert marked["version"] == 0, "version=0 不得被回填成当前版本"
        assert marked["stage_reason_codes"] == []
        assert marked["stage_data_status"] == ""
    finally:
        engine.dispose()


def test_stamp_version_setdefault_semantics():
    """version 戳：缺失补 1；已有（含 0）不覆盖；无载荷/非 dict 不动。"""
    from api.services import report_service

    stamp = report_service.stamp_stage_adjudication_version

    payload = {"playbook_stage": "observe", "stage_reason_codes": ["X"]}
    out = stamp({"playbook_stage_adjudication": copy.deepcopy(payload)})
    assert out["playbook_stage_adjudication"]["version"] == 1
    assert "version" not in payload, "不得原地改写入参"

    existing = dict(payload, version=0)
    out = stamp({"playbook_stage_adjudication": existing})
    assert out["playbook_stage_adjudication"]["version"] == 0

    assert stamp({"decision": "WAIT"}) == {"decision": "WAIT"}
    assert stamp(None) is None
    assert stamp("not-a-dict") == "not-a-dict"
    assert stamp({"playbook_stage_adjudication": None}) == {
        "playbook_stage_adjudication": None
    }


# ─────────────────────────── 未知旧枚举 ───────────────────────────


def test_unknown_enums_no_crash_and_marked_unsupported(tmp_path):
    """未知旧枚举：不崩溃、原样透传、显式标记 unsupported_enums。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "unknown.db")
    try:
        weird = {
            "playbook_stage": "raid_mode_v0",
            "playbook_action_label": "未知阶段",
            "execution_action": "WAIT",
            "stage_reason_codes": ["LEGACY_ENUM"],
            "upgrade_conditions": [],
            "downgrade_conditions": [],
            "invalidation_conditions": [],
            "stage_data_status": "quantum",
            "input_status": {},
            "version": 1,
        }
        rid = _insert_report_row(
            Session,
            report_id="weird-1",
            result_data={"decision": "WAIT", "playbook_stage_adjudication": weird},
        )
        from api.services import report_service

        db = Session()
        try:
            loaded = report_service.get_report(db, rid)
            listed = report_service.get_reports_by_user(db, user_id="u-score005b")
        finally:
            db.close()
        # 存储与列表原样透传，不崩溃
        assert loaded.playbook_stage_adjudication["playbook_stage"] == "raid_mode_v0"
        assert listed[0].playbook_stage_adjudication["stage_data_status"] == "quantum"

        marked = _response_adapter()(loaded).playbook_stage_adjudication
        # 裁决值原样保留
        assert marked["playbook_stage"] == "raid_mode_v0"
        assert marked["stage_data_status"] == "quantum"
        # 附加标记（不覆盖原值）
        assert set(marked.get("unsupported_enums", [])) == {
            "playbook_stage",
            "stage_data_status",
        }

        # API schema 校验不因未知枚举崩溃
        from api.main import ReportResponse, ReportSummaryResponse

        resp = ReportResponse.model_validate(loaded)
        assert resp.playbook_stage_adjudication["playbook_stage"] == "raid_mode_v0"
        summary = ReportSummaryResponse.model_validate(listed[0])
        assert summary.playbook_stage_adjudication["stage_data_status"] == "quantum"
    finally:
        engine.dispose()


def test_known_enums_not_marked_and_payload_byte_identical(tmp_path):
    """健康载荷：响应层不做任何改写（无 unsupported_enums 键）。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "healthy.db")
    try:
        row = _create_report(Session)
        saved = copy.deepcopy(row.playbook_stage_adjudication)
        from api.services import report_service

        db = Session()
        try:
            loaded = report_service.get_report(db, row.id)
        finally:
            db.close()
        marked = _response_adapter()(loaded).playbook_stage_adjudication
        assert marked == saved
        assert "unsupported_enums" not in marked
    finally:
        engine.dispose()


def test_mark_unsupported_stage_enums_unit():
    """纯函数：未知才标记；None/空串不标记；非 dict 原样返回。"""
    from api.services import report_service

    mark = report_service.mark_unsupported_stage_enums

    healthy = {"playbook_stage": "observe", "stage_data_status": "ok"}
    assert mark(healthy) is healthy, "健康载荷必须原样返回（同一对象）"

    mixed = {"playbook_stage": "observe", "stage_data_status": "wat"}
    assert mark(mixed).get("unsupported_enums") == ["stage_data_status"]

    empty = {"playbook_stage": None, "stage_data_status": ""}
    assert mark(empty) is empty

    assert mark(None) is None
    assert mark("junk") == "junk"


# ─────────────────────── 并发重复保存 / 回滚失败 ───────────────────────


def test_duplicate_save_same_report_id_updates_payload_atomically(tmp_path):
    """重复保存（同 report_id）：更新路径，载荷完整覆盖、仅一行。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "dup.db")
    try:
        first = _create_report(Session, report_id="dup-1")
        _create_report(Session, report_id="dup-1")
        from api.services import report_service

        db = Session()
        try:
            rows = db.query(report_service.ReportDB).filter_by(id="dup-1").all()
            assert len(rows) == 1
        finally:
            db.close()
        _require_payload(first, "重复保存后返回行")
    finally:
        engine.dispose()


def test_concurrent_duplicate_saves_leave_single_intact_row(tmp_path):
    """并发重复保存：两线程各自会话同时保存同 report_id，最终只有一行
    且载荷完整（无半截载荷）。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "concurrent.db")
    try:
        errors: list[str] = []

        def _worker():
            try:
                db = Session()
                try:
                    from api.services import report_service

                    report_service.create_report(
                        db=db,
                        symbol="600519.SH",
                        trade_date="2026-10-19",
                        decision="WAIT",
                        result_data=_production_style_result_data(),
                        user_id="u-score005b",
                        report_id="race-1",
                    )
                finally:
                    db.close()
            except Exception as exc:  # pragma: no cover - 记录线程内失败
                errors.append(f"{type(exc).__name__}: {exc}")

        threads = [threading.Thread(target=_worker) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert not errors, f"并发保存异常: {errors}"

        from api.services import report_service

        db = Session()
        try:
            rows = db.query(report_service.ReportDB).filter_by(id="race-1").all()
            assert len(rows) == 1, f"并发重复保存产生 {len(rows)} 行"
            _require_payload(rows[0], "并发保存后")
        finally:
            db.close()
    finally:
        engine.dispose()


def test_commit_failure_leaves_no_partial_adjudication(tmp_path, monkeypatch):
    """回滚失败路径：commit 抛异常 → 无部分写入；恢复后可重试成功。"""
    from sqlalchemy.orm import Session as SASession

    engine, Session, _ = _make_sessionmaker(tmp_path, "rollback.db")
    try:
        real_commit = SASession.commit
        state = {"failed": False}

        def flaky_commit(self):
            if not state["failed"]:
                state["failed"] = True
                raise RuntimeError("simulated commit failure")
            return real_commit(self)

        monkeypatch.setattr(SASession, "commit", flaky_commit)

        from api.services import report_service

        db = Session()
        try:
            with pytest.raises(RuntimeError):
                report_service.create_report(
                    db=db,
                    symbol="600519.SH",
                    trade_date="2026-10-19",
                    decision="WAIT",
                    result_data=_production_style_result_data(),
                    user_id="u-score005b",
                    report_id="rb-1",
                )
        finally:
            db.rollback()
            db.close()

        monkeypatch.setattr(SASession, "commit", real_commit)

        db = Session()
        try:
            rows = db.query(report_service.ReportDB).filter_by(id="rb-1").all()
            assert rows == [], "失败的保存不得留下任何行（含半截裁决载荷）"
        finally:
            db.close()

        # 恢复后重试成功且载荷完整
        row = _create_report(Session, report_id="rb-1")
        _require_payload(row, "重试保存后")
    finally:
        engine.dispose()


# ─────────────────────── API schema ↔ service 一致性 ───────────────────────


def test_response_schemas_declare_stage_adjudication_field():
    """ReportResponse / ReportSummaryResponse 必须暴露
    playbook_stage_adjudication 可选字段。"""
    from api.main import ReportResponse, ReportSummaryResponse

    for model in (ReportResponse, ReportSummaryResponse):
        assert "playbook_stage_adjudication" in model.model_fields
        field = model.model_fields["playbook_stage_adjudication"]
        assert field.is_required() is False, f"{model.__name__} 字段必须可选"
        assert field.default is None, f"{model.__name__} 默认必须 None（旧记录不受影响）"


def test_report_response_roundtrip_matches_service_output(tmp_path):
    """API schema 序列化结果与 service 持久化输出逐键一致（详情+列表）。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "schema.db")
    try:
        row = _create_report(Session)
        saved = copy.deepcopy(row.playbook_stage_adjudication)
        from api.services import report_service

        db = Session()
        try:
            detail = report_service.get_report(db, row.id)
            listed = report_service.get_reports_by_user(db, user_id="u-score005b")
        finally:
            db.close()

        from api.main import ReportResponse, ReportSummaryResponse

        detail_resp = ReportResponse.model_validate(detail)
        assert detail_resp.playbook_stage_adjudication == saved

        enriched = _response_adapter()(detail)
        enriched_resp = ReportResponse.model_validate(enriched)
        assert enriched_resp.playbook_stage_adjudication == saved

        summary_resp = ReportSummaryResponse.model_validate(listed[0])
        assert summary_resp.playbook_stage_adjudication == saved
    finally:
        engine.dispose()


def test_execution_action_strong_gate_source_of_truth_unchanged(tmp_path):
    """execution_action 真源不变：顶层字段仍由 resolve_report_fields /
    强动作词安全契约决定，裁决载荷不反向覆盖。"""
    engine, Session, _ = _make_sessionmaker(tmp_path, "gate.db")
    try:
        row = _create_report(Session)
        from api.services import report_service

        resolved = report_service.resolve_report_fields(
            result_data=row.result_data,
        )
        assert row.execution_action == resolved["execution_action"]
        assert row.action_label == resolved["action_label"]
        payload = row.playbook_stage_adjudication
        assert payload["execution_action"] in ALLOWED_EXECUTION_ACTIONS
    finally:
        engine.dispose()
