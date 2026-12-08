"""SCORE-006 isolated integration cases. No real snapshots or databases."""

import hashlib
import hmac
import json
from datetime import datetime

import pytest

from api.services.report_service import (
    attach_report_research_score_snapshot,
    attach_report_stage_adjudication,
)
from api.services.tradeflow_service import _enrich_candidate_with_stage_adjudication
from tests.research_score_snapshot_fixtures import _base_snapshot
from tradingagents.agents.utils.unified_veto_gate import evaluate_unified_vetoes
from tradingagents.dataflows import research_score_snapshot as reader


KEY = b"fixture-only-research-score-key-000"
SYMBOL = "605589.SH"
FIRST = "605589.SH.20260713.v01"
SECOND = "605589.SH.20260714.v02"


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _hash(value):
    return "sha256:" + hashlib.sha256(value).hexdigest()


def _publish(root, day, snapshot_id, score, previous=None):
    data = _base_snapshot(as_of=day, snapshot_id=snapshot_id, rec=score, tqual=88)
    for ref in data["evidence_refs"]:
        ref.pop("source_entity", None)
        ref.pop("dimension_tags", None)
    data.update(
        schema_version="1.2.0", contract_version="1.0.0", snapshot_status="PUBLISHED",
        consumable=True, signature_algorithm="HMAC-SHA256", key_id="local-hmac-v1",
        approval_receipt={"approval_id": "fixture", "approved_by": "fixture",
                          "approved_at": f"{day}T21:00:00+08:00"},
        score_change={"previous_snapshot_id": previous, "previous": {}, "current": {},
                      "reasons": ["fixture research evidence update"] if previous else []},
    )
    data["approval_receipt"]["approved_snapshot_sha256"] = _hash(_canonical(data))
    data["signature"] = "hmac-sha256:" + hmac.new(KEY, _canonical(data), "sha256").hexdigest()
    path = root / "research_score_snapshots" / SYMBOL / f"{day}--{snapshot_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = _canonical(data)
    path.write_bytes(raw)
    path.with_suffix(".json.hmac").write_bytes(_canonical({
        "payload_sha256": _hash(raw),
        "signature_algorithm": data["signature_algorithm"],
        "key_id": data["key_id"],
        "signature": data["signature"],
    }))
    return path


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("ZCODE_SNAPSHOT_HMAC_KEY", KEY.decode())
    monkeypatch.setenv("ZCODE_SNAPSHOT_HMAC_KEY_ID", "local-hmac-v1")
    monkeypatch.delenv("ZCODE_SNAPSHOT_HMAC_KEYRING", raising=False)
    monkeypatch.setattr(reader, "default_knowledge_root", lambda: str(tmp_path))
    _publish(tmp_path, "2026-07-13", FIRST, 94)
    newest = _publish(tmp_path, "2026-07-14", SECOND, 82, previous=FIRST)
    return tmp_path, newest


def _query(root, time="2026-07-15T15:00:00+08:00"):
    return reader.query_research_score_snapshot(
        str(root), symbol=SYMBOL, analysis_time=datetime.fromisoformat(time),
    )


def _stage_input():
    return {
        "entry_timing_card": {"entry_timing": 92, "data_status": "ok"},
        "portfolio_fit_card": {
            "portfolio_fit": 91, "data_status": "ok", "context_unknown": False,
            "tradable_by_user": True, "position_overweight": False, "insufficient_cash": False,
        },
        "playbook_contract": {"current_position_pct": 4},
        "playbook_stage": "confirm",
        "veto_result": evaluate_unified_vetoes(),
        "confirm_evidence_count": 2,
        "has_confirm_status": True,
        "has_retreat_condition": True,
        "execution_action": "WAIT",
    }


