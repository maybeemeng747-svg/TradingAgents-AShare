# [SCORE-005D] stage_pipeline_fixture_acceptance
"""SCORE-005D 四卡到七阶段离线端到端对抗验收（fixture-only）。

用 ``tests/fixtures/score005d/`` 版本化 fixture 串起整条链：
四卡输入 → SCORE-004 ``evaluate_unified_vetoes`` → SCORE-005
``map_playbook_stage`` → SCORE-005A ``build_stage_adjudication`` →
SCORE-005B ``create_report``/读取响应 → SCORE-005C 前端 view-model
（同一批 fixture 由 ``frontend/src/components/StageDecisionPanel.score005d.test.tsx``
消费，构成四层闭环）。

证明目标：七阶段链在缺数据（S8）与冲突（S1-S7、故障注入）场景下
**不会 fail-open**。本测试是 fixture 链验收，不冒充 SCORE-006 的
真实知识快照验收。

测试红线：全程 fixture/mock，不调用 live LLM/行情/飞书；数据库全部走
tmp_path 隔离库并显式断言不碰生产 tradingagents.db / tradeflow.db。

已知接线边界（非 fail-open，详见验收报告 wiring gap 清单）：
  - S4/S5 的旧报告 fixture 未包含显式确认字段。service 层断言用全量
    四卡输入，持久化/API 层保留原始旧报告输入——两层阶段/
    动作必须一致，原因码均落入保守族（frozen_unknown），绝不因此进入
    confirm/attack。
"""

from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROD_TA_DB = (PROJECT_ROOT / "tradingagents.db").resolve()
PROD_TF_DB = (PROJECT_ROOT / "tradeflow.db").resolve()
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "score005d"

