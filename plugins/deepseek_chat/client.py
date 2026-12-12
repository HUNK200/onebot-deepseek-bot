"""DeepSeek 客户端：超时、重试、空回复处理、用量统计。

不依赖 NoneBot，可单独用：
    client = DeepSeekClient(api_key="sk-...")
    result = await client.chat([{"role": "user", "content": "你好"}])
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Sequence

logger = logging.getLogger("deepseek_chat.client")

DEFAULT_BASE_URL = "https://api.deepseek.com"

Message = dict[str, str]
CreateFn = Callable[..., Awaitable[Any]]


class DeepSeekError(RuntimeError):
    """调用模型失败。"""


class DeepSeekTimeout(DeepSeekError):
    """超时（已重试完）。"""


class DeepSeekEmptyReply(DeepSeekError):
    """模型返回了空内容。"""


@dataclass(slots=True)
class ChatResult:
    text: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str = ""

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


def _retryable(exc: BaseException) -> bool:
    """429 / 5xx / 网络错误 / 超时可以重试；其余（401/400/402）不重试。"""
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    if name in {
        "APITimeoutError",
        "APIConnectionError",
        "RateLimitError",
        "InternalServerError",
        "APIStatusError",
    }:
        if status is None:
            return name != "APIStatusError"
        return status == 429 or 500 <= status < 600
    return isinstance(status, int) and (status == 429 or 500 <= status < 600)


def default_create(api_key: str, base_url: str, timeout: float) -> CreateFn:
    try:
        from openai import AsyncOpenAI
    except ImportError as exc:  # pragma: no cover
        raise DeepSeekError("缺少依赖：pip install openai") from exc

    client = AsyncOpenAI(
        api_key=api_key,
        base_url=base_url,
        timeout=timeout,
        max_retries=0,  # 重试由本类控制，便于记录日志与退避
    )
    return client.chat.completions.create


class DeepSeekClient:
    def __init__(
        self,
        *,
        api_key: str = "",
        base_url: str = DEFAULT_BASE_URL,
        model: str = "deepseek-flash",
        temperature: float = 1.3,
        max_tokens: int = 800,
        timeout: float = 60.0,
        max_retries: int = 2,
        disable_thinking: bool = True,
        create: CreateFn | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        backoff_base: float = 1.0,
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.disable_thinking = disable_thinking
        self._sleep = sleep
        self._backoff_base = backoff_base

        # 故意不在构造时抛错：让插件能正常加载，配置缺失时在真正调用时才给出提示，
        # 否则 NoneBot 会因插件导入失败而完全跳过它。
        self._missing_reason = ""
        self._create: CreateFn | None
        if create is not None:
            self._create = create
        elif not api_key:
            self._missing_reason = "缺少 DEEPSEEK_API_KEY"
            self._create = None
        else:
            self._create = default_create(api_key, base_url, timeout)

    @property
    def configured(self) -> bool:
        """是否具备调用条件（有 key 或注入了 create）。"""
        return self._create is not None

    async def chat(
        self,
        messages: Sequence[Message],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> ChatResult:
        if self._create is None:
            raise DeepSeekError(self._missing_reason or "模型客户端未初始化")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": self.temperature if temperature is None else temperature,
            "max_tokens": self.max_tokens if max_tokens is None else max_tokens,
            "stream": False,
        }
        if self.disable_thinking:
            # 2026 版 API 默认开启思考模式，群聊场景要关掉：更快、更省 token
            payload["extra_body"] = {"thinking": {"type": "disabled"}}

        last_error: BaseException | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = await asyncio.wait_for(
                    self._create(**payload), timeout=self.timeout
                )
            except asyncio.TimeoutError as exc:
                last_error = DeepSeekTimeout(f"请求超时（{self.timeout}s）")
                last_error.__cause__ = exc
                logger.warning("第 %d 次调用超时", attempt + 1)
            except Exception as exc:  # noqa: BLE001
                if not _retryable(exc):
                    raise DeepSeekError(f"调用失败：{exc}") from exc
                last_error = exc
                logger.warning("第 %d 次调用失败（可重试）：%s", attempt + 1, exc)
            else:
                # 解析刻意放在 try 之外：空回复 / 结构异常不是「可重试的调用失败」，
                # 必须原样抛给上层，否则会被包装成普通的 DeepSeekError。
                return self._parse(response)

            if attempt < self.max_retries:
                delay = self._backoff_base * (2**attempt)
                logger.info("%.1f 秒后重试", delay)
                await self._sleep(delay)

        if isinstance(last_error, DeepSeekTimeout):
            raise last_error
        raise DeepSeekError(f"重试 {self.max_retries} 次后仍失败：{last_error}") from last_error

    def _parse(self, response: Any) -> ChatResult:
        try:
            choice = response.choices[0]
            text = (choice.message.content or "").strip()
        except (AttributeError, IndexError, TypeError) as exc:
            raise DeepSeekError(f"响应结构异常：{response!r}"[:300]) from exc

        if not text:
            raise DeepSeekEmptyReply("模型返回了空内容")

        usage = getattr(response, "usage", None)
        return ChatResult(
            text=text,
            model=getattr(response, "model", self.model) or self.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
            finish_reason=getattr(choice, "finish_reason", "") or "",
        )

    async def aclose(self) -> None:
        """关闭底层 HTTP 连接池（进程退出时调用）。"""
        if self._create is None:
            return
        target = getattr(self._create, "__self__", None)
        # 默认情况下 create 是 AsyncOpenAI.chat.completions 的绑定方法，
        # 真正的客户端挂在它的 _client 上
        target = getattr(target, "_client", target)
        close = getattr(target, "close", None) or getattr(target, "aclose", None)
        if close is None:
            return
        result = close()
        if asyncio.iscoroutine(result):
            await result