def test_real_contract_shape_and_point_in_time_delta_through_report_attach(store):
    root, _ = store
    assert _query(root, "2026-07-14T15:00:00+08:00").snapshot_id == FIRST
    data = attach_report_research_score_snapshot(_stage_input(), "605589", "2026-07-15")
    summary = data["research_score_snapshot"]["snapshot"]["score_change_summary"]
    assert summary["previous_snapshot_id"] == FIRST
    assert summary["delta"] == {"research_evidence_confidence": -12, "thesis_quality": 0}
    assert summary["direction"] == "down"
    assert summary["reasons"]
    assert "execution_action" not in data["research_score_snapshot"]["snapshot"]
    enriched = attach_report_stage_adjudication(data)
    stage = enriched["playbook_stage_adjudication"]
    assert (stage["playbook_stage"], stage["execution_action"]) == ("risk", "REDUCE")
    assert "SCORE_DOWN" in stage["stage_reason_codes"]
    assert enriched["execution_action"] == "WAIT"
    assert stage["score_cards"] == {
        "research_evidence_confidence": 82, "thesis_quality": 88,
        "entry_timing": 92, "portfolio_fit": 91,
    }
    data["entry_timing_card"] = {"entry_timing": 23, "data_status": "ok"}
    updated = attach_report_stage_adjudication(data)["playbook_stage_adjudication"]
    assert updated["research_score_change"] == summary
    assert updated["score_cards"] == {**stage["score_cards"], "entry_timing": 23}


@pytest.mark.parametrize(("value", "expected_code"), [
    (None, "CONFIRM_STATUS_UNKNOWN"), ("true", "CONFIRM_STATUS_INVALID"),
    (False, "CONFIRM_STATUS_LOST"),
])
def test_report_confirmation_facts_are_three_state(store, value, expected_code):
    data = _stage_input()
    data["playbook_stage"] = "attack"
    data = attach_report_research_score_snapshot(data, SYMBOL, "2026-07-14")
    plan = {
        "has_confirm_status": value,
        "has_retreat_condition": True,
        "confirm_evidence_count": 2,
    }
    stage = attach_report_stage_adjudication(data, playbook_contract=plan)[
        "playbook_stage_adjudication"
    ]
    assert expected_code in stage["stage_reason_codes"]


def test_candidate_does_not_trust_loose_confirmation_fields(store):
    data = _stage_input()
    data["has_retreat_condition"] = "false"
    data = attach_report_research_score_snapshot(data, SYMBOL, "2026-07-14")
    stage = _enrich_candidate_with_stage_adjudication(data)["playbook_stage_adjudication"]
    assert "RETREAT_CONDITION_INVALID" not in stage["stage_reason_codes"]
    assert stage["execution_action"] == "WAIT"
    assert stage["input_status"]["position"] == "unknown"


def test_report_plan_serializes_zero_and_false_without_coercion():
    from api.services.report_service import attach_report_playbook_contract

    plan = {
        "confirm_evidence_count": 0,
        "has_confirm_status": False,
        "has_retreat_condition": "true",
    }
    stored = attach_report_playbook_contract({}, playbook_contract=plan)["playbook_contract"]
    assert stored["confirm_evidence_count"] == 0
    assert stored["has_confirm_status"] is False
    assert stored["has_retreat_condition"] is None


def test_normal_report_contract_round_trips_confirmation_facts(store, monkeypatch):
    from api.services import stage_service_adapter
    from api.services.report_service import attach_report_playbook_contract

    root, _ = store
    data = attach_report_research_score_snapshot(_stage_input(), SYMBOL, "2026-07-14")
    data = attach_report_playbook_contract(
        data,
        playbook_contract={
            "current_position_pct": 0,
            "confirm_evidence_count": 0,
            "has_confirm_status": False,
            "has_retreat_condition": False,
        },
    )
    data.pop("confirm_evidence_count", None)
    data.pop("has_confirm_status", None)
    data.pop("has_retreat_condition", None)

    captured = {}
    original = stage_service_adapter.build_stage_adjudication

    def capture(**kwargs):
        captured.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(stage_service_adapter, "build_stage_adjudication", capture)
    attach_report_stage_adjudication(data)

    assert captured["confirm_evidence_count"] == 0
    assert captured["has_confirm_status"] is False
    assert captured["has_retreat_condition"] is False


