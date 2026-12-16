"""DECISION-002: Historical report replay tests.

Replays 5 frozen delta_log samples through _extract_decision_semantics and
asserts the expected research_direction / execution_action / action_label.

[UPSTREAM-1215-005] decision_replay_frozen_fixtures: the samples are copies kept in
tests/fixtures/decision_replay/. They used to be read from the runtime
tradingagents/portfolio/analysis/delta_log/ directory, which every real analysis
overwrites and which a test run wrote into on 2026-12-07, so the expectations
drifted with whatever happened to be on disk.

Where the frozen copies come from (copied on 2026-12-17):
  - 002709.SZ, 300750.SZ, 002138.SZ: risk-manager conclusions written on
    2026-05-16, 2026-05-14 and 2026-05-20.
  - 603256.SH: the conclusion written on 2026-08-13. It replaced an older report
    whose trigger price was 180.0; the expectation below follows the frozen text.
  - 600584.SH: not a real report. It is a 141-character test text that a test run
    wrote into the runtime directory on 2026-12-07; its first line is word for word
    the fake model output in tests/test_g008_valuation_sanity.py, followed by the
    execution-QC block the system appends. What the file held before that is not on
    record: the directory is git-ignored, so the repository keeps no older copy. The
    frozen text still pins the "no VERDICT label" path.

Rules:
  - No LLM calls
  - No prompt modifications
  - No production DB writes
"""

import json
import re
from pathlib import Path

import pytest

from tradingagents.graph.signal_processing import _extract_decision_semantics

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "decision_replay"

SAMPLE_FILES = [
    "002709.SZ.json",
    "300750.SZ.json",
    "603256.SH.json",
    "002138.SZ.json",
    "600584.SH.json",
]


def _load_sample(filename: str) -> dict:
    with open(FIXTURE_DIR / filename, encoding="utf-8") as f:
        return json.load(f)


def _extract_trigger_price(conclusion: str) -> float | None:
    m = re.search(r"触发价[：:]\s*([\d.]+)", conclusion)
    if m:
        val = m.group(1)
        return float(val)
    return None


def _detect_has_position(conclusion: str) -> bool | None:
    if "[C-001]" in conclusion and "未持仓" in conclusion:
        return False
    if "未持仓" in conclusion:
        return False
    if "已持仓" in conclusion or "当前持仓" in conclusion:
        return True
    return None


class TestFrozenFixtures:
    """[UPSTREAM-1215-005] decision_replay_frozen_fixtures"""

    def test_all_five_samples_are_frozen_and_loadable(self):
        assert sorted(path.name for path in FIXTURE_DIR.glob("*.json")) == sorted(SAMPLE_FILES)
        for filename in SAMPLE_FILES:
            sample = _load_sample(filename)
            assert sample["stock_code"] == filename.removesuffix(".json")
            assert isinstance(sample["conclusion"], str) and sample["conclusion"]
            assert sample["data_sources"] == ["risk_manager"]


class TestReplay002709:
    """002709.SZ - 偏多方向，短线超跌反弹，未持仓，C-001 等待触发。"""

    def test_semantics(self):
        sample = _load_sample("002709.SZ.json")
        conclusion = sample["conclusion"]
        has_position = _detect_has_position(conclusion)
        trigger_price = _extract_trigger_price(conclusion)

        assert has_position is False
        assert trigger_price == pytest.approx(60.0)

        result = _extract_decision_semantics(
            conclusion,
            has_position=has_position,
            trigger_price=trigger_price,
        )

        assert result.research_direction == "偏多"
        assert result.execution_action == "WAIT"
        assert result.action_label == "等待触发"
        assert result.decision == "HOLD"


class TestReplay300750:
    """300750.SZ - 偏多方向，有条件买入，未持仓，C-001 等待触发。"""

    def test_semantics(self):
        sample = _load_sample("300750.SZ.json")
        conclusion = sample["conclusion"]
        has_position = _detect_has_position(conclusion)
        trigger_price = _extract_trigger_price(conclusion)

        assert has_position is False
        assert trigger_price == pytest.approx(430.0)

        result = _extract_decision_semantics(
            conclusion,
            has_position=has_position,
            trigger_price=trigger_price,
        )

        assert result.research_direction == "偏多"
        assert result.execution_action == "WAIT"
        assert result.action_label == "等待触发"
        assert result.decision == "HOLD"


class TestReplay603256:
    """603256.SH - 偏空方向，绝对禁止建仓，未持仓，C-001 等待触发。"""

    def test_semantics(self):
        sample = _load_sample("603256.SH.json")
        conclusion = sample["conclusion"]
        has_position = _detect_has_position(conclusion)
        trigger_price = _extract_trigger_price(conclusion)

        assert has_position is False
        # The frozen report (2026-08-13) names 163.61; the older one it replaced named 180.0.
        assert trigger_price == pytest.approx(163.61)

        result = _extract_decision_semantics(
            conclusion,
            has_position=has_position,
            trigger_price=trigger_price,
        )

        assert result.research_direction == "偏空"
        assert result.execution_action == "WAIT"
        assert result.action_label == "回避"
        assert result.decision == "HOLD"


class TestReplay002138:
    """002138.SZ - 偏空方向，盈利恶化回避，未持仓，C-001 等待触发。"""

    def test_semantics(self):
        sample = _load_sample("002138.SZ.json")
        conclusion = sample["conclusion"]
        has_position = _detect_has_position(conclusion)
        trigger_price = _extract_trigger_price(conclusion)

        assert has_position is False
        assert trigger_price == pytest.approx(41.0)

        result = _extract_decision_semantics(
            conclusion,
            has_position=has_position,
            trigger_price=trigger_price,
        )

        assert result.research_direction == "偏空"
        assert result.execution_action == "WAIT"
        assert result.action_label == "回避"
        assert result.decision == "HOLD"


class TestReplay600584:
    """600584.SH - 无 VERDICT 标签的短文本（不是真实报告，见模块 docstring），中性观望。"""

    def test_semantics(self):
        sample = _load_sample("600584.SH.json")
        conclusion = sample["conclusion"]
        has_position = _detect_has_position(conclusion)
        trigger_price = _extract_trigger_price(conclusion)

        assert has_position is None
        assert trigger_price is None

        result = _extract_decision_semantics(
            conclusion,
            has_position=has_position,
            trigger_price=trigger_price,
        )

        assert result.research_direction == "中性"
        assert result.execution_action == "WAIT"
        assert result.action_label == "观望"
        assert result.decision == "HOLD"
