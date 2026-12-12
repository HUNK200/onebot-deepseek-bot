"""deepseek_chat —— 被 @ 时调用 DeepSeek 回复。

职责边界：
- 本文件：NoneBot 事件绑定、群白名单、限流、错误兜底
- client.py：模型调用（超时/重试/用量）
- memory.py：会话上下文
- guard.py：输出清洗与限流
"""

from __future__ import annotations

import logging

from nonebot import get_driver, on_command, on_message
from nonebot.adapters.onebot.v11 import (
    GroupMessageEvent,
    MessageEvent,
    MessageSegment,
)
from nonebot.permission import SUPERUSER
from nonebot.rule import to_me

from .client import DeepSeekClient, DeepSeekError, DeepSeekTimeout
from .config import Settings
from .guard import RateLimiter, clean_output
from .memory import ConversationMemory

logger = logging.getLogger("deepseek_chat")

settings = Settings.from_env()

client = DeepSeekClient(
    api_key=settings.api_key,
    base_url=settings.base_url,
    model=settings.model,
    temperature=settings.temperature,
    max_tokens=settings.max_tokens,
    timeout=settings.timeout,
    max_retries=settings.max_retries,
)

memory = ConversationMemory(
    settings.system_prompt,
    max_chars=settings.max_history_chars,
    ttl=settings.session_ttl,
)

limiter = RateLimiter(settings.rate_limit, settings.rate_window)

MAX_INPUT_CHARS = 1000


# ------------------------------------------------------------------ 工具


def _extract_text(event: MessageEvent) -> str:
    """只取 text 段：@ 段、表情、图片都不进正文。"""
    parts: list[str] = []
    for segment in event.get_message():
        if segment.type == "text":
            parts.append(segment.data.get("text", ""))
    return "".join(parts).strip()


def _session_key(event: MessageEvent) -> tuple:
    """会话粒度：群 × 用户；私聊按用户。"""
    if isinstance(event, GroupMessageEvent):
        return ("group", event.group_id, event.user_id)
    return ("private", event.user_id)


_warned_groups: set[int] = set()

# SUPERUSERS 不受限流约束：方便自己在群里反复调试
_SUPERUSERS: frozenset[str] = frozenset(
    str(uin) for uin in get_driver().config.superusers
)


def _group_allowed(event: MessageEvent) -> bool:
    """群白名单。

    不在白名单的群只在**首次遇到时告警一次**（避免刷屏），并且日志里带上
    当前白名单和修复方法——之前这里用 debug 级静默 return，导致「换了群
    就不回话」看起来像 bug。
    """
    if not isinstance(event, GroupMessageEvent):
        return True
    if not settings.allowed_groups:
        return True
    if event.group_id in settings.allowed_groups:
        return True
    if event.group_id not in _warned_groups:
        _warned_groups.add(event.group_id)
        logger.warning(
            "群 %s 不在白名单，已忽略。当前白名单 %s；"
            "要启用请把该群号加进 .env 的 BOT_ALLOWED_GROUPS 后重启 bot.py",
            event.group_id,
            sorted(settings.allowed_groups),
        )
    return False


# ------------------------------------------------------------------ 事件


chat = on_message(rule=to_me(), priority=90, block=True)


@chat.handle()
async def handle_chat(event: MessageEvent) -> None:
    if not _group_allowed(event):
        return

    memory.purge_expired()

    text = _extract_text(event)
    if not text:
        await chat.finish("在的，@ 我之后把问题写在后面就行。")

    if len(text) > MAX_INPUT_CHARS:
        await chat.finish(f"消息有点长，能压到 {MAX_INPUT_CHARS} 字以内吗？")

    key = _session_key(event)
    # SUPERUSERS 豁免：自己调试时不必被限流卡住
    if str(event.user_id) not in _SUPERUSERS and not limiter.allow(key):
        wait = limiter.retry_after(key)
        logger.info("触发限流 key=%s 需等待 %.0fs", key, wait)
        seconds = max(1, int(wait) + 1)
        await chat.finish(f"问得有点快，我一次只能答这么多～大概 {seconds} 秒后再叫我就行。")

    async def responder(messages: list[dict]) -> str:
        result = await client.chat(messages)
        logger.info(
            "模型回复 model=%s tokens=%d+%d finish=%s",
            result.model,
            result.prompt_tokens,
            result.completion_tokens,
            result.finish_reason,
        )
        return result.text

    try:
        reply = await memory.run(key, text, responder)
    except DeepSeekTimeout:
        logger.warning("模型调用超时 key=%s", key)
        await chat.finish("我这边超时了，稍后再试一次。")
    except DeepSeekError as exc:
        logger.exception("模型调用失败 key=%s: %s", key, exc)
        await chat.finish("我这会儿有点问题，稍后再问我吧。")

    cleaned = clean_output(reply, max_len=settings.reply_max_len)
    if not cleaned:
        await chat.finish("这个问题我一时答不上来，换个问法试试？")

    # 带引用回复，体验更接近真人
    await chat.finish(MessageSegment.reply(event.message_id) + cleaned)


reset_cmd = on_command("reset", rule=to_me(), permission=SUPERUSER, priority=10, block=True)


@reset_cmd.handle()
async def handle_reset(event: MessageEvent) -> None:
    key = _session_key(event)
    if memory.reset(key):
        await reset_cmd.finish("上下文已清空，我们重新开始。")
    await reset_cmd.finish("这个会话本来就没有上下文。")


# ------------------------------------------------------------------ 生命周期


driver = get_driver()


@driver.on_startup
async def _on_startup() -> None:
    logger.info("deepseek_chat 已加载 | %s", settings.safe_repr())
    if not settings.api_key:
        logger.error("DEEPSEEK_API_KEY 未设置，机器人不会回复")
    if not settings.allowed_groups:
        logger.warning("BOT_ALLOWED_GROUPS 为空：任意群 @ 都会触发回复")


@driver.on_shutdown
async def _on_shutdown() -> None:
    await client.aclose()
