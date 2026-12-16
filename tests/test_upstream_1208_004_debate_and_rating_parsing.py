"""[UPSTREAM-1208-004] debate_and_rating_parsing — 辩论历史重复注入与评级解析边界。

1. 边界表（表驱动）：本卡只改变英文串的结果——动作词后面是（一到两个 markdown 收尾
   星号，再接字母或下划线；或再接连字符、字母和一串 ASCII 字母数字，且这一串后面不
   是汉字）时不再算动作。表里八行变了：三行是把更长的英文单词误读成了动作（“Sell-
   off”“Buyback”“SELL*condition”），五行是动作词后面跟纯英文、纯 ASCII 的注释
   （“BUY-limit”“SELL-exit”“BUY-to-cover”“BUY-T+1”“SELL-exit(减仓离场)”），这类
   注释与更长的英文单词靠规则分不开。最后一行写明了代价（标在 TRADEOFF_TEXTS 里）：
   注释后面紧跟 ASCII 字符、句子后面另有让三层语义读出方向的词时，决策路径答
   UNKNOWN、三层语义仍读出方向。星号或连字符后面是数字、或 ASCII 这一串后面是汉字
   的说明文字（“**SELL**-5%止损”“**SELL**-ATR止损”“**BUY**2成仓”），以及连字符后面
   是空格或括号的，读数与改动前相同（第 2、3 轮独立复审）。其余每一行都锁住改动前的
   行为——否定句、条件句、名词短语、词内出现的英文动作词，以及第 1 轮独立复审点名
   的那些叙述句（“评级由买入下调至中性”“没有强烈买入”“**卖出**压力较大”）。卡上
   点名的中文评级语句（“最终评级：买入”“强烈买入”）不在本卡里认出来：真实结论里
   没有它们，认出来会把叙述句读成动作。标在 KNOWN_WEAK_TEXTS 里的行锁的是本卡之前
   就有的错读或两条路径的矛盾，不代表认可。
2. 变了的行里，取舍那一行之外三层语义与决策一致，都读不出动作；取舍那一行钉住的是
   两条路径不一致这件事本身。
3. 加粗动作词后面直接跟说明文字的 20 句（连字符后接汉字；连字符后接数字，或接英文
   字母再接汉字；星号后直接接数字），改动前后读数相同，三层语义与决策一致（第 2、3
   轮独立复审）。
4. 英文动作词的边界：相对改动前形状的逐字符对照（不新增匹配，去掉的恰好是一类）。
5. 评级语句与加粗动作词不绕过系统动作、强动作门禁与持仓层。
6. 辩论历史：传给模板的 history 不再带 current_response 那一条；真实的多头、空头
   节点渲染出的提示词里最新一条发言只出现一次（中文与英文模板），两个节点返回的
   状态都仍带着完整的历史。
"""

from __future__ import annotations

import asyncio
import importlib
import itertools
import re
from unittest.mock import MagicMock, patch

import pytest

from tradingagents.agents.managers.risk_manager import _format_visible_execution_summary
from tradingagents.agents.utils.debate_utils import history_without_current
from tradingagents.agents.utils.trade_setup import build_trade_quality_check, format_trade_quality_check
from tradingagents.graph.signal_processing import (
    _extract_decision_keyword,
    _extract_decision_semantics,
    _iter_keyword_occurrences,
)
from tradingagents.llm_clients.openai_client import TRUNCATED_NOTICE

MARKER = "<!-- TA_SYSTEM_DIAGNOSTICS_START -->"

