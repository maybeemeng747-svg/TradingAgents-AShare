import asyncio
import time
import json
import logging
import re
from datetime import datetime, timezone
from tradingagents.dataflows.config import get_config
from tradingagents.prompts import get_prompt
from tradingagents.agents.utils.agent_states import current_tracker_var
from tradingagents.agents.utils.context_utils import (
    build_market_context,
    build_agent_context_view,
    extract_price_snapshot,
    is_daily_bar_final,
)
from tradingagents.agents.utils.agent_utils import get_realtime_quotes
from tradingagents.agents.utils.trade_setup import (
    build_trade_quality_check,
    format_trade_quality_check,
    TRUNCATED_PLAN_BLOCKER,
)
from tradingagents.agents.utils.debate_utils import (
    extract_risk_judge_result,
    format_claim_subset_for_prompt,
    format_claims_for_prompt,
    safe_int,
)
from tradingagents.agents.utils.delta_check import check_delta, save_conclusion, format_delta_warning
from tradingagents.agents.utils.event_risk_gate import (
    check_event_risk,  # [C-007-R1] 仍保留以支持直接调用
    check_event_risk_from_state,  # [C-007-R1] 从 state 自动填充风险参数
    format_event_risk_warning,
    extract_event_risk_inputs,
)
from tradingagents.agents.utils.financial_validator import check_financial_anomalies, format_financial_anomaly_warning
from tradingagents.agents.utils.fundamental_integrity import (  # [FUND-004] fundamental_semantic_gate
    evaluate_fundamental_integrity,
    extract_financial_anomaly_inputs,
    format_fundamental_integrity_block,
)
from tradingagents.agents.utils.readiness_score import (
    calculate_data_completeness,
    calculate_source_coverage,
    calculate_evidence_coverage,
    EvidenceStatus,
    assess_confidence,
    generate_readiness_score,
    format_readiness_score,
    get_position_status,
    get_strong_action_gate,
    calculate_risk_level,
    calculate_buy_level,
    calculate_opportunity_score,
    format_execution_block,
    sanitize_forbidden_strong_actions,
    infer_evidence_statuses,
    extract_execution_signals,
    build_fund_flow_provenance,
    ConfidenceLevel,
    validate_stock_name,
    check_valuation_mismatch,
    _sanitize_short_selling_text,
    # [C-003-R1] streaming short-selling sanitizer
    ShortSellingStreamFilter,
)


