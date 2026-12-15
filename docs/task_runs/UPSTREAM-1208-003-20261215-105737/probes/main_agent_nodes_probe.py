#!/usr/bin/env python3
"""Main-session probe for UPSTREAM-1208-003: real agent nodes through the real library.

Runs five real agent nodes (market analyst, bull researcher, aggressive risk
debator, trader, research manager) with a real UnifiedChatOpenAI whose HTTP
transport is faked: the first request answers 429, every later one streams a
cut-off answer (finish_reason "length", with a reasoning_content delta first).
The script prints, per node, how many requests were made and which output
fields end with the truncation notice.

Run it from an out-of-tree copy with the same environment variables as
scripts/isolated_pytest.sh, e.g.:

    T=$(mktemp -d /tmp/ta-isolated.XXXXXX) && mkdir -p "$T/kb" && \
    env TMPDIR="$T" DATABASE_URL="sqlite:///$T/fixture.db" TRADEFLOW_DB_PATH="$T/tradeflow-fixture.db" \
        KNOWLEDGE_ROOT="$T/kb" AUTO_DEV_KNOWLEDGE_ROOT="$T/kb" PYTHONDONTWRITEBYTECODE=1 \
        TA_API_KEY=fixture OPENAI_API_KEY=fixture \
        <repo>/.venv/bin/python main_agent_nodes_probe.py
"""
import asyncio
import json
import logging
import time

import httpx

from tradingagents.agents.analysts.market_analyst import create_market_analyst
from tradingagents.agents.managers.research_manager import create_research_manager
from tradingagents.agents.researchers.bull_researcher import create_bull_researcher
from tradingagents.agents.risk_mgmt.aggressive_debator import create_aggressive_debator
from tradingagents.agents.trader.trader import create_trader
from tradingagents.graph.data_collector import DataCollector

try:
    from tradingagents.llm_clients.openai_client import TRUNCATED_NOTICE, UnifiedChatOpenAI
except ImportError:  # the committed modules, before this change: same text, so the comparison is fair
    from tradingagents.llm_clients.openai_client import UnifiedChatOpenAI

    TRUNCATED_NOTICE = "\n\n【输出被截断】模型输出达到长度上限，到这里中断，后面没有写完；以上内容不是完整结论。"

logging.basicConfig(level=logging.WARNING, format="    LOG %(levelname)s %(name)s: %(message)s")


def sse(*chunks):
    return "".join(f"data: {json.dumps(chunk)}\n\n" for chunk in chunks) + "data: [DONE]\n\n"


def chunk(delta, finish_reason=None):
    return {
        "id": "c1",
        "object": "chat.completion.chunk",
        "created": 1,
        "model": "glm-5.4",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
    }


class Provider:
    """429 on the first request, then a cut-off stream."""

    # The kwargs OpenAIClient.get_llm() passes in production. max_retries=0 keeps the
    # SDK's own retries out of the picture, as in production; without it the SDK
    # retries the 429 by itself and "before" looks as if it retried too.
    LLM_KWARGS = {
        "model": "glm-5.4",
        "temperature": 0,
        "max_retries": 0,
        "timeout": 300.0,
        "base_url": "https://example.invalid/v1",
        "api_key": "offline-test-key",
    }

    def __init__(self):
        self.requests = []

    def handler(self, request):
        self.requests.append(json.loads(request.content))
        if self.requests[-1].get("stream") and len(self.requests) == 1:
            return httpx.Response(
                429, request=request, json={"error": {"code": "1302", "message": "rate limited"}}
            )
        return httpx.Response(
            200,
            request=request,
            headers={"content-type": "text/event-stream"},
            content=sse(
                chunk({"role": "assistant", "reasoning_content": "先想一想"}),
                chunk({"content": '<!-- VERDICT: {"direction": "看多", "reason": "趋势"} -->\n报告前半'}),
                chunk({"content": "报告后半"}, "length"),
            ),
        )

    def llm(self):
        return UnifiedChatOpenAI(
            **self.LLM_KWARGS,
            http_async_client=httpx.AsyncClient(transport=httpx.MockTransport(self.handler)),
            http_client=httpx.Client(transport=httpx.MockTransport(self.handler)),
        )


class Memory:
    def get_memories(self, *args, **kwargs):
        return []


REPORTS = {key: f"{key} 正文" for key in ("market_report", "sentiment_report", "news_report", "fundamentals_report")}
BASE = {
    "trade_date": "2026-03-12",
    "company_of_interest": "600519",
    "horizon": "short",
    **REPORTS,
    "user_intent": {
        "raw_query": "t",
        "ticker": "600519",
        "horizons": ["short"],
        "focus_areas": [],
        "specific_questions": [],
    },
}


def strings(obj, path=""):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for key, value in obj.items():
            yield from strings(value, f"{path}.{key}")
    elif isinstance(obj, (list, tuple)):
        for index, value in enumerate(obj):
            yield from strings(value, f"{path}[{index}]")
    elif hasattr(obj, "content"):
        yield path + ".content", obj.content


def market_analyst(llm):
    collector = DataCollector()
    collector._cache["600519_2026-03-12"] = {
        "stock_data": "close,volume\n100,1000",
        "indicators": {
            key: "50"
            for key in (
                "close_50_sma", "close_200_sma", "close_10_ema", "rsi", "macd",
                "boll", "boll_ub", "boll_lb", "atr", "vwma",
            )
        },
        "_data_window": "14天",
        "_horizon": "short",
    }
    return create_market_analyst(llm, collector)(BASE)


def bull_researcher(llm):
    return create_bull_researcher(llm, Memory())({**BASE, "investment_debate_state": {}})


def aggressive_debator(llm):
    state = {**BASE, "risk_debate_state": {}, "trader_investment_plan": "交易计划正文"}
    return create_aggressive_debator(llm)(state)


def trader(llm):
    state = {
        **BASE,
        "investment_plan": "研究结论正文",
        "risk_debate_state": {},
        "trader_investment_plan": "",
        "past_trader_signals": "",
        "messages": [],
    }
    return create_trader(llm, Memory())(state)


def research_manager(llm):
    debate = {"count": 2, "history": "多空各一轮", "current_response": ""}
    return create_research_manager(llm, Memory())({**BASE, "investment_debate_state": debate})


def run(name, node):
    provider = Provider()
    started = time.time()
    try:
        output = asyncio.run(node(provider.llm()))
    except Exception as exc:  # the probe reports, it does not assert
        print(f"{name}: EXC {type(exc).__name__}: {exc}")
        return
    flagged = [path for path, text in strings(output) if text.endswith(TRUNCATED_NOTICE)]
    print(
        f"{name}: requests={len(provider.requests)} elapsed={time.time() - started:.1f}s "
        f"fields_ending_with_notice={flagged}"
    )


if __name__ == "__main__":
    for label, factory in (
        ("市场分析师", market_analyst),
        ("多头研究员", bull_researcher),
        ("激进风控", aggressive_debator),
        ("交易员", trader),
        ("研究总监", research_manager),
    ):
        run(label, factory)