# (text, decision on the keyword path, changed by this card)
RATING_CASES = [
    # changed: closing asterisks are looked through, "**Sell**-off" is a longer word
    ("建议：**Sell**-off risk remains elevated", "UNKNOWN", True),
    ("**Buy**back announced", "UNKNOWN", True),
    ("SELL*condition", "UNKNOWN", True),
    # the strings the card named: kept as they were, not recognised by this card
    ("最终评级：买入", "UNKNOWN", False),
    ("最终评级：卖出", "UNKNOWN", False),
    ("强烈买入", "UNKNOWN", False),
    ("强烈卖出", "UNKNOWN", False),
    ("清仓", "SELL", False),
    ("评级：清仓", "UNKNOWN", False),
    ("评级：强烈卖出", "UNKNOWN", False),
    ("评级上调至买入", "UNKNOWN", False),
    ("评级下调至卖出", "UNKNOWN", False),
    ("投资评级：减持", "UNKNOWN", False),
    ("维持评级买入", "BUY", False),
    ("评级：Buy", "BUY", False),
    ("最终评级：持有", "HOLD", False),
    ("评级：中性", "HOLD", False),
    ("**买入**", "UNKNOWN", False),
    ("**卖出**", "UNKNOWN", False),
    ("**强烈买入**", "UNKNOWN", False),
    # narrative sentences the round-1 review used as counterexamples
    ("**卖出**压力较大", "UNKNOWN", False),
    ("**清仓**压力", "UNKNOWN", False),
    ("**买入**信号尚未出现", "UNKNOWN", False),
    ("**买入**机会不大", "UNKNOWN", False),
    ("买入信号尚未出现", "UNKNOWN", False),
    ("卖出压力较大", "UNKNOWN", False),
    ("评级由买入下调至中性", "HOLD", False),
    ("评级从买入下调至中性", "HOLD", False),
    ("分析师评级由买入下调至中性，维持观望", "HOLD", False),
    ("评级机构预计买入放缓", "UNKNOWN", False),
    ("评级下调引发机构减持", "UNKNOWN", False),
    ("评级下调后散户买入", "UNKNOWN", False),
    ("没有强烈买入", "UNKNOWN", False),
    ("无法强烈买入", "UNKNOWN", False),
    ("近期强烈买入的机构减少", "UNKNOWN", False),
    ("大股东强烈卖出被警示", "UNKNOWN", False),
    ("评级：从强烈买入下调至中性", "HOLD", False),
    ("强烈买入评级被下调", "UNKNOWN", False),
    ("某券商给予强烈买入评级", "UNKNOWN", False),
    ("新闻：高盛首次覆盖给予强烈买入评级，目标价30元", "UNKNOWN", False),
    ("北向资金强烈买入", "UNKNOWN", False),
    ("没有买入", "UNKNOWN", False),
    ("无法买入", "UNKNOWN", False),
    ("评级：买入\n目标价 12 元\n最终评级：卖出", "UNKNOWN", False),
    ("上次评级：买入\n最终评级：卖出", "UNKNOWN", False),
    ("信用评级：AAA\n评级：买入\n最终评级：持有", "HOLD", False),
    ("最终建议：买入\n正文若干\n最终建议：卖出", "SELL", False),
    # known weakness, older than this card: the final rating is a sell, the earlier
    # buy is read instead (fail-open)
    ("前期建议买入。\n最终评级：卖出", "BUY", False),
    ("评级：持有\n方向：看多", "BUY", False),
    ("评级：买入\n方向：看空", "SELL", False),
    # English words inside longer words stay what they were
    ("sell-side rating", "UNKNOWN", False),
    ("buyback", "UNKNOWN", False),
    ("BUY-WINDOW", "UNKNOWN", False),
    # changed: a note in pure English or pure ASCII after a bold action word. No rule
    # without a word list can tell it from a longer English word ("**Sell**-off").
    ("最终建议：不建议**BUY**-limit", "UNKNOWN", True),
    ("最终建议：**SELL**-exit", "UNKNOWN", True),
    ("**BUY**-to-cover", "UNKNOWN", True),
    ("**BUY**-T+1", "UNKNOWN", True),
    # changed, and the price of it (TRADEOFF_TEXTS): a pure-ASCII note, an ASCII
    # character, then words that give the 3-layer semantics a direction — the decision
    # path answers UNKNOWN while the semantics still read SELL. Before this card both
    # read SELL.
    ("最终建议：**SELL**-exit(减仓离场)", "UNKNOWN", True),
    # a bold action word whose hyphen introduces its explanation (round-2 review): the
    # hyphen continues the word only before an ASCII letter, and only when the ASCII run
    # is not followed by a Chinese character; these read exactly as before this card
    ("建议：**SELL**-退出", "SELL", False),
    ("最终建议：**SELL**-减仓离场", "SELL", False),
    ("**BUY**-限价", "BUY", False),
    ("最终建议：**BUY**-分批", "BUY", False),
    ("**最终交易决策：**SELL**-离场（已持仓按减仓处理）**", "SELL", False),
    ("建议：**SELL** — 退出", "SELL", False),
    ("建议：**SELL**（退出）", "SELL", False),
    ("建议：SELL - 退出", "SELL", False),
    # round-3 review: the explanation begins with a digit, or with an ASCII letter and
    # goes on in Chinese — read exactly as before this card
    ("最终建议：**SELL**-5%止损", "SELL", False),
    ("**BUY**2成仓", "BUY", False),
    ("建议：**SELL**5%止损", "SELL", False),
    ("最终建议：**BUY**-20日线上方分批", "BUY", False),
    ("**HOLD**-3个月", "HOLD", False),
    ("最终建议：**SELL**-ATR止损", "SELL", False),
    ("**BUY**-MA20上方", "BUY", False),
    ("动作：**BUY**-A股", "BUY", False),
    ("**HOLD**-Q3财报后", "HOLD", False),
    ("最终建议：**SELL**-5%止损，减仓离场", "SELL", False),
    ("## 风控结论\n**最终交易决策：**SELL**-ATR止损（已持仓按减仓处理）**", "SELL", False),
    ("最终建议：**SELL**-exit，减仓离场", "SELL", False),
    ("最终建议：不建议**BUY**-MA20追入", "HOLD", False),
    ("最终建议：不建议**BUY**-2成仓追高", "HOLD", False),
    # known weakness, older than this card: without the bold and without a space the
    # same line is not read at all
    ("建议：SELL-退出", "UNKNOWN", False),
    ("建议：SELL-5%止损", "UNKNOWN", False),
    ("**Sell**", "SELL", False),
    ("**Buy**", "BUY", False),
    # negation and condition constraints
    ("不建议买入", "HOLD", False),
    ("暂不买入，等待回调", "HOLD", False),
    ("若放量突破则买入", "BUY", False),
    ("回调后可考虑买入", "BUY", False),
    ("最终建议：买入", "BUY", False),
    ("建议买入；但不追高", "BUY", False),
    ("不建议追高买入，回调后条件建仓", "BUY", False),
    # known weakness, older than this card: the decision path reads the sell action,
    # the 3-layer semantics read the bullish direction (偏多/HOLD/BUY)
    ("长期看多，但当前建议减持", "SELL", False),
    ("不建议强烈买入", "HOLD", False),
    ("强烈买入意愿升温", "UNKNOWN", False),
    ("最终评级：不建议买入", "HOLD", False),
    ("最终评级：不宜买入", "HOLD", False),
    ('分析师称"**买入**"', "UNKNOWN", False),
    ("所谓**买入**时机未到", "UNKNOWN", False),
    ("不建议**买入**", "HOLD", False),
    ("**不建议买入**", "HOLD", False),
]
CHANGED_CASES = [case for case in RATING_CASES if case[2]]
CHANGED_TEXTS = {text for text, _, changed in RATING_CASES if changed}
# Rows that lock a wrong or self-contradicting reading older than this card. They are
# in the table so that the card is seen not to touch them; they are not approvals.
KNOWN_WEAK_TEXTS = {
    "建议：SELL-退出",  # a real action that is not read (fail-closed)
    "建议：SELL-5%止损",  # the same line without the bold is not read either
    "前期建议买入。\n最终评级：卖出",  # reads the earlier buy although the final rating is a sell
    "长期看多，但当前建议减持",  # decision SELL, 3-layer semantics 偏多/HOLD/BUY
}
# This card's accepted trade-off, pinned: rows where the decision path and the 3-layer
# semantics disagree because of it. Telling the note from a longer English word would
# take a word list; the real conclusions contain neither.
TRADEOFF_TEXTS = {"最终建议：**SELL**-exit(减仓离场)"}
# The class the lookahead removes after a keyword: one or two closing asterisks, then a
# letter or underscore, or "-" and an ASCII letter run that is not followed by a non-ASCII
# character. Shared by the table's self-check and the character-by-character comparison.
REMOVED_AFTER_KEYWORD = re.compile(r"^\*{1,2}(?:[A-Z_]|-[A-Z][A-Z0-9]*(?![A-Z0-9])(?![^\x00-\x7F]))")


