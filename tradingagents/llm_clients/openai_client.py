import logging
import os
import time
from json import JSONDecodeError
from typing import Any, Optional

from langchain_core.messages import AIMessageChunk
from langchain_openai import ChatOpenAI

_logger = logging.getLogger(__name__)

from .base_client import BaseLLMClient
from .model_catalog import canonicalize_deepseek_model
from .rate_limiter import invoke_with_retry, ainvoke_with_retry, astream_with_retry
from .validators import validate_model

# [UPSTREAM-1208-003] llm_resilience 输出被截断的检测与标注。
# finish_reason 取到这几个值都表示撞到了长度上限：OpenAI/DeepSeek/智谱的 length、
# Anthropic 风格的 max_tokens、智谱旧接口的 token_limit。
_TRUNCATED_FINISH_REASONS = frozenset({"length", "max_tokens", "token_limit"})
# 直接写进正文：下游拿到的都是正文文本，写在这里标注才会进报告。
# 措辞避开报告解析用到的关键词（数据不足、门禁、置信度、买卖方向等）。
TRUNCATED_NOTICE = "\n\n【输出被截断】模型输出达到长度上限，到这里中断，后面没有写完；以上内容不是完整结论。"

# [UPSTREAM-1215-003] stream_gap_flags 流在结束标记之前干净地断开。
# 库在连接于 [DONE] 之前关闭时不报错，流里一次 finish_reason 都没出现。两次真实调用的
# 原始流（docs/task_runs/UPSTREAM-1215-003-20261215-190318/live-stream-samples/）证明下面
# 两个提供方正常结束时一定在最后一个数据分片上发 finish_reason，所以对它们“流正常结束
# 却没有 finish_reason”就是连接在模型写完之前断开。没有样本的提供方不标注、只打
# WARNING。范围按 base_url 判断，不按模型名。措辞同样避开报告解析用到的关键词。
INTERRUPTED_NOTICE = "\n\n【输出中断】连接在模型写完之前断开，后面没有写完；以上内容不是完整结论。"
_INTERRUPTION_FLAG_BASE_URLS = (
    "https://open.bigmodel.cn/api/coding/paas/v4",
    "https://api.deepseek.com",
)


def _flags_interruption(base_url: Any) -> bool:
    """Whether a stream that ended without any finish_reason gets INTERRUPTED_NOTICE."""
    if not isinstance(base_url, str):
        return False
    normalized = base_url.strip().lower()
    return any(
        normalized == known or normalized.startswith(known + "/")
        for known in _INTERRUPTION_FLAG_BASE_URLS
    )


def _log_interruption(model: Any, base_url: Any, has_text: bool, marked: bool) -> None:
    if marked:
        tail = "已在正文末尾标注"
    elif not has_text:
        tail = "未在正文标注（正文为空）"
    else:
        tail = "未在正文标注（该地址不在启用范围内）"
    _logger.warning(
        f"[LLM Interruption] model={model} base_url={base_url}: 流在出现 finish_reason 之前结束，{tail}"
    )


def _is_truncated(finish_reason: Any) -> bool:
    if not isinstance(finish_reason, str):
        return False
    return finish_reason.strip().lower() in _TRUNCATED_FINISH_REASONS


def _log_truncation(model: Any, finish_reason: Any, marked: bool) -> None:
    tail = "已在正文末尾标注" if marked else "未在正文标注（正文为空或不是纯文本）"
    _logger.warning(
        f"[LLM Truncation] model={model} finish_reason={finish_reason}: 输出被截断，{tail}"
    )


def _mark_truncated(message: Any, model: Any) -> None:
    """Flag a truncated answer in the message text so it is never taken for a complete one.

    An answer with no text at all (the model spent its whole output budget on
    reasoning) is left empty on purpose: a notice-only body would be read
    downstream as a real report, e.g. as a neutral vote in the research consensus.
    """
    metadata = getattr(message, "response_metadata", None)
    finish_reason = metadata.get("finish_reason") if isinstance(metadata, dict) else None
    if not _is_truncated(finish_reason):
        return
    content = getattr(message, "content", None)
    marked = isinstance(content, str) and bool(content)
    _log_truncation(model, finish_reason, marked)
    if marked:
        message.content = content + TRUNCATED_NOTICE