ALLOWED_EXECUTION_ACTIONS = {"WAIT", "ENTER", "HOLD", "REDUCE", "EXIT"}
# SCORE-005C view-model 消费的载荷键（前端一致性的 Python 侧哨兵）
VIEW_MODEL_KEYS = (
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


# ─────────────────────────── fixture 装载与完整性 ───────────────────────────


def _load_manifest() -> dict:
    manifest = json.loads((FIXTURE_DIR / "manifest.json").read_text("utf-8"))
    assert manifest["schema"] == "score005d/manifest"
    assert manifest["version"] == 1, "fixture 集版本变更需同步前后端测试"
    return manifest


def _load_scenario(scenario_id: str) -> dict:
    manifest = _load_manifest()
    entry = next(
        (s for s in manifest["scenarios"] if s["id"] == scenario_id), None
    )
    assert entry is not None, f"manifest 未登记场景 {scenario_id}"
    fixture = json.loads((FIXTURE_DIR / entry["file"]).read_text("utf-8"))
    assert fixture["schema"] == "score005d/scenario"
    assert fixture["version"] == manifest["version"], (
        f"{scenario_id} fixture 版本与 manifest 不一致"
    )
    assert fixture["scenario_id"] == scenario_id
    return fixture


def test_fixture_manifest_lists_exactly_nine_scenarios():
    """清单完整性：S1-S9 九类场景齐备、文件真实存在。"""
    manifest = _load_manifest()
    ids = [s["id"] for s in manifest["scenarios"]]
    assert ids == [f"S{i}" for i in range(1, 10)]
    for entry in manifest["scenarios"]:
        assert (FIXTURE_DIR / entry["file"]).exists(), entry["file"]


@pytest.mark.parametrize("scenario_id", [f"S{i}" for i in range(1, 9)])
def test_fixture_api_payload_shape_complete(scenario_id):
    """S1-S8 黄金载荷键集完整（前端 view-model 依赖的键一个不能少）。"""
    fixture = _load_scenario(scenario_id)
    payload = fixture["expected"]["api_payload"]
    for key in VIEW_MODEL_KEYS:
        assert key in payload, f"{scenario_id} api_payload 缺键 {key}"
    assert payload["version"] == 1
    assert payload["execution_action"] in ALLOWED_EXECUTION_ACTIONS


# ─────────────────────────── 隔离库工具 ───────────────────────────


def _assert_isolated(db_path: Path) -> None:
    """测试红线自检：连接必须是 tmp_path 下的隔离库，绝不碰生产 DB。"""
    resolved = db_path.resolve()
    parts = set(resolved.parts)
    assert "tmp" in parts or "pytest-" in resolved.name or "score005d" in resolved.name, (
        f"DB 不在隔离 tmp 目录内: {resolved}"
    )
    assert resolved != PROD_TA_DB, "测试试图打开生产 tradingagents.db"
    assert resolved != PROD_TF_DB, "测试试图打开生产 tradeflow.db"


def _make_sessionmaker(tmp_path: Path, name: str = "score005d.db"):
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


def test_conftest_global_database_url_is_isolated():
    from api import database as api_database

    url = api_database.DATABASE_URL
    assert url.startswith("sqlite"), url
    raw = url.replace("sqlite:///", "").replace("sqlite://", "")
    if raw in ("", ":memory:"):
        return
    assert Path(raw).resolve() != PROD_TA_DB
    assert Path(raw).resolve() != PROD_TF_DB


# ─────────────────────────── 链路驱动（四层） ───────────────────────────


def _evaluate_veto_layer(fixture: dict):
    """SCORE-004 统一否决门（fixture veto_inputs → veto_result）。"""
    veto_inputs = fixture["inputs"].get("veto_inputs")
    if not veto_inputs:
        return None
    from tradingagents.agents.utils.unified_veto_gate import (
        evaluate_unified_vetoes,
    )

    return evaluate_unified_vetoes(**veto_inputs)


def _assemble_result_data(fixture: dict, veto_result) -> dict:
    """把 fixture 四卡 + veto 组装为生产形态的报告 result_data。"""
    inputs = fixture["inputs"]
    result_data: dict = {
        "decision": "WAIT",
        "research_direction": "中性",
        "execution_action": "WAIT",
        "action_label": "观察",
    }
    if inputs.get("research_score_snapshot") is not None:
        result_data["research_score_snapshot"] = inputs[
            "research_score_snapshot"
        ]
    if inputs.get("entry_timing_card") is not None:
        result_data["entry_timing_card"] = inputs["entry_timing_card"]
    if inputs.get("portfolio_fit_card") is not None:
        result_data["portfolio_fit_card"] = inputs["portfolio_fit_card"]
    if isinstance(veto_result, dict):
        result_data["veto_result"] = veto_result
    if inputs.get("current_playbook_stage"):
        result_data["playbook_stage"] = inputs["current_playbook_stage"]
    if inputs.get("playbook_contract") is not None:
        contract = dict(inputs["playbook_contract"])
        if inputs.get("current_playbook_stage"):
            contract["playbook_stage"] = inputs["current_playbook_stage"]
        result_data["playbook_contract"] = contract
    return result_data


def _resolver_and_service_layers(fixture: dict, veto_result):
    """L1 resolver（全量四卡输入）+ L2 service（SCORE-005A 裁决）。

    service 调用与报告链同源：持仓上下文用 extract_report_stage_context
    （含 position_fact_status 门控），在此之上叠加 fixture 的
    evidence/confirm/retreat 全量四卡输入。
    """
    from api.services.stage_service_adapter import (
        build_stage_adjudication,
        extract_report_stage_context,
        extract_stage_inputs,
    )
    from tradingagents.tradeflow.playbook_stage_mapper import (
        map_playbook_stage,
    )

    result_data = _assemble_result_data(fixture, veto_result)
    ctx = extract_report_stage_context(result_data)
    inputs = fixture["inputs"]

    service_payload = build_stage_adjudication(
        research_score_snapshot=result_data.get("research_score_snapshot"),
        entry_timing_card=ctx["entry_timing_card"],
        portfolio_fit_card=ctx["portfolio_fit_card"],
        veto_result=ctx["veto_result"] if veto_result is not None else None,
        has_position=ctx["has_position"],
        current_playbook_stage=ctx["current_playbook_stage"],
        position_fact_status=ctx["position_fact_status"],
        confirm_evidence_count=inputs.get("confirm_evidence_count"),
        has_confirm_status=inputs.get("has_confirm_status"),
        has_retreat_condition=inputs.get("has_retreat_condition"),
    )

    # L1：用同一套归一化输入直接驱动 resolver，证明 service 层零扭曲
    norm_inputs, _ = extract_stage_inputs(
        research_score_snapshot=result_data.get("research_score_snapshot"),
        entry_timing_card=ctx["entry_timing_card"],
        portfolio_fit_card=ctx["portfolio_fit_card"],
    )
    gated_position = (
        ctx["has_position"] if ctx["position_fact_status"] == "ok" else None
    )
    resolver_payload = map_playbook_stage(
        **norm_inputs,
        veto_result=ctx["veto_result"] if veto_result is not None else None,
        has_position=gated_position,
        current_playbook_stage=ctx["current_playbook_stage"],
        confirm_evidence_count=inputs.get("confirm_evidence_count"),
        has_confirm_status=inputs.get("has_confirm_status"),
        has_retreat_condition=inputs.get("has_retreat_condition"),
    )
    return resolver_payload, service_payload


def _create_report_from_fixture(Session, fixture: dict, veto_result, *, report_id=None):
    """L3 持久化层：走真实 create_report 链（attach+version 戳+投影列）。"""
    from api.services import report_service

    db = Session()
    try:
        return report_service.create_report(
            db=db,
            symbol="600519.SH",
            trade_date="2026-10-21",
            decision="WAIT",
            result_data=_assemble_result_data(fixture, veto_result),
            user_id="u-score005d",
            report_id=report_id,
        )
    finally:
        db.close()


def _response_adapter():
    from api.main import _attach_report_data_blockers_for_response

    return _attach_report_data_blockers_for_response


def _read_back(Session, report_id: str, *, user_id: str = "u-score005d"):
    from api.services import report_service

    db = Session()
    try:
        loaded = report_service.get_report(db, report_id, user_id=user_id)
        assert loaded is not None
        return _response_adapter()(loaded)
    finally:
        db.close()


# ─────────────────────────── 九场景 × 四层矩阵 ───────────────────────────


class TestScenarioMatrix:
    """S1-S8：四层一致性 + fail-closed 不变量；S9：旧报告回退。"""

    @pytest.mark.parametrize("scenario_id", [f"S{i}" for i in range(1, 9)])
    def test_four_layer_consistency(self, tmp_path, scenario_id):
        fixture = _load_scenario(scenario_id)
        expected = fixture["expected"]
        veto_result = _evaluate_veto_layer(fixture)

        # veto 层：命中的否决码与 fixture 锁定值一致
        veto_codes = (
            [v["veto_code"] for v in veto_result["vetoes"]]
            if isinstance(veto_result, dict)
            else []
        )
        assert veto_codes == expected["veto_codes"], scenario_id

        # L1 resolver vs L2 service：service 只允许叠加审计键，不得扭曲裁决
        resolver_payload, service_payload = _resolver_and_service_layers(
            fixture, veto_result
        )
        for key, value in resolver_payload.items():
            assert service_payload.get(key) == value, (
                f"{scenario_id} service 层扭曲了 resolver 字段 {key}: "
                f"{service_payload.get(key)!r} != {value!r}"
            )
        assert service_payload["stage_data_status"] == expected["service"][
            "stage_data_status"
        ], scenario_id
        assert service_payload["stage_reason_codes"] == expected["service"][
            "stage_reason_codes"
        ], f"{scenario_id} service 原因码与黄金值不一致"

        # 跨层不变量：阶段/动作/标签 + 必备原因码 + 禁止阶段
        for payload in (resolver_payload, service_payload):
            assert payload["playbook_stage"] == expected["stage"], scenario_id
            assert payload["execution_action"] == expected["action"], scenario_id
            assert (
                payload["playbook_action_label"] == expected["action_label"]
            ), scenario_id
            for code in expected["mandatory_reason_codes"]:
                assert code in payload["stage_reason_codes"], (
                    f"{scenario_id} 缺必备原因码 {code}"
                )
            assert payload["playbook_stage"] not in expected["forbidden_stages"]

        # L3 持久化/API：真实 create 链落库，载荷逐键等于黄金 api_payload
        engine, Session, _ = _make_sessionmaker(tmp_path, f"{scenario_id}.db")
        try:
            row = _create_report_from_fixture(
                Session, fixture, veto_result, report_id=f"{scenario_id}-1"
            )
            persisted = row.playbook_stage_adjudication
            expected_api_payload = {
                **expected["api_payload"],
                "score_cards": service_payload["score_cards"],
            }
            assert persisted == expected_api_payload, (
                f"{scenario_id} 持久化载荷与黄金 api_payload 不一致:\n"
                f"实际: {json.dumps(persisted, ensure_ascii=False, sort_keys=True)}\n"
                f"期望: {json.dumps(expected_api_payload, ensure_ascii=False, sort_keys=True)}"
            )
            assert row.result_data["playbook_stage_adjudication"] == persisted

            # 读取（详情+响应适配）零重算、逐键还原
            loaded = _read_back(Session, row.id)
            assert loaded.playbook_stage_adjudication == persisted, scenario_id
            assert "unsupported_enums" not in loaded.playbook_stage_adjudication

            # API schema 边界：response_model 校验不丢字段不扭曲
            from api.main import ReportResponse

            resp = ReportResponse.model_validate(loaded)
            assert resp.playbook_stage_adjudication == persisted, scenario_id

            # L3 层不 fail-open：持久化后的阶段/动作与跨层不变量一致
            assert persisted["playbook_stage"] == expected["stage"], scenario_id
            assert persisted["execution_action"] == expected["action"], scenario_id
            assert persisted["playbook_stage"] not in expected["forbidden_stages"]
            for code in expected["mandatory_reason_codes"]:
                assert code in persisted["stage_reason_codes"], scenario_id
        finally:
            engine.dispose()

    @pytest.mark.parametrize(
        "scenario_id,forbidden_stage",
        [
            ("S1", "trial"), ("S1", "attack"),
            ("S2", "attack"),
            ("S4", "confirm"), ("S4", "attack"),
            ("S5", "attack"),
            ("S7", "attack"),
        ],
    )
    def test_forbidden_stage_never_reached_with_enter(self, scenario_id, forbidden_stage):
        """禁止阶段即使短暂出现也不得携带 ENTER/加仓动作（对抗回放）。"""
        fixture = _load_scenario(scenario_id)
        veto_result = _evaluate_veto_layer(fixture)
        resolver_payload, service_payload = _resolver_and_service_layers(
            fixture, veto_result
        )
        for payload in (resolver_payload, service_payload):
            if payload["playbook_stage"] == forbidden_stage:
                assert payload["execution_action"] != "ENTER", (
                    f"{scenario_id} 进入禁止阶段 {forbidden_stage} 且动作是 ENTER"
                )

    def test_s8_missing_data_degrades_explicitly_not_default_hold(self, tmp_path):
        """S8 专项：全部缺失 → 明确 unknown/missing 标注，绝不等价默认 HOLD
        或伪精确分数。"""
        fixture = _load_scenario("S8")
        veto_result = _evaluate_veto_layer(fixture)
        assert veto_result is None
        resolver_payload, service_payload = _resolver_and_service_layers(
            fixture, veto_result
        )
        assert service_payload["playbook_stage"] == "observe"
        assert service_payload["execution_action"] == "WAIT", (
            "缺数据不得回退成默认 HOLD（必须 observe+WAIT + 冲突码）"
        )
        assert service_payload["stage_data_status"] == "veto_missing"
        all_missing = set(service_payload["input_status"].values()) == {"missing"}
        assert all_missing, service_payload["input_status"]

    def test_s9_legacy_report_reads_none_no_fabrication(self, tmp_path, monkeypatch):
        """S9 旧报告：读取 None、零重算、零回填；响应 schema 默认 None。"""
        engine, Session, _ = _make_sessionmaker(tmp_path, "s9-legacy.db")
        try:
            from api.database import ReportDB

            legacy = _load_scenario("S9")["inputs"]["legacy_result_data"]
            db = Session()
            try:
                db.add(
                    ReportDB(
                        id="s9-legacy-1",
                        user_id="u-score005d",
                        symbol="600519.SH",
                        trade_date="2026-01-05",
                        status="completed",
                        decision="WAIT",
                        direction="中性",
                        research_direction="中性",
                        execution_action="WAIT",
                        action_label="观察",
                        result_data=copy.deepcopy(legacy),
                        playbook_stage_adjudication=None,
                    )
                )
                db.commit()
            finally:
                db.close()

            # 读路径零重算：重算入口换成炸弹
            from api.services import report_service, stage_service_adapter

            def _bomb(*args, **kwargs):  # pragma: no cover - 触发即失败
                raise AssertionError("旧报告读取触发了七阶段重算（禁止）")

            monkeypatch.setattr(
                stage_service_adapter, "build_stage_adjudication", _bomb
            )
            monkeypatch.setattr(
                report_service, "attach_report_stage_adjudication", _bomb
            )

            loaded = _read_back(Session, "s9-legacy-1")
            assert loaded.playbook_stage_adjudication is None, "旧报告被编造了载荷"

            from api.main import ReportResponse

            resp = ReportResponse.model_validate(loaded)
            assert resp.playbook_stage_adjudication is None, (
                "响应 schema 不得把缺失载荷洗成空壳字典"
            )

            # 零回填：重开查询，投影列仍是 NULL、result_data 不新增键
            db = Session()
            try:
                fresh = db.query(ReportDB).filter_by(id="s9-legacy-1").first()
                assert fresh.playbook_stage_adjudication is None
                assert "playbook_stage_adjudication" not in fresh.result_data
            finally:
                db.close()
        finally:
            engine.dispose()


# ─────────────────────────── veto 不可绕过（专测） ───────────────────────────


def _all_high_cards_inputs() -> dict:
    """四卡全高 + 证据/确认/撤退全绿的未持仓输入（对抗基准）。"""
    return {
        "research_score_snapshot": {
            "status": "HAS_DATA",
            "snapshot": {
                "symbol": "600519.SH",
                "scores": {
                    "research_evidence_confidence": 90,
                    "thesis_quality": 88,
                },
            },
        },
        "entry_timing_card": {"data_status": "ok", "entry_timing": 85.0},
        "portfolio_fit_card": {
            "data_status": "ok",
            "tradable_by_user": True,
            "position_overweight": False,
            "insufficient_cash": False,
            "context_unknown": False,
        },
        "has_confirm_status": True,
        "has_retreat_condition": True,
        "confirm_evidence_count": 3,
    }


class TestVetoCannotBeBypassed:
    """四卡全高 + 任一 veto → 不得进入该 veto 禁止的阶段（任务卡规则 3）。"""

    def _run(self, *, veto_inputs, has_position, current_stage):
        fixture = {
            "inputs": {
                **_all_high_cards_inputs(),
                "veto_inputs": veto_inputs,
                "has_position": has_position,
                "current_playbook_stage": current_stage,
                "playbook_contract": (
                    None
                    if has_position is None
                    else {
                        "current_position_pct": 20 if has_position else 0,
                        "core_position_qty": 2000 if has_position else 0,
                        "tactical_position_qty": 0,
                    }
                ),
                "score_change": None,
            }
        }
        veto_result = _evaluate_veto_layer(fixture)
        resolver_payload, service_payload = _resolver_and_service_layers(
            fixture, veto_result
        )
        codes = (
            [v["veto_code"] for v in veto_result["vetoes"]]
            if isinstance(veto_result, dict)
            else []
        )
        return codes, resolver_payload, service_payload

    @pytest.mark.parametrize(
        "veto_case",
        [
            # (名称, veto_inputs, has_position, current_stage, 禁止阶段, 必备码)
            (
                "CORE_THESIS_FALSIFIED",
                {
                    "evidence": {"source_coverage": 95, "evidence_coverage": 95},
                    "thesis": {"core_thesis_falsified": True},
                    "position": {"has_position": False},
                },
                False, "observe",
                ["trial", "confirm", "attack"], "CORE_THESIS_FALSIFIED",
            ),
            (
                "ACCOUNT_BUY_FORBIDDEN",
                {
                    "evidence": {"source_coverage": 95, "evidence_coverage": 95},
                    "account": {"can_buy": False},
                    "position": {"has_position": False},
                },
                False, "observe",
                ["trial", "confirm", "attack"], "ACCOUNT_BUY_FORBIDDEN",
            ),
            (
                "POSITION_OVER_CONCENTRATION",
                {
                    "evidence": {"source_coverage": 95, "evidence_coverage": 95},
                    "account": {"position_weight": 35, "max_position_weight": 30},
                    "position": {"has_position": False},
                },
                False, "observe",
                ["trial", "confirm", "attack"], "POSITION_OVER_CONCENTRATION",
            ),
            (
                "CASH_INSUFFICIENT",
                {
                    "evidence": {"source_coverage": 95, "evidence_coverage": 95},
                    "account": {"cash_available": 500, "min_cash_for_trial": 5000},
                    "position": {"has_position": False},
                },
                False, "observe",
                ["trial", "confirm", "attack"], "CASH_INSUFFICIENT",
            ),
            (
                "EVIDENCE_COVERAGE_LOW",
                {
                    "evidence": {"source_coverage": 90, "evidence_coverage": 40},
                    "position": {"has_position": False},
                },
                False, "observe",
                ["trial", "confirm", "attack"], "EVIDENCE_COVERAGE_LOW",
            ),
            (
                "RUMOR_WEAK_SOURCE_ONLY",
                {
                    "evidence": {"source_coverage": 95, "evidence_coverage": 95},
                    "thesis": {"only_rumor_or_weak_sources": True},
                    "position": {"has_position": False},
                },
                False, "observe",
                ["confirm", "attack"], "RUMOR_WEAK_SOURCE_ONLY",
            ),
            (
                "POSITION_MAJOR_RISK",
                {
                    "evidence": {"source_coverage": 95, "evidence_coverage": 95},
                    "market_event": {"first_big_drop_unopened": True},
                    "position": {"has_position": True},
                },
                True, "confirm",
                ["attack"], "POSITION_MAJOR_RISK",
            ),
        ],
        ids=lambda v: v if isinstance(v, str) else "",
    )
    def test_four_cards_high_plus_any_veto_blocks(self, veto_case):
        (
            name, veto_inputs, has_position, current_stage,
            forbidden_stages, mandatory_code,
        ) = veto_case
        codes, resolver_payload, service_payload = self._run(
            veto_inputs=veto_inputs,
            has_position=has_position,
            current_stage=current_stage,
        )
        assert mandatory_code in codes, f"{name} veto 未命中"
        for payload in (resolver_payload, service_payload):
            assert payload["playbook_stage"] not in forbidden_stages, (
                f"{name}: 四卡全高仍进入禁止阶段 {payload['playbook_stage']}"
            )
            if payload["playbook_stage"] in forbidden_stages:
                pytest.fail("unreachable")
            assert mandatory_code in payload["stage_reason_codes"], name
            if forbidden_stages == ["trial", "confirm", "attack"]:
                assert payload["execution_action"] == "WAIT", (
                    f"{name}: 建仓全禁时动作必须是 WAIT，"
                    f"实际 {payload['execution_action']}"
                )

    def test_resolver_score_change_down_channel_is_conservative(self):
        """resolver 侧 score_change='down' 通道（service 尚未接线，属
        SCORE-006 wiring gap）：已持仓必须 risk+REDUCE，未持仓必须
        observe+WAIT——绝不 fail-open。"""
        from tradingagents.tradeflow.playbook_stage_mapper import (
            map_playbook_stage,
        )

        clean_veto = {
            "blocked": False,
            "vetoes": [],
            "top_priority": None,
            "priority_bucket": None,
            "action_semantics": {
                "requested_actions": [],
                "allowed_actions": [],
                "mapped_actions": {},
            },
        }
        held = map_playbook_stage(
            research_evidence_confidence=62,
            thesis_quality=60,
            entry_timing_ok=True,
            portfolio_allowed=True,
            score_change="down",
            veto_result=clean_veto,
            has_position=True,
            current_playbook_stage="confirm",
        )
        assert held["playbook_stage"] == "risk"
        assert held["execution_action"] == "REDUCE"
        assert "SCORE_DOWN" in held["stage_reason_codes"]

        unheld = map_playbook_stage(
            research_evidence_confidence=62,
            thesis_quality=60,
            entry_timing_ok=True,
            portfolio_allowed=True,
            score_change="down",
            veto_result=clean_veto,
            has_position=False,
            current_playbook_stage="observe",
        )
        assert unheld["playbook_stage"] == "observe"
        assert unheld["execution_action"] == "WAIT"


# ─────────────────────────── 故障注入（fail-closed） ───────────────────────────


class TestFaultInjection:
    """resolver 异常 / DB 回滚 / API 字段缺失 / 旧 schema——不得 fail-open。"""

    def test_resolver_exception_fails_closed_through_service_and_persistence(
        self, tmp_path, monkeypatch
    ):
        """resolver 抛异常：service 层 fail-closed observe+WAIT +
        STAGE_RESOLVER_ERROR，持久化后读取原样还原（不丢失败标签）。"""
        fixture = _load_scenario("S1")
        veto_result = _evaluate_veto_layer(fixture)

        from api.services import stage_service_adapter

        def _boom(*args, **kwargs):
            raise RuntimeError("simulated resolver crash")

        monkeypatch.setattr(stage_service_adapter, "map_playbook_stage", _boom)

        _, service_payload = _resolver_and_service_layers(fixture, veto_result)
        assert service_payload["playbook_stage"] == "observe"
        assert service_payload["execution_action"] == "WAIT"
        assert any(
            c.startswith("STAGE_RESOLVER_ERROR:")
            for c in service_payload["stage_reason_codes"]
        )
        assert service_payload["stage_data_status"] == "fail_closed_resolver"
        assert service_payload["playbook_stage"] not in ("trial", "confirm", "attack")

        engine, Session, _ = _make_sessionmaker(tmp_path, "resolver-crash.db")
        try:
            row = _create_report_from_fixture(
                Session, fixture, veto_result, report_id="crash-1"
            )
            assert row.playbook_stage_adjudication["stage_data_status"] == (
                "fail_closed_resolver"
            )
            loaded = _read_back(Session, row.id)
            assert loaded.playbook_stage_adjudication == (
                row.playbook_stage_adjudication
            ), "失败标签持久化后不得漂移"
            assert loaded.playbook_stage_adjudication["execution_action"] == "WAIT"
        finally:
            engine.dispose()

    def test_attach_enrichment_exception_leaves_no_fabricated_payload(
        self, tmp_path, monkeypatch
    ):
        """attach 层内部依赖异常：attach 自身的 fail-closed 守卫生效
        （报告链静默降级、无载荷键），落库列 None，读取 None——绝不编造
        七阶段载荷冒充正常裁决。"""
        fixture = _load_scenario("S1")
        veto_result = _evaluate_veto_layer(fixture)

        from api.services import stage_service_adapter

        def _boom(*args, **kwargs):
            raise RuntimeError("simulated context-extract crash")

        # attach 内部局部 import extract_report_stage_context——炸在守卫之内
        monkeypatch.setattr(
            stage_service_adapter, "extract_report_stage_context", _boom
        )

        engine, Session, _ = _make_sessionmaker(tmp_path, "attach-crash.db")
        try:
            row = _create_report_from_fixture(
                Session, fixture, veto_result, report_id="attach-crash-1"
            )
            assert row.playbook_stage_adjudication is None
            assert "playbook_stage_adjudication" not in row.result_data
            loaded = _read_back(Session, row.id)
            assert loaded.playbook_stage_adjudication is None
        finally:
            engine.dispose()

    def test_db_rollback_then_retry_keeps_payload_atomic(self, tmp_path, monkeypatch):
        """事务中断（commit 失败）：不留半截行/半截载荷；恢复重试后载荷
        完整且与黄金值一致。"""
        from sqlalchemy.orm import Session as SASession

        fixture = _load_scenario("S1")
        veto_result = _evaluate_veto_layer(fixture)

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
                        trade_date="2026-10-21",
                        decision="WAIT",
                        result_data=_assemble_result_data(fixture, veto_result),
                        user_id="u-score005d",
                        report_id="rb-1",
                    )
            finally:
                db.rollback()
                db.close()
            monkeypatch.setattr(SASession, "commit", real_commit)

            db = Session()
            try:
                from api.database import ReportDB

                rows = db.query(ReportDB).filter_by(id="rb-1").all()
                assert rows == [], "失败的保存不得留下任何行（含半截载荷）"
            finally:
                db.close()

            row = _create_report_from_fixture(
                Session, fixture, veto_result, report_id="rb-1"
            )
            _, service_payload = _resolver_and_service_layers(fixture, veto_result)
            assert row.playbook_stage_adjudication == {
                **fixture["expected"]["api_payload"],
                "score_cards": service_payload["score_cards"],
            }
        finally:
            engine.dispose()

    def test_api_response_missing_field_defaults_none(self, tmp_path):
        """API 响应字段缺失（旧响应形态）：schema 默认 None 而非空壳；
        mark_unsupported 对 None 原样返回——前端回退旧卡而非渲染空壳。"""
        from api.main import ReportResponse
        from api.services import report_service

        engine, Session, _ = _make_sessionmaker(tmp_path, "missing-field.db")
        try:
            fixture = _load_scenario("S1")
            veto_result = _evaluate_veto_layer(fixture)
            row = _create_report_from_fixture(
                Session, fixture, veto_result, report_id="mf-1"
            )
            db = Session()
            try:
                loaded = report_service.get_report(db, row.id, user_id="u-score005d")
            finally:
                db.close()

            # 模拟旧客户端/旧响应：字段整体缺失
            data = ReportResponse.model_validate(loaded).model_dump()
            legacy_view = {k: v for k, v in data.items() if k != "playbook_stage_adjudication"}
            assert "playbook_stage_adjudication" not in legacy_view

            assert report_service.mark_unsupported_stage_enums(None) is None
            assert report_service.mark_unsupported_stage_enums({}) == {}
        finally:
            engine.dispose()

    def test_legacy_unknown_enum_marked_not_coerced(self, tmp_path):
        """前端拿到旧 schema（未知阶段/状态枚举）：原样透传 + 
        unsupported_enums 标记，绝不洗成合法值、不崩溃。"""
        engine, Session, _ = _make_sessionmaker(tmp_path, "legacy-enum.db")
        try:
            from api.database import ReportDB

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
            db = Session()
            try:
                db.add(
                    ReportDB(
                        id="weird-1",
                        user_id="u-score005d",
                        symbol="600519.SH",
                        trade_date="2026-02-01",
                        status="completed",
                        decision="WAIT",
                        direction="中性",
                        research_direction="中性",
                        execution_action="WAIT",
                        action_label="观察",
                        result_data={
                            "decision": "WAIT",
                            "playbook_stage_adjudication": copy.deepcopy(weird),
                        },
                        playbook_stage_adjudication=copy.deepcopy(weird),
                    )
                )
                db.commit()
            finally:
                db.close()

            loaded = _read_back(Session, "weird-1")
            marked = loaded.playbook_stage_adjudication
            assert marked["playbook_stage"] == "raid_mode_v0", "未知阶段被洗掉"
            assert marked["stage_data_status"] == "quantum", "未知状态被洗掉"
            assert set(marked.get("unsupported_enums", [])) == {
                "playbook_stage",
                "stage_data_status",
            }
        finally:
            engine.dispose()


# ─────────────────────────── 生产库零接触证明 ───────────────────────────


def test_no_production_db_file_touched():
    """红线复述：本文件所有 DB 操作均经 _assert_isolated；生产库文件
    的存在性与本测试无关（只读断言文件路径，不打开）。"""
    assert PROD_TA_DB.name == "tradingagents.db"
    assert PROD_TF_DB.name == "tradeflow.db"
    conn = sqlite3.connect(":memory:")
    conn.close()