def _format_visible_execution_summary(
    *,
    trade_quality_check: dict,
    gate: dict,
    position_status: str,
    buy_level: int,
    risk_level: int,
) -> str:
    """Keep the authoritative action visible while detailed audit stays folded."""
    failures = set(gate.get("failures") or [])
    buy_only_failures = {
        "event_risk_block_open",
        "fundamental_semantic_gate",
        "估值基准价不可用(valuation_price_unavailable)",
    }
    entry_veto_only = bool(failures) and failures <= buy_only_failures
    quality_blockers = list(trade_quality_check.get("do_not_trade_if") or [])
    # [UPSTREAM-1215-002] truncated_plan_downgrade: a truncated plan never yields an
    # actionable action — it outranks entry readiness and Risk Level 4's immediate exit.
    plan_truncated = TRUNCATED_PLAN_BLOCKER in quality_blockers
    # Risk Level 4 means the exit condition has already fired. Ignore only
    # blockers proven to concern a future entry; generic confirmed execution
    # failures (account frozen, order channel unavailable, lock-up period, etc.)
    # must remain fail-closed.
    entry_only_blocker = re.compile(
        r"(?:禁止|不得|不能|不可|暂不|不要|不建议|不允许|无法自动验证)"
        r".{0,16}(?:买入|购入|建仓|入场|开仓|加仓|补仓|增持|做多|"
        r"追高|追涨|融资|杠杆)"
        r"|(?:不融资|不加杠杆|不追高|做多方案|入场方案|新增仓位)"
    )
    exit_side_blocker = re.compile(
        r"(?:禁止|不得|不能|不可|暂不|不要|不建议|不允许)"
        r".{0,16}(?:卖出|减仓|清仓|止损|退出|止盈)"
        r"|(?:禁止卖出|不得减仓|不能清仓|暂不止损)"
    )
    user_constraints = [
        str(item) for item in (trade_quality_check.get("user_constraints") or [])
    ]
    exit_constraint_active = any(
        exit_side_blocker.search(item) for item in user_constraints
    )

    def is_entry_only_blocker(blocker: object) -> bool:
        text = str(blocker)
        if exit_side_blocker.search(text):
            return False
        prefix = "交易计划违反用户硬约束："
        if text.startswith(prefix):
            constraints = [
                item.strip()
                for item in re.split(r"[；;、，,]", text[len(prefix):])
                if item.strip()
            ]
            return bool(constraints) and all(
                entry_only_blocker.search(item) for item in constraints
            )
        return bool(entry_only_blocker.search(text))

    level_four_ignored_blockers = {
        "无法从报告中解析出明确止损价",
        "止损价必须低于入场触发价",
        "止损价必须为正数",
    }
    level_four_blockers = [
        blocker
        for blocker in quality_blockers
        if str(blocker).strip().rstrip("。") not in level_four_ignored_blockers
        and not is_entry_only_blocker(blocker)
    ]
    if plan_truncated:
        action = "WAIT/等待人工复核"
    elif position_status == "no_position":
        entry_ready = (
            gate.get("passed", True)
            and buy_level >= 2
            and risk_level == 0
            and trade_quality_check.get("execution_mode") == "条件触发"
            and trade_quality_check.get("action") == "等待触发"
            and trade_quality_check.get("entry_intent") is True
            and trade_quality_check.get("conditional_entry_intent") is True
            and (
                trade_quality_check.get("trigger_price") is not None
                or bool(trade_quality_check.get("entry_range"))
            )
            and trade_quality_check.get("stop_loss_price") is not None
            and not trade_quality_check.get("do_not_trade_if")
        )
        action = "ENTER/条件入场" if entry_ready else "WAIT/观察"
    elif position_status == "unknown":
        action = "WAIT/观察（持仓状态待确认）"
    elif not gate.get("passed", True) and not (
        entry_veto_only and risk_level >= 2
    ):
        action = "WAIT/等待人工复核"
    elif exit_constraint_active and risk_level >= 2:
        action = "WAIT/等待人工复核"
    elif risk_level >= 4 and not level_four_blockers:
        action = "立即清仓"
    elif quality_blockers and (
        risk_level < 2
        or any(not is_entry_only_blocker(blocker) for blocker in quality_blockers)
    ):
        action = "WAIT/等待人工复核"
    elif risk_level == 3:
        action = "触发止损"
    elif risk_level == 2:
        action = "条件减仓"
    elif trade_quality_check.get("exit_intent"):
        # An exit recommendation without independently confirmed sell-side risk
        # is a conflict, not a HOLD. Keep it fail-closed for human review.
        action = "WAIT/等待人工复核"
    else:
        action = (
            "WAIT/等待人工复核"
            if trade_quality_check.get("do_not_trade_if")
            else "HOLD/持有"
        )
    gate_status = "通过" if gate.get("passed", True) else "未通过"
    return (
        "### 系统执行结论\n"
        f"- 系统动作：{action}\n"
        f"- 强动作门禁：{gate_status}\n"
        f"- Buy Level：{buy_level}\n"
        f"- Risk Level：{risk_level}"
    )


def _completed_bar_can_supply_execution_price(
    completed_bar,
    trade_date: str,
    *,
    symbol: str = "",
    now: datetime | None = None,
) -> bool:
    """Allow a close fallback only when that instrument's session is final."""
    if not completed_bar or not trade_date:
        return False
    analysis_date = str(trade_date)[:10]
    bar_date = str(completed_bar.get("date") or "")[:10]
    if not analysis_date or not bar_date:
        return False
    market_context = build_market_context(symbol, analysis_date, now=now)
    if market_context.get("analysis_mode") == "historical":
        return bar_date == analysis_date
    if market_context.get("analysis_mode") == "closed":
        return False
    return bar_date == analysis_date and is_daily_bar_final(
        symbol,
        analysis_date,
        now=now,
    )


def _refresh_intraday_quote_if_stale(
    raw_evidence,
    stock_code: str,
    trade_date: str,
    *,
    now: datetime | None = None,
):
    """Refresh an expired intraday quote once before execution-price gates."""
    if not isinstance(raw_evidence, dict) or not stock_code or not trade_date:
        return raw_evidence
    consumed_at = now or datetime.now(timezone.utc)
    market_context = build_market_context(stock_code, trade_date, now=consumed_at)
    if market_context.get("analysis_mode") not in {"intraday", "post_market"}:
        return raw_evidence
    current = extract_price_snapshot(
        raw_evidence,
        stock_code,
        trade_date,
        now=consumed_at,
    ).get("realtime_quote")
    if current and current.get("same_trade_date"):
        return raw_evidence
    try:
        refreshed_raw = get_realtime_quotes.invoke({"symbols": [stock_code]})
    except Exception as exc:
        _logger.warning("[PRICE] Intraday quote refresh failed for %s: %s", stock_code, exc)
        return raw_evidence
    if not isinstance(refreshed_raw, str) or not refreshed_raw.strip():
        return raw_evidence
    try:
        parsed = json.loads(refreshed_raw)
    except (TypeError, ValueError):
        return raw_evidence
    if not isinstance(parsed, dict) or not parsed:
        return raw_evidence
    refreshed = dict(raw_evidence)
    previous = raw_evidence.get("realtime_quote")
    entry = dict(previous) if isinstance(previous, dict) else {}
    entry.update(
        {
            "status": "HAS_DATA",
            "raw": refreshed_raw,
            "field": "realtime_quote",
            "as_of": trade_date,
            "fetched_at": consumed_at.astimezone(timezone.utc).isoformat(),
            "refresh_stage": "final_risk_gate",
        }
    )
    refreshed["realtime_quote"] = entry
    return refreshed