def _after_keyword(text: str) -> str:
    """The text after the first standalone English action word, upper-cased."""
    match = re.search(r"(?<![A-Za-z0-9_-])(?:BUY|SELL|HOLD)", text, re.IGNORECASE)
    assert match, text
    return text[match.end():].upper()


# Action words whose hyphen or bracket introduces the explanation; unchanged by this card
HYPHEN_EXPLANATION_TEXTS = (
    "建议：**SELL**-退出",
    "最终建议：**SELL**-减仓离场",
    "**BUY**-限价",
    "最终建议：**BUY**-分批",
    "**最终交易决策：**SELL**-离场（已持仓按减仓处理）**",
    "建议：**SELL** — 退出",
    "建议：**SELL**（退出）",
    "建议：SELL - 退出",
)
# Round-3 review: the explanation begins with a digit, or with an ASCII letter and goes on
# in Chinese; unchanged by this card
ASCII_EXPLANATION_TEXTS = (
    "最终建议：**SELL**-5%止损",
    "**BUY**2成仓",
    "建议：**SELL**5%止损",
    "最终建议：**BUY**-20日线上方分批",
    "**HOLD**-3个月",
    "最终建议：**SELL**-ATR止损",
    "**BUY**-MA20上方",
    "动作：**BUY**-A股",
    "**HOLD**-Q3财报后",
    "最终建议：**SELL**-5%止损，减仓离场",
    "## 风控结论\n**最终交易决策：**SELL**-ATR止损（已持仓按减仓处理）**",
    "最终建议：**SELL**-exit，减仓离场",
    "最终建议：不建议**BUY**-MA20追入",
    "最终建议：不建议**BUY**-2成仓追高",
)
EXPLANATION_TEXTS = HYPHEN_EXPLANATION_TEXTS + ASCII_EXPLANATION_TEXTS