@pytest.mark.parametrize(
    ("confirmation_context", "expected"),
    [
        ({}, (None, None, None)),
        ({"confirm_evidence_count": 0, "has_confirm_status": False, "has_retreat_condition": False},
         (0, False, False)),
        ({"confirm_evidence_count": 2, "has_confirm_status": "false", "has_retreat_condition": True},
         (2, "false", True)),
    ],
)
def test_candidate_confirmation_context_round_trips_three_state_values(
    store, confirmation_context, expected, monkeypatch
):
    from api.services import stage_service_adapter

    data = _stage_input()
    data["evidence"] = {"confirmation_context": confirmation_context}
    captured = {}
    original = stage_service_adapter.build_stage_adjudication

    def capture(**kwargs):
        captured.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(stage_service_adapter, "build_stage_adjudication", capture)
    _enrich_candidate_with_stage_adjudication(data)
    assert (
        captured.get("confirm_evidence_count"),
        captured.get("has_confirm_status"),
        captured.get("has_retreat_condition"),
    ) == expected


def test_candidate_without_confirmation_producer_stays_unknown(store, monkeypatch):
    from api.services import stage_service_adapter

    captured = {}
    original = stage_service_adapter.build_stage_adjudication

    def capture(**kwargs):
        captured.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(stage_service_adapter, "build_stage_adjudication", capture)
    _enrich_candidate_with_stage_adjudication(_stage_input())
    assert captured.get("confirm_evidence_count") is None
    assert captured.get("has_confirm_status") is None
    assert captured.get("has_retreat_condition") is None


@pytest.mark.parametrize("fault", ["key", "bytes", "sidecar", "revoked", "revocation_file"])
def test_formal_store_fails_closed_without_falling_back(store, monkeypatch, fault):
    root, path = store
    if fault == "key":
        monkeypatch.delenv("ZCODE_SNAPSHOT_HMAC_KEY")
    elif fault == "bytes":
        path.write_bytes(path.read_bytes().replace(b'"thesis_quality":88', b'"thesis_quality":99'))
    elif fault == "sidecar":
        path.with_suffix(".json.hmac").unlink()
    else:
        directory = root / "research_score_snapshots" / "revocations"
        if fault == "revocation_file":
            directory.touch()
        else:
            directory.mkdir()
            (directory / "revoked.json").write_text(json.dumps({
                "revoke_id": "test", "target_snapshot_id": SECOND, "target_path": path.name,
                "reason": "fixture revocation", "revoked_by": "fixture",
                "revoked_at": "2026-07-15T09:00:00+08:00",
            }))
    result = _query(root)
    assert result.status == "FAILED"
    assert result.snapshot is None
    assert result.verified_score_delta is None


def test_old_projection_fallback_does_not_mark_mapped_column_dirty():
    from sqlalchemy import inspect
    from sqlalchemy.orm.attributes import set_committed_value

    from api.database import ReportDB
    from api.services.report_service import attach_persisted_stage_for_response

    original = {"playbook_stage": "confirm", "execution_action": "HOLD"}
    row = ReportDB()
    set_committed_value(row, "playbook_stage_adjudication", None)
    attach_persisted_stage_for_response(row, {"playbook_stage_adjudication": original})
    assert row.playbook_stage_adjudication == original
    assert not inspect(row).attrs.playbook_stage_adjudication.history.has_changes()


def test_unknown_account_hides_nominal_partial_score():
    data = _stage_input()
    data["portfolio_fit_card"]["context_unknown"] = True
    stage = attach_report_stage_adjudication(data)["playbook_stage_adjudication"]
    assert stage["score_cards"]["portfolio_fit"] is None
    assert stage["input_status"]["portfolio_fit_card"] == "unknown"


def test_formal_symlink_does_not_fall_back(store, tmp_path):
    root, path = store
    real = tmp_path / "outside.json"
    path.rename(real)
    path.symlink_to(real)
    result = _query(root)
    assert result.status == "FAILED"
    assert result.degradation_reasons == ["FORMAL_PATH_UNSAFE"]


def test_formal_store_enumeration_failure_fails_closed(store, monkeypatch):
    root, _ = store

    def _deny(*args, **kwargs):
        raise PermissionError("fixture permission denied")

    monkeypatch.setattr(reader, "_candidate_snapshot_files", _deny)
    result = _query(root)
    assert result.status == "FAILED"
    assert result.degradation_reasons == ["FORMAL_STORE_ENUMERATION_FAILED"]