def _build_valuation_check(
    raw_evidence,
    stock_code: str,
    trade_date: str,
    report_text: str,
    *fallback_reports: str,
) -> dict:
    """Resolve a trustworthy execution price before validating valuation prose."""
    current_price = None
    if raw_evidence:
        price_snapshot = extract_price_snapshot(
            raw_evidence,
            stock_code,
            trade_date,
        )
        realtime_quote = price_snapshot.get("realtime_quote")
        completed_bar = price_snapshot.get("completed_bar")
        if realtime_quote and realtime_quote.get("same_trade_date"):
            current_price = realtime_quote["price"]
            _logger.info(
                "[G-008] Extracted current price from realtime quote: %.2f (%s)",
                current_price,
                realtime_quote.get("quote_time") or "unknown time",
            )
        elif _completed_bar_can_supply_execution_price(
            completed_bar,
            trade_date,
            symbol=stock_code,
        ):
            current_price = completed_bar["close"]
            _logger.info(
                "[G-008] Extracted current price from completed daily bar: %.2f (%s)",
                current_price,
                completed_bar.get("date") or "unknown date",
            )
    # Model-written reports are interpretation, not raw execution evidence.
    # Missing or empty raw_evidence must therefore leave current_price unset
    # so the valuation and Buy Level gates fail closed.

    return check_valuation_mismatch(
        current_price=current_price,
        report_text=report_text,
    )


_logger = logging.getLogger(__name__)

_STRONG_BUY_KEYWORDS = [
    '强买', '重仓买入', '立即买入', '立刻买入', '强烈买入', '满仓买入',
    '重仓布局', '强力买入',
    '建议加仓', '执行加仓', '加仓买入', '可以加仓', '应该加仓', '考虑加仓',
    '建议追涨', '可以追涨', '追涨买入',
]
_STRONG_SELL_KEYWORDS = [
    '立即清仓', '立刻清仓', '强制清仓', '清仓离场', '清仓出局', '全部卖出离场',
]

# Trusted delimiter emitted by application code, never inferred from model
# headings. Metadata stores the exact application-owned diagnostics boundary.
_SYSTEM_DIAGNOSTICS_START = "<!-- TA_SYSTEM_DIAGNOSTICS_START -->"


def _has_position_data(user_context: dict) -> bool:
    """Return whether the request supplied a usable position quantity signal."""
    context = user_context or {}
    return any(
        context.get(field) is not None
        for field in ("current_position", "current_position_pct")
    )