def _ids(cases):
    return [text for text, _, _ in cases]


@pytest.mark.parametrize("text, expected, _changed", RATING_CASES, ids=_ids(RATING_CASES))
def test_rating_table(text, expected, _changed):
    # has_position=None and True are the paths that reach the keyword classifier;
    # a flat account maps a bare keyword to HOLD/WAIT before classification.
    assert _extract_decision_keyword(text, has_position=None) == expected
    assert _extract_decision_keyword(text, has_position=True) == expected


class TestTheTableItself:
    def test_covers_the_strings_the_card_named(self):
        texts = [text for text, _, _ in RATING_CASES]
        for named in ("**Sell**-off", "最终评级：买入", "最终评级：卖出", "强烈买入", "清仓", "不建议买入", "最终建议：买入"):
            assert any(named in text for text in texts), named
        assert len(RATING_CASES) >= 16

    def test_only_the_english_rows_behind_closing_asterisks_change(self):
        assert CHANGED_TEXTS == {
            "建议：**Sell**-off risk remains elevated",
            "**Buy**back announced",
            "SELL*condition",
            "最终建议：不建议**BUY**-limit",
            "最终建议：**SELL**-exit",
            "**BUY**-to-cover",
            "**BUY**-T+1",
            "最终建议：**SELL**-exit(减仓离场)",
        }
        # every changed row sits in the class the lookahead removes: a longer English
        # word, or a note in pure ASCII that no rule without a word list can tell from it
        assert all(REMOVED_AFTER_KEYWORD.match(_after_keyword(text)) for text in CHANGED_TEXTS)
        # an action word followed by its explanation never sits in that class
        for text in EXPLANATION_TEXTS:
            assert not REMOVED_AFTER_KEYWORD.match(_after_keyword(text)), text
        # the trade-off rows are changed rows
        assert TRADEOFF_TEXTS <= CHANGED_TEXTS

    def test_negation_and_condition_rows_keep_their_results(self):
        for text, expected, changed in RATING_CASES:
            if not any(word in text for word in ("不建议", "不宜", "暂不", "若", "回调后", "没有", "无法")):
                continue
            if changed:
                # the one exception: the negated word is no longer read at all, so the
                # line is no longer an explicit instruction to stay out
                assert expected == "UNKNOWN", text

    def test_known_weak_rows_are_marked_and_untouched(self):
        # They lock readings older than this card so that it is seen not to touch
        # them; the expectations are not approvals.
        by_text = {text: changed for text, _, changed in RATING_CASES}
        assert KNOWN_WEAK_TEXTS <= by_text.keys()
        assert not any(by_text[text] for text in KNOWN_WEAK_TEXTS)
        # every row on which the decision path and the 3-layer semantics disagree
        # has to be marked
        for text, _expected, _changed in RATING_CASES:
            for has_position in (None, True):
                keyword = _extract_decision_keyword(text, has_position=has_position)
                semantics = _extract_decision_semantics(text, has_position=has_position).decision
                # the keyword path answers UNKNOWN when it reads no action
                if semantics != keyword and not (semantics == "HOLD" and keyword == "UNKNOWN"):
                    assert text in KNOWN_WEAK_TEXTS or text in TRADEOFF_TEXTS, (has_position, text)

    def test_the_known_weak_rows_show_the_weakness(self):
        # the decision path reads the sell action, the 3-layer semantics the bullish direction
        assert _extract_decision_keyword("长期看多，但当前建议减持") == "SELL"
        assert _extract_decision_semantics("长期看多，但当前建议减持").decision == "BUY"
        # the final rating is a sell; the earlier buy is read instead
        assert _extract_decision_keyword("前期建议买入。\n最终评级：卖出") == "BUY"
        # a real action that is not read at all
        assert _extract_decision_keyword("建议：SELL-退出") == "UNKNOWN"
        assert _extract_decision_keyword("建议：SELL-5%止损") == "UNKNOWN"