class UnifiedChatOpenAI(ChatOpenAI):
    """ChatOpenAI subclass that strips incompatible params for certain models."""

    def __init__(self, **kwargs):
        # 彻底移除重试参数，由构造函数统一控制
        kwargs.pop("response_parse_retries", None)
        kwargs.pop("response_parse_retry_delay", None)

        model = kwargs.get("model") or kwargs.get("model_name", "")
        base_url = kwargs.get("base_url")

        # LOG_LEVEL=DEBUG 时开启 LangChain verbose，打印完整的 LLM 请求和响应
        if os.environ.get("LOG_LEVEL", "").upper() == "DEBUG":
            kwargs["verbose"] = True

        # 1. Reasoning models (O1 etc) typically don't support temperature
        if self._is_reasoning_model(model):
            kwargs.pop("temperature", None)
            kwargs.pop("top_p", None)

        # 2. Moonshot (Kimi) models often strictly require temperature=1
        if self._is_moonshot_model(model, base_url):
            kwargs["temperature"] = 1

        super().__init__(**kwargs)

    def invoke(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        """Invoke with retry + concurrency control via rate_limiter."""
        result = invoke_with_retry(self, input, config=config, **kwargs)
        _mark_truncated(result, self.model_name)
        if _logger.isEnabledFor(logging.DEBUG):
            content = result.content if hasattr(result, "content") else str(result)
            _logger.debug(f"[LLM Response] model={self.model_name} length={len(content)}\n{content}")
        return result

    async def ainvoke(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        """Async invoke with retry + concurrency control via rate_limiter."""
        result = await ainvoke_with_retry(self, input, config=config, **kwargs)
        _mark_truncated(result, self.model_name)
        if _logger.isEnabledFor(logging.DEBUG):
            content = result.content if hasattr(result, "content") else str(result)
            _logger.debug(f"[LLM Response] model={self.model_name} length={len(content)}\n{content}")
        return result

    # [UPSTREAM-1208-003] llm_resilience
    async def astream(self, input: Any, config: Any = None, **kwargs: Any) -> Any:
        """Stream with the same retry policy for errors raised before the first chunk.

        Every agent consumes the model through astream, so this is where retry
        and truncation flagging have to live as well. A truncated answer that
        wrote some text gets one extra chunk carrying TRUNCATED_NOTICE, which
        the agents append to their report text like any other chunk. One that
        wrote nothing stays empty (see _mark_truncated). An answer whose stream
        ended without any finish_reason gets INTERRUPTED_NOTICE on the
        providers listed in _INTERRUPTION_FLAG_BASE_URLS, and a WARNING elsewhere.
        """
        finish_reason = None
        last_metadata: dict = {}
        has_text = False
        async for chunk in astream_with_retry(self, input, config=config, **kwargs):
            metadata = getattr(chunk, "response_metadata", None)
            if isinstance(metadata, dict):
                if metadata.get("finish_reason"):
                    finish_reason = metadata["finish_reason"]
                last_metadata.update(metadata)
            if getattr(chunk, "content", None):
                has_text = True
            yield chunk
        if _is_truncated(finish_reason):
            _log_truncation(self.model_name, finish_reason, has_text)
            if has_text:
                # Keep the last chunk's metadata: agents read the actual model name off the last chunk.
                yield AIMessageChunk(content=TRUNCATED_NOTICE, response_metadata=dict(last_metadata))
        elif finish_reason is None:
            # [UPSTREAM-1215-003] stream_gap_flags: nothing in the stream said how the
            # answer ended. The library raises nothing when a provider closes the
            # connection before [DONE], so a missing finish_reason is the only signal.
            base_url = self.openai_api_base
            flagged = has_text and _flags_interruption(base_url)
            _log_interruption(self.model_name, base_url, has_text, flagged)
            if flagged:
                yield AIMessageChunk(content=INTERRUPTED_NOTICE, response_metadata=dict(last_metadata))

    @staticmethod
    def _is_reasoning_model(model: str) -> bool:
        """Check if model is a reasoning model."""
        model_lower = str(model).lower()
        return (
            model_lower.startswith("o1")
            or model_lower.startswith("o3")
            or "gpt-5" in model_lower
            or "-r1" in model_lower
            or "thinking" in model_lower
            or "reasoning" in model_lower
            or model_lower == "deepseek-flash"
            or model_lower.startswith("deepseek-v4-")
            or "reasoner" in model_lower  # deepseek-reasoner
        )

    @staticmethod
    def _is_moonshot_model(model: str, base_url: Optional[str] = None) -> bool:
        """Check if model or base_url is from Moonshot (Kimi)."""
        m = str(model).lower()
        b = (base_url or "").lower()
        return "moonshot" in m or "kimi" in m or "moonshot" in b or "kimi" in b


class OpenAIClient(BaseLLMClient):
    """Client for OpenAI, Ollama, OpenRouter, and xAI providers."""

    def __init__(
        self,
        model: str,
        base_url: Optional[str] = None,
        provider: str = "openai",
        **kwargs,
    ):
        model = canonicalize_deepseek_model(model, base_url)
        super().__init__(model, base_url, **kwargs)
        self.provider = provider.lower()

    def get_llm(self) -> Any:
        """Return configured ChatOpenAI instance with retry + concurrency control."""
        llm_kwargs = {"model": self.model}

        if not UnifiedChatOpenAI._is_reasoning_model(self.model):
            llm_kwargs["temperature"] = self.kwargs.get("temperature", 0)

        # ── 稳定性配置 ──
        # 1. 禁用 LangChain 内置重试：由 rate_limiter 统一控制重试策略
        llm_kwargs["max_retries"] = 0

        # 2. 超长超时：默认 300 秒，给足推理模型思考时间
        llm_kwargs["timeout"] = self.kwargs.get("timeout", 300.0)

        target_url = self.base_url or "https://api.openai.com/v1"
        if self.provider == "xai": target_url = "https://api.x.ai/v1"
        elif self.provider == "openrouter": target_url = "https://openrouter.ai/api/v1"
        elif self.provider == "ollama": target_url = "http://localhost:11434/v1"

        print(f"[LLM Client] Init {self.provider} ({self.model}) at {target_url} (Retries=rate_limiter, Timeout={llm_kwargs['timeout']}s)")

        if self.provider == "xai":
            llm_kwargs["base_url"] = "https://api.x.ai/v1"
            api_key = os.environ.get("XAI_API_KEY")
            if api_key: llm_kwargs["api_key"] = api_key
        elif self.provider == "openrouter":
            llm_kwargs["base_url"] = "https://openrouter.ai/api/v1"
            api_key = os.environ.get("OPENROUTER_API_KEY")
            if api_key: llm_kwargs["api_key"] = api_key
        elif self.provider == "ollama":
            llm_kwargs["base_url"] = "http://localhost:11434/v1"
            llm_kwargs["api_key"] = "ollama"
        elif self.base_url:
            llm_kwargs["base_url"] = self.base_url
            # For custom OpenAI-compatible endpoints (e.g. Zhipu), read TA_API_KEY
            api_key = os.environ.get("TA_API_KEY") or os.environ.get("OPENAI_API_KEY")
            if api_key:
                llm_kwargs["api_key"] = api_key

        # Pass remaining keys
        for key in ("api_key", "callbacks", "reasoning_effort"):
            if key in self.kwargs:
                llm_kwargs[key] = self.kwargs[key]

        return UnifiedChatOpenAI(**llm_kwargs)

    def validate_model(self) -> bool:
        return validate_model(self.provider, self.model)