def test_tampered_future_formal_does_not_fall_back(store):
    root, path = store
    data = json.loads(path.read_bytes())
    data["as_of"] = "2026-07-16"
    path.write_bytes(_canonical(data))
    result = _query(root, "2026-07-15T15:00:00+08:00")
    assert result.status == "FAILED"
    assert result.snapshot is None


# [SCORE-006-R1 P2-2] 契约钉死：列表路径不产出七阶段裁决，详情路径才产出。
# 背景：列表项没有研究快照也没有 evidence，若列表也注入裁决，前端抽屉在
# 详情返回前/详情失败时用列表载荷渲染面板，会把从未查询过的研究卡显示成
# “缺数据”。因此 get_candidates 不得调用 build_stage_adjudication；
# get_candidate_detail（注入研究快照后）才产出裁决。
# 时钟确定性：种子候选行带固定 trade_date，列表/详情路径的快照查询按
# _resolve_candidate_analysis_time 从该日期推导 analysis_time，不读真实时钟。
def test_candidates_list_builds_no_stage_adjudication_but_detail_does(
    tmp_path, monkeypatch
):
    from api.services import stage_service_adapter
    from api.services.tradeflow_service import (
        get_candidate_detail,
        get_candidates,
    )
    from tradingagents.tradeflow.candidate_engine import init_db, save_candidate
    from tradingagents.tradeflow.schemas import Candidate

    db_path = str(tmp_path / "tf_list_vs_detail_adjudication.db")
    init_db(db_path)
    save_candidate(
        Candidate(
            symbol="002353.SZ",
            name="杰瑞股份",
            strategy_tags=["VCP"],
            primary_strategy="VCP",
            score=55.0,
            trigger_price=36.77,
            invalid_price=34.5,
            need_deep_ta=True,
            trade_date="2026-06-02",
            tier="A",
            composite_score=60.0,
        ),
        db_path,
    )

    calls = []
    sentinel = {
        "playbook_stage": "observe",
        "execution_action": "WAIT",
        "stage_reason_codes": ["SPY_FIXTURE_ONLY"],
        "input_status": {"research_card": "missing"},
    }

    def counting_adjudication(**kwargs):
        calls.append(kwargs)
        return dict(sentinel)

    monkeypatch.setattr(
        stage_service_adapter, "build_stage_adjudication", counting_adjudication
    )

    listing = get_candidates("2026-06-02", tf_db_path=db_path)
    assert listing["status"] == "ok"
    assert listing["candidates"], "fixture must seed at least one candidate row"
    # 列表路径：spy 计数为 0，且没有任何候选项带非空裁决。
    assert calls == []
    for item in listing["candidates"]:
        assert not item.get("playbook_stage_adjudication")

    # 详情路径（同一行）：spy 被调用，且裁决载荷来自 spy 返回值。
    detail = get_candidate_detail("002353.SZ", "2026-06-02", tf_db_path=db_path)
    assert detail["status"] == "ok"
    assert len(calls) >= 1
    adjudication = detail["candidate"].get("playbook_stage_adjudication")
    assert isinstance(adjudication, dict)
    assert adjudication == sentinel


def test_verified_delta_survives_empty_publisher_annotation(store):
    root, path = store
    data = json.loads(path.read_bytes())
    receipt = dict(data["approval_receipt"])
    receipt.pop("approved_snapshot_sha256", None)
    data["approval_receipt"] = receipt
    data["score_change"] = {"previous_snapshot_id": FIRST}
    data.pop("signature", None)
    data["approval_receipt"]["approved_snapshot_sha256"] = _hash(_canonical(data))
    data["signature"] = "hmac-sha256:" + hmac.new(
        KEY, _canonical({k: v for k, v in data.items() if k != "signature"}), "sha256"
    ).hexdigest()
    raw = _canonical(data)
    path.write_bytes(raw)
    path.with_suffix(".json.hmac").write_bytes(_canonical({
        "payload_sha256": _hash(raw),
        "signature_algorithm": data["signature_algorithm"],
        "key_id": data["key_id"],
        "signature": data["signature"],
    }))

    result = _query(root)
    api = reader.snapshot_to_api_dict(result)
    summary = api["snapshot"]["score_change_summary"]
    assert summary["delta"] == {"research_evidence_confidence": -12, "thesis_quality": 0}
    assert summary["direction"] == "down"