class TestTheChangedRowsReadNoActionAnywhere:
    @pytest.mark.parametrize("text", sorted(CHANGED_TEXTS - TRADEOFF_TEXTS), ids=sorted(CHANGED_TEXTS - TRADEOFF_TEXTS))
    def test_semantics_agree_with_the_decision(self, text):
        for has_position in (None, True, False):
            semantics = _extract_decision_semantics(text, has_position=has_position)
            assert semantics.execution_action in {"HOLD", "WAIT"}, (has_position, semantics.execution_action)
            # the keyword path answers UNKNOWN when it reads no action; a flat account maps that to HOLD
            assert _extract_decision_keyword(text, has_position=has_position) == ("HOLD" if has_position is False else "UNKNOWN")

    @pytest.mark.parametrize("text", sorted(TRADEOFF_TEXTS), ids=sorted(TRADEOFF_TEXTS))
    def test_the_trade_off_row_disagrees_with_the_semantics(self, text):
        # the documented price: no action on the decision path, SELL on the semantics path
        for has_position in (None, True):
            assert _extract_decision_keyword(text, has_position=has_position) == "UNKNOWN"
            assert _extract_decision_semantics(text, has_position=has_position).decision == "SELL"
        assert _extract_decision_keyword(text, has_position=False) == "HOLD"


class TestActionWordFollowedByItsExplanationStillReadsAsAction:
    """Rounds 2 and 3: looking through the closing asterisks must not swallow a real
    action word followed by its explanation — after a hyphen, right after the asterisks,
    beginning with a digit or an ASCII letter."""

    @pytest.mark.parametrize("text", EXPLANATION_TEXTS, ids=EXPLANATION_TEXTS)
    def test_decision_and_the_three_layers_agree(self, text):
        expected = {t: e for t, e, _ in RATING_CASES}[text]
        for has_position in (None, True):
            semantics = _extract_decision_semantics(text, has_position=has_position)
            assert _extract_decision_keyword(text, has_position=has_position) == expected
            assert semantics.decision == expected, (has_position, semantics)
        # a flat account may not act on it; the direction is still read
        assert _extract_decision_keyword(text, has_position=False) == "HOLD"
        assert _extract_decision_semantics(text, has_position=False).decision == expected