def create_risk_manager(llm, memory):
    async def risk_manager_node(state) -> dict:
        # [C-001] position_validation_gate
        user_context = state.get('user_context', {})

        # [C-003-R1] short_filter — read can_short so the risk agent's stream
        # is sanitized token-by-token (true server-side blocking), not only the
        # final aggregated text.
        config = get_config()
        can_short = config.get('account_capability', {}).get('can_short', False)

        company_name = state["company_of_interest"]

        history = state["risk_debate_state"]["history"]
        risk_debate_state = state["risk_debate_state"]
        market_research_report = state["market_report"]
        news_report = state["news_report"]
        fundamentals_report = state["fundamentals_report"]
        sentiment_report = state["sentiment_report"]
        trader_plan = state["trader_investment_plan"]
        investment_plan = state.get("investment_plan", "")  # research_manager output
        risk_feedback_state = state.get("risk_feedback_state", {})
        stock_code = state.get("ticker", company_name)

        # Refresh an expired intraday quote before the LLM sees any price
        # context.  Later gates intentionally re-evaluate this same snapshot;
        # if a long-running verdict outlives the quote TTL, they fail closed
        # instead of making an old verdict appear valid with a newer price.
        raw_evidence = (
            state.get("metadata", {}).get("raw_evidence")
            or state.get("raw_evidence")
            or {}
        )
        raw_evidence = await asyncio.to_thread(
            _refresh_intraday_quote_if_stale,
            raw_evidence,
            stock_code,
            str(state.get("trade_date") or ""),
        )
        prompt_state = {
            **state,
            "raw_evidence": raw_evidence,
            "metadata": {
                **(state.get("metadata") or {}),
                "raw_evidence": raw_evidence,
            },
        }

        # [P1-2] Detect research_manager bearish direction
        _research_bearish = _is_direction_bearish(investment_plan)

        curr_situation = f"{market_research_report}\n\n{sentiment_report}\n\n{news_report}\n\n{fundamentals_report}"
        past_memories = memory.get_memories(curr_situation, n_matches=2)

        past_memory_str = ""
        for i, rec in enumerate(past_memories, 1):
            past_memory_str += rec["recommendation"] + "\n\n"

        context_view = build_agent_context_view(prompt_state, "risk")
        claims = risk_debate_state.get("claims", [])
        unresolved_claim_ids = risk_debate_state.get("unresolved_claim_ids", [])
        prompt = (
            "【价格口径】\n"
            f"{context_view['price_snapshot_summary']}\n\n"
            + get_prompt("risk_manager_prompt", config=config).format(
                trader_plan=trader_plan,
                past_memory_str=past_memory_str,
                history=history,
                market_context_summary=context_view["market_context_summary"],
                user_context_summary=context_view["user_context_summary"],
                claims_text=format_claims_for_prompt(claims, empty_message="当前没有已登记风控 claim。"),
                unresolved_claims_text=format_claim_subset_for_prompt(claims, unresolved_claim_ids),
                round_summary=risk_debate_state.get("round_summary", "暂无风险轮次摘要。"),
            )
        )

        # ── 流式输出 ──
        tracker = current_tracker_var.get()
        full_content = ""

        # Buffer the risk-manager stream until every evidence, valuation and
        # position gate has run. Token-level filtering alone cannot know gates
        # that depend on the complete response, so emitting here could briefly
        # expose an action that the final decision correctly forbids.
        short_stream_filter = ShortSellingStreamFilter(can_short=can_short)

        async for chunk in llm.astream(prompt):
            content = chunk.content if hasattr(chunk, "content") else str(chunk)
            safe_token = short_stream_filter.feed(content)
            full_content += safe_token

        # [C-003-R1] Flush the buffered tail (sanitized) into full_content.
        flushed_tail = short_stream_filter.finalize()
        if flushed_tail:
            full_content += flushed_tail
        if short_stream_filter.changes:
            _logger.warning(
                "[C-003-R1] risk short_stream_filter applied: %s",
                short_stream_filter.changes,
            )

        judge_result = extract_risk_judge_result(full_content)
        cleaned_response = judge_result["cleaned_response"]
        verdict = judge_result["verdict"]
        hard_constraints = judge_result["hard_constraints"]
        soft_constraints = judge_result["soft_constraints"]
        execution_preconditions = judge_result["execution_preconditions"]
        de_risk_triggers = judge_result["de_risk_triggers"]
        revision_reason = judge_result["revision_reason"]
        trade_quality_check = build_trade_quality_check(
            investment_plan=state.get("investment_plan", ""),
            trader_plan=trader_plan,
            final_decision=cleaned_response,
            user_context=state.get("user_context", {}),
            position_context=state.get("position_context"),
        )
        # [UPSTREAM-1215-002] truncated_plan_downgrade: the level blocks below must
        # say they are reference-only when the plan they describe was cut off.
        plan_truncated = TRUNCATED_PLAN_BLOCKER in (trade_quality_check.get("do_not_trade_if") or [])
        final_response = (
            cleaned_response
            + "\n\n"
            + _SYSTEM_DIAGNOSTICS_START
            + "\n"
            + format_trade_quality_check(trade_quality_check)
        )

        # [C-001] position_validation_gate — 校验输出动作
        from tradingagents.agents.utils.position_validation_gate import (
            validate_position_actions,
            format_position_validation_warning,
        )
        # [C-001-R1] 传入统一持仓上下文：显式数字缺失时按意图解析的
        # 推断结果约束动作（与 ：452 build_trade_quality_check 同源）
        gate_result = validate_position_actions(
            final_response,
            user_context,
            position_context=state.get("position_context"),
        )
        if not gate_result["passed"]:
            final_response += format_position_validation_warning(gate_result)

        # [C-005] delta_check — 检测结论是否翻转
        delta_info = check_delta(stock_code, final_response, ["risk_manager"])
        if delta_info is not None:
            final_response += format_delta_warning(delta_info)
            _logger.warning("[C-005] delta_check: %s 结论翻转, possible_noise=%s", stock_code, delta_info["possible_noise"])
        save_conclusion(stock_code, final_response, "medium", ["risk_manager"])

        # [C-007] event_risk_gate — 检查重大风险事件
        # [C-007-R1] 之前调用 check_event_risk(stock_code, raw_evidence=...,
        # news_text=...) 未填充 unlock_ratio / is_suspended / has_ma_event
        # 等参数（它们恒为 None/False），导致门禁永不触发。现改用
        # check_event_risk_from_state，从已采集的 raw_evidence / 公告 / 新闻
        # 自动提取解禁比例、停复牌、并购事件，并回传 data_status。
        event_risk_info = check_event_risk_from_state(
            stock_code,
            state=prompt_state,
        )
        if event_risk_info["has_risk"]:
            final_response += format_event_risk_warning(event_risk_info)
            _logger.warning("[C-007] event_risk_gate: %s 检测到风险事件: %s", stock_code, event_risk_info["risk_events"])

        # [FUND-004] fundamental_semantic_gate — the integrity check consumes
        # deterministic sidecars, not a model's interpretation of them.
        # [FUND-004A] Use pre-computed integrity from gate node if available,
        # otherwise compute here (fallback for runs without the gate node).
        pre_computed_integrity = (state.get("metadata") or {}).get("fundamental_integrity")
        # [FUND-004A-R1] Always extract period_facts so it is defined for C-006
        # (line ~191) and metadata (line ~523), regardless of whether integrity
        # was pre-computed or computed on-the-fly. Previously this lived inside
        # the `else` branch below, so when pre_computed_integrity was present,
        # period_facts was never bound and the C-006 call raised UnboundLocalError.
        period_entry = raw_evidence.get("financial_period_facts") or {}
        period_facts = period_entry.get("raw") if isinstance(period_entry, dict) else []
        if pre_computed_integrity is not None:
            fundamental_integrity = pre_computed_integrity
        else:
            identity_entry = raw_evidence.get("instrument_identity") or {}
            explanation_entry = raw_evidence.get("fundamental_explanations") or {}
            identity = identity_entry.get("raw") if isinstance(identity_entry, dict) else {}
            explanations = explanation_entry.get("raw") if isinstance(explanation_entry, dict) else {}
            fundamental_integrity = evaluate_fundamental_integrity(
                identity=identity,
                period_facts=period_facts,
                explanation_context=explanations,
                report_text=fundamentals_report,
            )
        integrity_block = format_fundamental_integrity_block(fundamental_integrity)
        if integrity_block:
            final_response += "\n\n" + integrity_block

        # [C-006] financial_validator — pass real structured facts.  Missing
        # fields remain None; no fabricated zero is supplied to the validator.
        financial_anomaly_info = check_financial_anomalies(
            stock_code,
            **extract_financial_anomaly_inputs(period_facts),
        )
        if financial_anomaly_info["has_anomaly"]:
            final_response += format_financial_anomaly_warning(financial_anomaly_info)
            _logger.warning("[C-006] financial_validator: %s 检测到异常: %s", stock_code, financial_anomaly_info["anomalies"])

        # [C-008] readiness_score — 生成报告质量评分
        has_market = bool(market_research_report)
        has_sentiment = bool(sentiment_report)
        has_news = bool(news_report)
        has_fundamentals = bool(fundamentals_report)
        has_smart_money = bool(state.get("smart_money_report", ""))
        has_volume_price = bool(state.get("volume_price_report", ""))
        has_user_context = bool(state.get("user_context"))
        has_position_data = _has_position_data(user_context)

        data_completeness = calculate_data_completeness(
            has_market_data=has_market,
            has_sentiment_data=has_sentiment,
            has_news_data=has_news,
            has_fundamentals_data=has_fundamentals,
            has_smart_money_data=has_smart_money,
            has_volume_price_data=has_volume_price,
            has_user_context=has_user_context,
            has_position_data=has_position_data,
        )

        source_coverage = calculate_source_coverage(
            has_market_data=has_market,
            has_sentiment_data=has_sentiment,
            has_news_data=has_news,
            has_fundamentals_data=has_fundamentals,
            has_smart_money_data=has_smart_money,
            has_volume_price_data=has_volume_price,
            has_user_context=has_user_context,
            has_position_data=has_position_data,
        )

        reports_dict = {
            "market_report": market_research_report or "",
            "volume_price_report": state.get("volume_price_report", "") or "",
            "smart_money_report": state.get("smart_money_report", "") or "",
            "news_report": news_report or "",
        }

        evidence_statuses = infer_evidence_statuses(
            reports_dict,
            raw_evidence=raw_evidence,
        )
        fund_flow_provenance = build_fund_flow_provenance(
            raw_evidence,
            reports_dict,
        )

        evidence_coverage = calculate_evidence_coverage(
            ohlcv_5d=evidence_statuses["ohlcv_5d"],
            volume=evidence_statuses["volume"],
            turnover_rate=evidence_statuses["turnover_rate"],
            volume_ratio=evidence_statuses["volume_ratio"],
            individual_fund_flow=evidence_statuses["individual_fund_flow"],
            lhb_status=evidence_statuses["lhb_status"],
            margin_trading=evidence_statuses["margin_trading"],
            announcements=evidence_statuses["announcements"],
            research_report=evidence_statuses.get("research_report", "not_queried"),
        )

        confidence = assess_confidence(
            data_completeness,
            event_risk_active=event_risk_info["has_risk"],
            evidence_coverage=evidence_coverage,  # [DATA-P0-603629] astock_source_fallback
            fundamental_integrity_valid=fundamental_integrity["is_valid"],
        )
        readiness_blockers = []
        if not fundamental_integrity["is_valid"]:
            readiness_blockers.append("fundamental_semantic_gate")
        if event_risk_info.get("block_open"):
            readiness_blockers.append("event_risk_block_open")
        readiness = generate_readiness_score(
            data_completeness,
            confidence,
            blockers=readiness_blockers,
        )
        position_status = get_position_status(
            user_context,
            state.get("position_context"),
        )
        data_sources = [
            ("市场技术数据", has_market),
            ("舆情数据", has_sentiment),
            ("新闻数据", has_news),
            ("基本面数据", has_fundamentals),
            ("主力资金", has_smart_money),
            ("量价分析", has_volume_price),
            ("用户上下文", has_user_context),
            ("持仓数据", has_position_data),
        ]

        # [DATA-P0-603629] astock_source_fallback: use raw_evidence status
        # for data source availability display, not just report text existence.
        # [DATA-004] raw_evidence_contract: enhanced with vendor/endpoint/fallback info
        _raw_ev = raw_evidence
        _status_overrides = {}
        _contract_overrides = {}
        for _ev_key, _label in [
            ("fund_flow_individual", "主力资金"),
        ]:
            _ev_entry = _raw_ev.get(_ev_key)
            if isinstance(_ev_entry, dict) and "status" in _ev_entry:
                _status_overrides[_label] = _ev_entry["status"]
                _contract_overrides[_label] = {
                    "vendor": _ev_entry.get("vendor", ""),
                    "endpoint": _ev_entry.get("endpoint", ""),
                    "fallback_from": _ev_entry.get("fallback_from"),
                    "unit": _ev_entry.get("unit"),
                    "unit_verified": _ev_entry.get("unit_verified"),
                }

        checklist_lines = []
        for name, available in data_sources:
            ev_status = _status_overrides.get(name)
            if ev_status is not None:
                if ev_status in ("HAS_DATA",):
                    status = "✅"
                elif ev_status in ("FAILED", "NOT_QUERIED"):
                    status = "❌"
                else:
                    status = "⚠️"
                line = f"  {status} {name} (raw: {ev_status})"
                contract_info = _contract_overrides.get(name)
                if contract_info:
                    if contract_info.get("fallback_from"):
                        line += f" [fallback: {contract_info['fallback_from']}→{contract_info['vendor']}]"
                    if contract_info.get("endpoint"):
                        line += f" endpoint={contract_info['endpoint']}"
                    if contract_info.get("unit") and contract_info.get("unit_verified") is False:
                        line += " unit未校验"
                checklist_lines.append(line)
            else:
                status = "✅" if available else "❌"
                checklist_lines.append(f"  {status} {name}")
        checklist = "\n".join(checklist_lines)
        final_response += f"\n\n📊 数据源可用性：\n{checklist}"

        # ── D-002 ~ D-004: 证据门禁 + 双等级 + 机会评分 ──
        signals = extract_execution_signals(state, final_response, reports_dict)

        _llm_body = cleaned_response
        contains_strong = any(
            kw in _llm_body for kw in _STRONG_BUY_KEYWORDS + _STRONG_SELL_KEYWORDS
        )

        # [E-002] name_mismatch check
        name_check = validate_stock_name(stock_code, _llm_body)
        is_name_mismatch = name_check["name_mismatch"]
        if is_name_mismatch:
            final_response += f"\n\n{name_check['note']}"
            _logger.warning("[E-002] name_mismatch: %s", name_check["note"])

        valuation_check = _build_valuation_check(
            raw_evidence,
            stock_code,
            str(state.get("trade_date") or ""),
            cleaned_response,
            market_research_report or "",
            state.get("volume_price_report", "") or "",
        )

        gate = get_strong_action_gate(
            source_coverage=source_coverage,
            evidence_coverage=evidence_coverage,
            fund_flow_unit_verified=fund_flow_provenance["unit_gate_passed"],
            fund_flow_not_mixed=fund_flow_provenance["not_mixed"],
            position_status=position_status,
            contains_strong_action=contains_strong,
            no_execution_field_conflict=signals["no_execution_conflict"],
            no_unresolved_analyst_conflict=signals["no_unresolved_analyst_conflict"],
            name_mismatch=is_name_mismatch,
            no_execution_zone_conflict=not signals["execution_zone_conflict"],
        )
        if not fundamental_integrity["is_valid"]:
            gate["passed"] = False
            gate["failures"].append("fundamental_semantic_gate")
        # [C-007-R1] A high/critical event risk blocks opening or adding a
        # position even when the ordinary evidence gate passes. Mark the gate
        # explicitly so the final action sanitizer removes executable BUY
        # language. The sanitizer treats this failure as buy-only and preserves
        # legitimate de-risking/exit actions for an existing position.
        if event_risk_info.get("block_open"):
            gate["passed"] = False
            if "event_risk_block_open" not in gate["failures"]:
                gate["failures"].append("event_risk_block_open")
        if valuation_check.get("price_unavailable"):
            gate["passed"] = False
            if "估值基准价不可用(valuation_price_unavailable)" not in gate["failures"]:
                gate["failures"].append(
                    "估值基准价不可用(valuation_price_unavailable)"
                )

        risk_result = calculate_risk_level(
            source_coverage=source_coverage,
            evidence_coverage=evidence_coverage,
            broke_support=signals["broke_support"],
            main_capital_outflow_days=signals["main_capital_outflow_days"],
            volume_breakdown=signals["volume_breakdown"],
            has_major_positive_announcement=signals["has_major_positive_announcement"],
            position_status=position_status,
            name_mismatch=is_name_mismatch,
        )
        buy_result = calculate_buy_level(
            source_coverage=source_coverage,
            evidence_coverage=evidence_coverage,
            trend_confirmed=signals["trend_confirmed"],
            main_capital_inflow_days=signals["main_capital_inflow_days"],
            volume_healthy_expansion=signals["volume_healthy_expansion"],
            has_major_negative_announcement=signals["has_major_negative_announcement"],
            no_execution_conflict=signals["no_execution_conflict"],
            no_unresolved_analyst_conflict=signals["no_unresolved_analyst_conflict"],
            position_status=position_status,
            name_mismatch=is_name_mismatch,
            research_bearish=_research_bearish,
            # [C-007-R1] 事件门禁真降级 Buy Level
            event_risk_active=event_risk_info["has_risk"],
            event_risk_level=event_risk_info.get("risk_level", "none"),
            execution_price_available=not valuation_check.get(
                "price_unavailable", False
            ),
        )
        if not fundamental_integrity["is_valid"]:
            buy_result["level"] = 0
            integrity_note = "基本面语义门禁未通过，Buy Level 强制为 0（禁止新增/加仓）"
            existing_note = buy_result.get("note", "")
            buy_result["note"] = "；".join(
                part for part in (existing_note, integrity_note) if part
            )

        final_response += format_readiness_score(
            readiness,
            position_status=position_status,
            entry_gate_blocked=not gate.get("passed", False),
            buy_level=buy_result["level"],
            risk_level=risk_result["level"],
            plan_truncated=plan_truncated,
        )

        opp_score = calculate_opportunity_score(
            trend_confirmed=signals["trend_confirmed"],
            capital_resonance=signals["capital_resonance"],
            catalyst_strength=signals["catalyst_strength"],
            risk_reward_ratio=signals["risk_reward_ratio"],
            entry_quality=signals["entry_quality"],
            event_risk_active=event_risk_info["has_risk"],
            # [Fix-3] Cap parameters
            gate_passed=gate["passed"],
            final_direction_bearish=_is_direction_bearish(cleaned_response),
            trader_disallows_buy=_trader_disallows_buy(cleaned_response),
            data_completeness=data_completeness,
            position_status=position_status,
        )

        # ── D-002 真降级：移除/替换强动作文本 ──
        (
            final_response,
            _sanitize_changes,
            system_diagnostics_offset,
        ) = sanitize_forbidden_strong_actions(
            final_response, gate, position_status,
            buy_result["level"], risk_result["level"],
            trusted_system_offset=len(cleaned_response),
            return_system_offset=True,
        )
        if _sanitize_changes:
            _logger.warning("[D-002] sanitize_forbidden_strong_actions: %s", _sanitize_changes)

        # [Fix-2] Surface mismatches and unavailable execution-price blockers.
        if valuation_check["note"]:
            final_response += "\n\n" + valuation_check["note"]
        if valuation_check["mismatch"]:
            _logger.warning("[G-008] valuation_mismatch: %s", valuation_check["note"])
        elif valuation_check.get("price_unavailable"):
            _logger.warning(
                "[G-008] valuation_price_unavailable: %s",
                valuation_check["note"],
            )

        # [Fix-9] Filter A-share short-selling language
        visible_body = final_response[:system_diagnostics_offset].rstrip()
        system_diagnostics = final_response[system_diagnostics_offset:].lstrip()
        visible_body, ss_changes = _sanitize_short_selling_text(visible_body)
        if ss_changes:
            _logger.warning("[Fix-9] short_selling_filter: %s", ss_changes)

        execution_summary = _format_visible_execution_summary(
            trade_quality_check=trade_quality_check,
            gate=gate,
            position_status=position_status,
            buy_level=buy_result["level"],
            risk_level=risk_result["level"],
        )
        system_diagnostics = (
            system_diagnostics.rstrip()
            + "\n\n"
            + execution_summary
            + "\n\n"
            + format_execution_block(
                source_coverage=source_coverage,
                evidence_coverage=evidence_coverage,
                confidence=confidence.value,
                opportunity_score=opp_score,
                risk_level=risk_result["level"],
                buy_level=buy_result["level"],
                risk_level_note=risk_result["note"],
                buy_level_note=buy_result["note"],
                strong_action_gate=gate,
                position_status=position_status,
                # [Fix-2]
                valuation_mismatch=(
                    valuation_check["mismatch"]
                    or valuation_check.get("price_unavailable", False)
                ),
                # G-001: wire three-layer decision into production path
                analysis_intent=state.get("analysis_intent", "watch"),
                position_context=state.get("position_context", {}),
                horizon=state.get("horizon", "short"),
                fundamental_integrity_valid=fundamental_integrity["is_valid"],
                plan_truncated=plan_truncated,
            )
        )
        final_response = visible_body + "\n\n" + system_diagnostics
        system_diagnostics_offset = len(visible_body) + 2
        # ── 推送辩论裁决（用 cleaned 覆盖流式 raw content）──
        if tracker:
            tracker.emit_debate_message(
                debate="risk", agent="Portfolio Manager",
                round_num=-1, content=final_response, is_verdict=True,
            )

        new_risk_debate_state = {
            "judge_decision": cleaned_response,
            "history": risk_debate_state["history"],
            "aggressive_history": risk_debate_state["aggressive_history"],
            "conservative_history": risk_debate_state["conservative_history"],
            "neutral_history": risk_debate_state["neutral_history"],
            "latest_speaker": "Judge",
            "current_aggressive_response": risk_debate_state["current_aggressive_response"],
            "current_conservative_response": risk_debate_state["current_conservative_response"],
            "current_neutral_response": risk_debate_state["current_neutral_response"],
            "count": risk_debate_state["count"],
            "claims": claims,
            "focus_claim_ids": risk_debate_state.get("focus_claim_ids", []),
            "open_claim_ids": risk_debate_state.get("open_claim_ids", []),
            "resolved_claim_ids": risk_debate_state.get("resolved_claim_ids", []),
            "unresolved_claim_ids": unresolved_claim_ids,
            "round_summary": risk_debate_state.get("round_summary", ""),
            "round_goal": risk_debate_state.get("round_goal", ""),
            "claim_counter": risk_debate_state.get("claim_counter", 0),
        }
        new_risk_feedback_state = {
            "retry_count": safe_int(risk_feedback_state.get("retry_count", 0), 0) + (1 if verdict == "revise" else 0),
            "max_retries": safe_int(risk_feedback_state.get("max_retries", 1), 1),
            "revision_required": verdict == "revise",
            "latest_risk_verdict": verdict,
            "hard_constraints": hard_constraints,
            "soft_constraints": soft_constraints,
            "execution_preconditions": execution_preconditions,
            "de_risk_triggers": de_risk_triggers,
            "revision_reason": revision_reason or ("风控要求交易员按硬约束重写方案" if verdict == "revise" else ""),
        }
        metadata = {
            **(state.get("metadata") or {}),
            # Persist the exact evidence consumed by the final action gate. An
            # intraday quote may have been refreshed after a long analysis.
            "raw_evidence": raw_evidence,
            "trade_quality_check": trade_quality_check,
            "source_coverage": source_coverage,
            "evidence_coverage": evidence_coverage,
            "buy_level": buy_result["level"],
            "risk_level": risk_result["level"],
            "opportunity_score": opp_score,
            "strong_action_gate_passed": gate["passed"],
            # [Fix-2]
            "valuation_mismatch": valuation_check["mismatch"],
            "valuation_price_unavailable": valuation_check.get(
                "price_unavailable", False
            ),
            "fundamental_integrity": fundamental_integrity,
            "fund_flow_provenance": fund_flow_provenance,
            "financial_anomaly_inputs": extract_financial_anomaly_inputs(period_facts),
            "system_diagnostics_offset": system_diagnostics_offset,
        }

        return {
            "risk_debate_state": new_risk_debate_state,
            "risk_feedback_state": new_risk_feedback_state,
            "metadata": metadata,
            "final_trade_decision": final_response,
        }

    return risk_manager_node


