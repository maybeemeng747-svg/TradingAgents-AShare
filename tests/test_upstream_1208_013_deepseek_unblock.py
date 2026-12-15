# [UPSTREAM-1208-013] deepseek_unblock — tests
"""孟 2026-12-15 的决定：TradeFlow 深度分析不再默认拦截 DeepSeek。

Covers:
1. 默认放行——StrategyConfig、DEFAULT_STRATEGY_CONFIG、DeepTADispatcher、from_config，
   以及闸门的显式模型、默认模型两条路径。
2. 撤销授权后照旧拦——经 StrategyConfig 与直接构造 DeepTADispatcher 两条路径；
   屏蔽表为空时也拦（失败关闭）。
3. 显式屏蔽表里的其它模型照旧拦；授权开关只管 DeepSeek。
"""

from __future__ import annotations

from tradingagents.tradeflow.gated_deep_ta import (
    DeepTAStatus,
    DeepTADispatcher,
    check_deep_ta_gate,
)
from tradingagents.tradeflow.strategy_config import (
    DEFAULT_STRATEGY_CONFIG,
    StrategyConfig,
)


def _check(dispatcher: DeepTADispatcher, model: str):
    return check_deep_ta_gate(
        dispatcher=dispatcher,
        symbol="002138.SZ",
        need_deep_ta=True,
        observe_state="TRIGGERED",
        composite_score=90.0,
        completeness=0.95,
        position_context="holding",
        model=model,
    )


class TestDefaultAllowsDeepseek:
    def test_config_defaults(self):
        cfg = StrategyConfig()
        assert cfg.deep_ta_blocked_models == ()
        assert cfg.deep_ta_deepseek_authorized is True

    def test_module_level_default_config(self):
        assert DEFAULT_STRATEGY_CONFIG.deep_ta_blocked_models == ()
        assert DEFAULT_STRATEGY_CONFIG.deep_ta_deepseek_authorized is True

    def test_dispatcher_class_defaults(self):
        d = DeepTADispatcher()
        assert d.blocked_models == ()
        assert d.deepseek_authorized is True

    def test_from_config_defaults(self):
        d = DeepTADispatcher.from_config()
        assert d.blocked_models == ()
        assert d.deepseek_authorized is True

    def test_from_config_default_dispatches_deepseek_flash(self):
        # 两档预置都是 deepseek-flash，闸门对它放行。
        d = DeepTADispatcher.from_config(DEFAULT_STRATEGY_CONFIG)
        decision = _check(d, "deepseek-flash")
        assert decision.allowed is True
        assert decision.model == "deepseek-flash"
        assert decision.record.status == DeepTAStatus.PENDING

    def test_default_model_path(self):
        d = DeepTADispatcher.from_config(DEFAULT_STRATEGY_CONFIG)
        d.default_model = "deepseek-flash"
        decision = _check(d, "")
        assert decision.allowed is True
        assert decision.model == "deepseek-flash"

    def test_to_dict_reports_the_decision(self):
        d = DEFAULT_STRATEGY_CONFIG.to_dict()
        assert d["deep_ta_deepseek_authorized"] is True
        assert d["deep_ta_blocked_models"] == ()


class TestRevocationBlocksDeepseek:
    def test_revoke_via_strategy_config_fail_closed_on_empty_list(self):
        # 默认屏蔽表是空的：撤销授权后 from_config 必须把 deepseek 加回去。
        cfg = StrategyConfig(deep_ta_deepseek_authorized=False)
        d = DeepTADispatcher.from_config(cfg)
        assert d.deepseek_authorized is False
        assert "deepseek" in d.blocked_models
        decision = _check(d, "deepseek-flash")
        assert decision.allowed is False
        assert decision.record.status == DeepTAStatus.BLOCKED

    def test_revoke_reason_names_the_switch(self):
        cfg = StrategyConfig(deep_ta_deepseek_authorized=False)
        decision = _check(DeepTADispatcher.from_config(cfg), "deepseek-flash")
        assert "deep_ta_deepseek_authorized=False" in decision.reason

    def test_revoke_via_direct_construction_with_empty_list(self):
        # 不经 from_config：闸门自己看 dispatcher 上的开关，屏蔽表为空也拦。
        d = DeepTADispatcher(blocked_models=(), deepseek_authorized=False)
        decision = _check(d, "deepseek-flash")
        assert decision.allowed is False
        assert decision.record.status == DeepTAStatus.BLOCKED

    def test_revoke_via_direct_construction_ignores_model_case(self):
        # 直接构造时屏蔽表是空的，这一条只能靠开关那一行拦：大小写不能绕过。
        d = DeepTADispatcher(blocked_models=(), deepseek_authorized=False)
        decision = _check(d, "DeepSeek-Flash")
        assert decision.allowed is False

    def test_revoke_via_direct_construction_on_default_model_path(self):
        d = DeepTADispatcher(default_model="deepseek-flash", deepseek_authorized=False)
        decision = _check(d, "")
        assert decision.allowed is False

    def test_revoke_does_not_mutate_the_declared_config(self):
        cfg = StrategyConfig(
            deep_ta_blocked_models=("doubao",),
            deep_ta_deepseek_authorized=False,
        )
        d = DeepTADispatcher.from_config(cfg)
        assert d.blocked_models == ("doubao", "deepseek")
        assert cfg.deep_ta_blocked_models == ("doubao",)


class TestOtherBlockedModelsUnaffected:
    def test_listed_model_still_blocked_under_default_config(self):
        cfg = StrategyConfig(deep_ta_blocked_models=("doubao",))
        decision = _check(DeepTADispatcher.from_config(cfg), "doubao-pro")
        assert decision.allowed is False
        assert "doubao" in decision.reason.lower()

    def test_listed_model_blocked_while_deepseek_is_revoked(self):
        cfg = StrategyConfig(
            deep_ta_blocked_models=("doubao",),
            deep_ta_deepseek_authorized=False,
        )
        d = DeepTADispatcher.from_config(cfg)
        assert _check(d, "doubao-pro").allowed is False
        assert _check(d, "deepseek-flash").allowed is False
        assert _check(d, "glm-4-flash").allowed is True

    def test_switch_does_not_govern_other_models(self):
        d = DeepTADispatcher(deepseek_authorized=False)
        assert _check(d, "glm-4-flash").allowed is True

    def test_direct_construction_keeps_the_explicit_list(self):
        decision = _check(DeepTADispatcher(blocked_models=("doubao",)), "doubao-pro")
        assert decision.allowed is False