def _final_decision(model_body: str, trader_plan: str = "最终交易决策：BUY") -> str:
    """Assemble the text the way the risk manager does: body, then the diagnostics block."""
    check = build_trade_quality_check(
        user_context={"current_position": 0}, investment_plan="方案", trader_plan=trader_plan, final_decision=model_body
    )
    summary = _format_visible_execution_summary(
        trade_quality_check=check, gate={"passed": True, "failures": []},
        position_status="no_position", buy_level=0, risk_level=0,
    )
    return model_body + "\n\n" + MARKER + "\n" + format_trade_quality_check(check) + "\n\n" + summary


class TestRatingsAndBoldWordsStillPassTheGates:
    """Not recognised today; these hold the line if someone recognises them later."""

    def test_generated_system_action_wins(self):
        text = _final_decision("最终评级：买入")
        assert "- 系统动作：" in text and "WAIT" in text
        assert _extract_decision_keyword(text, has_position=None) == "HOLD"

    def test_truncated_plan_still_wins(self):
        text = _final_decision("强烈买入", trader_plan="最终交易决策：BUY" + TRUNCATED_NOTICE)
        assert "- 系统动作：WAIT/等待人工复核" in text
        assert _extract_decision_keyword(text, has_position=None) == "HOLD"

    def test_gate_failure_holds(self):
        assert _extract_decision_keyword("Strong Action Gate：未通过\n**买入**", has_position=None) == "HOLD"

    @pytest.mark.parametrize("text", ["最终评级：买入", "强烈买入", "**买入**"])
    def test_flat_account_waits(self, text):
        assert _extract_decision_keyword(text, has_position=False) == "HOLD"

    def test_verdict_direction_beats_prose(self):
        text = '<!-- VERDICT: {"direction": "中性"} -->\n最终评级：买入'
        assert _extract_decision_keyword(text, has_position=None) == "HOLD"


# (snippet, keyword, start offsets of the real occurrences)
ASCII_BOUNDARY_CASES = [
    ("建议：**Sell**-off risk remains elevated", "SELL", []),
    ("**Buy**back announced", "BUY", []),
    ("SELL*condition", "SELL", []),
    ("SELL**-off", "SELL", []),
    ("sell-side rating", "SELL", []),
    ("buyback", "BUY", []),
    ("BUY-WINDOW", "BUY", []),
    ("a-SELL", "SELL", []),
    ("SELL and SELL", "SELL", [0, 9]),
    ("**Sell**", "SELL", [2]),
    ("**Buy**", "BUY", [2]),
    ("SELL** risk", "SELL", [0]),
    ("SELL**", "SELL", [0]),
    ("**SELL**-退出", "SELL", [2]),
    ("SELL*-退出", "SELL", [0]),
    ("**BUY**-limit", "BUY", []),
    ("**SELL**-exit now", "SELL", []),
    ("**BUY**-T+1", "BUY", []),
    ("**SELL**-ATR止损", "SELL", [2]),
    ("**BUY**2成仓", "BUY", [2]),
    ("**SELL**-5%止损", "SELL", [2]),
    ("**SELL**-exit，减仓", "SELL", [2]),
    ("建议：SELL-退出", "SELL", []),
]


@pytest.mark.parametrize("snippet, keyword, starts", ASCII_BOUNDARY_CASES, ids=[c[0] for c in ASCII_BOUNDARY_CASES])
def test_ascii_keyword_boundaries(snippet, keyword, starts):
    # Closing asterisks are looked through, not consumed: "**Sell**" is SELL,
    # "**Sell**-off" is a longer word, "**SELL**-退出" is still SELL.
    assert [start for start, _ in _iter_keyword_occurrences(snippet.upper(), keyword)] == starts