# ── Helper functions for Fix-2, Fix-3, Fix-9 ──

def _extract_current_price(*report_texts: str) -> float | None:
    """[Fix-2] Extract current price from report texts.

    Looks for patterns like '当前价：102.12', '收盘价 102.12', etc.
    Returns the first valid price found.
    """
    import re as _re
    patterns = [
        r'(?:当前价|现价|最新价|收盘价|当前价格)[：:\s]*(?:[¥￥])?(\d+\.?\d*)',
        r'(?:价格|股价)[为约：:\s]*(?:[¥￥])?(\d+\.?\d*)\s*元',
    ]
    for text in report_texts:
        if not text:
            continue
        for p in patterns:
            m = _re.search(p, text)
            if m:
                try:
                    return float(m.group(1))
                except ValueError:
                    pass
    return None


def _is_direction_bearish(text: str) -> bool:
    """[Fix-3] Check if final direction is bearish/neutral."""
    bearish_keywords = ['偏空', '看空', '观望', '中性', 'HOLD', 'WAIT', 'SELL',
                        '禁止买入', '不建议', '回避', '减仓', '卖出']
    return any(k in text for k in bearish_keywords)


def _trader_disallows_buy(text: str) -> bool:
    """[Fix-3] Check if trader explicitly disallows buying."""
    disallow_keywords = ['禁止买入', '不建议买入', '不允许买入', '不建议入场',
                         '禁止开仓', '禁止建仓', '不允许建仓', '暂不建仓']
    return any(k in text for k in disallow_keywords)