class TestTheLookaheadOnlyRemovesMatchesBehindClosingAsterisks:
    """Compared with the pattern before this card, character by character: no match is
    added, and the only matches removed are keyword + one or two asterisks + a letter or
    underscore, or + "-" and an ASCII letter run that is not followed by a non-ASCII
    character."""

    PREFIXES = ("", " ", "：", "**", "退", "**最终交易决策：**", "A", "-", "_", "0")
    SUFFIX_CHARS = "*-_Aa0退，()+"
    REMOVED = REMOVED_AFTER_KEYWORD
    LONGER_SUFFIXES = (
        "***-off", "***-退出", "**-OFF", "**-退出", "-off", "-退出", "** -off",
        "-ATR止损", "-MA20上方", "5%止损", "2成仓", "-Q3财报后", "-T+1", "-to-cover now", "-exit，减仓",
    )

    def _compare(self, keyword, prefix, suffix):
        text = prefix + keyword + suffix
        before = re.compile(rf"(?<![A-Z0-9_-]){keyword}(?![A-Z0-9_-])").finditer(text.upper())
        old = [match.start() for match in before]
        new = [start for start, _ in _iter_keyword_occurrences(text, keyword)]
        assert set(new) <= set(old), (keyword, prefix, suffix)
        removed = bool(old) and not new
        assert removed == (bool(old) and bool(self.REMOVED.match(suffix.upper()))), (keyword, prefix, suffix)

    def test_every_suffix_up_to_three_characters(self):
        for keyword in ("BUY", "SELL", "HOLD"):
            for prefix in self.PREFIXES:
                for length in range(4):
                    for chars in itertools.product(self.SUFFIX_CHARS, repeat=length):
                        self._compare(keyword, prefix, "".join(chars))

    @pytest.mark.parametrize("suffix", LONGER_SUFFIXES)
    def test_longer_suffixes(self, suffix):
        for keyword in ("BUY", "SELL", "HOLD"):
            for prefix in ("", "**", "退"):
                self._compare(keyword, prefix, suffix)


class TestHistoryWithoutCurrent:
    def test_drops_the_last_argument_when_it_is_the_current_response(self):
        history = "Bull Analyst: 多头第一条\nBear Analyst: 空头最新一条"
        assert history_without_current(history, "Bear Analyst: 空头最新一条") == "Bull Analyst: 多头第一条"

    def test_first_round_leaves_an_empty_history(self):
        assert history_without_current("Bull Analyst: 多头第一条", "Bull Analyst: 多头第一条") == ""

    def test_no_current_response_leaves_the_history_alone(self):
        assert history_without_current("Bull Analyst: 多头第一条", "") == "Bull Analyst: 多头第一条"
        assert history_without_current(None, None) == ""

    def test_current_response_that_is_not_the_tail_leaves_the_history_alone(self):
        history = "Bull Analyst: 多头第一条\nBear Analyst: 空头最新一条"
        assert history_without_current(history, "Bull Analyst: 多头第一条") == history

    def test_a_match_that_begins_mid_line_is_not_the_current_response(self):
        history = "Bull Analyst: 认同空头最新一条"
        assert history_without_current(history, "空头最新一条") == history

    def test_trailing_whitespace_is_tolerated(self):
        assert history_without_current("Bull Analyst: 多头第一条\nBear Analyst: 空头最新一条\n\n", "Bear Analyst: 空头最新一条") == "Bull Analyst: 多头第一条"


def _run_researcher(module_name: str, factory_name: str, debate_state: dict, config: dict):
    """Run the real researcher node with a fake model: the prompt it rendered and the state it returned."""
    module = importlib.import_module(f"tradingagents.agents.researchers.{module_name}")
    captured = []

    class _FakeLLM:
        async def astream(self, prompt):
            captured.append(prompt)
            yield MagicMock(content="本轮发言")

    class _Memory:
        def get_memories(self, *_args, **_kwargs):
            return []

    state = {
        "investment_debate_state": dict(debate_state),
        "market_report": "", "sentiment_report": "",
        "news_report": "", "fundamentals_report": "",
        "volume_price_report": "",
        "horizon": "medium",
        "user_intent": {},
    }
    with patch(f"tradingagents.agents.researchers.{module_name}.get_config", return_value=config):
        node = getattr(module, factory_name)(_FakeLLM(), _Memory())
        result = asyncio.run(node(state))
    assert len(captured) == 1
    return captured[0], result["investment_debate_state"]


def _render_researcher_prompt(module_name: str, factory_name: str, debate_state: dict) -> str:
    # the production prompt language; without it the node falls back to the English template
    prompt, _ = _run_researcher(module_name, factory_name, debate_state, {"account_capability": {"can_short": False}, "prompt_language": "zh"})
    return prompt


def _debate_state(history: str, current_response: str) -> dict:
    return {
        "history": history, "current_response": current_response,
        "claims": [], "focus_claim_ids": [],
        "unresolved_claim_ids": [], "round_summary": "",
        "round_goal": "", "count": 2,
    }


class TestResearcherPromptShowsEachArgumentOnce:
    BULL_FIRST = "Bull Analyst: 多头第一条"
    BEAR_LAST = "Bear Analyst: 空头最新一条"
    # (module, factory, history, current_response, English header of the current response)
    NODES = [
        ("bull_researcher", "create_bull_researcher", f"{BULL_FIRST}\n{BEAR_LAST}", BEAR_LAST, "Last bear response:"),
        ("bear_researcher", "create_bear_researcher", BULL_FIRST, BULL_FIRST, "Last bull response:"),
    ]

    def test_bull_prompt(self):
        # update_debate_state_with_payload appended the bear's argument to the
        # history and stored it as current_response; the prompt shows both.
        prompt = _render_researcher_prompt(
            "bull_researcher", "create_bull_researcher",
            _debate_state(f"{self.BULL_FIRST}\n{self.BEAR_LAST}", self.BEAR_LAST),
        )
        assert prompt.count("空头最新一条") == 1
        assert prompt.count("多头第一条") == 1

    def test_bear_prompt(self):
        prompt = _render_researcher_prompt("bear_researcher", "create_bear_researcher", _debate_state(self.BULL_FIRST, self.BULL_FIRST))
        assert prompt.count("多头第一条") == 1

    def test_the_history_placeholder_no_longer_carries_the_current_response(self):
        prompt = _render_researcher_prompt(
            "bull_researcher", "create_bull_researcher",
            _debate_state(f"{self.BULL_FIRST}\n{self.BEAR_LAST}", self.BEAR_LAST),
        )
        history_at = prompt.index("辩论历史:")
        current_at = prompt.index("上轮空头观点:")
        assert history_at < current_at
        assert prompt[history_at:current_at].count(self.BEAR_LAST) == 0
        assert prompt[current_at:].count(self.BEAR_LAST) == 1

    @pytest.mark.parametrize("module_name, factory_name, history, current, last_header", NODES, ids=[node[0] for node in NODES])
    def test_english_template_shows_it_once_too(self, module_name, factory_name, history, current, last_header):
        prompt, _ = _run_researcher(
            module_name, factory_name, _debate_state(history, current),
            {"account_capability": {"can_short": False}},
        )
        assert "Debate history:" in prompt and last_header in prompt
        assert prompt.count(current) == 1

    def test_first_round_renders_with_an_empty_history(self):
        prompt = _render_researcher_prompt("bull_researcher", "create_bull_researcher", _debate_state("", ""))
        assert "辩论历史:" in prompt and "上轮空头观点:" in prompt
        assert "空头最新一条" not in prompt

    @pytest.mark.parametrize("module_name, factory_name, history, current, _last_header", NODES, ids=[node[0] for node in NODES])
    def test_the_node_still_returns_the_full_history(self, module_name, factory_name, history, current, _last_header):
        # Only the prompt is deduplicated: the state keeps every argument.
        _, returned = _run_researcher(
            module_name, factory_name, _debate_state(history, current),
            {"account_capability": {"can_short": False}, "prompt_language": "zh"},
        )
        assert returned["history"].startswith(history + "\n")
        assert "本轮发言" in returned["history"]
        assert returned["current_response"].endswith("本轮发言")
