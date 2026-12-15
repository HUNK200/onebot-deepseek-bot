"""deepseek_chat —— 被 @ 时调用 DeepSeek 回复。

职责边界：
- 本文件：NoneBot 事件绑定、群白名单、限流、错误兜底、/reset /persona 命令
- client.py：模型调用（超时/重试/用量）
- memory.py：会话上下文
- personas.py：多群/多人设（群号 → 人设 id → 提示词）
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
from nonebot.adapters.onebot.v11.permission import GROUP_ADMIN, GROUP_OWNER
from nonebot.permission import SUPERUSER
from nonebot.rule import to_me

from .client import DeepSeekClient, DeepSeekError, DeepSeekTimeout
from .config import Settings
from .guard import RateLimiter, clean_output
from .memory import ConversationMemory
from .personas import DEFAULT_ID, PersonaRegistry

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

personas = PersonaRegistry(
    settings.system_prompt,
    persona_dir=settings.persona_dir,
    map_file=settings.persona_map_file,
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


def _persona_for(event: MessageEvent) -> tuple[str, str]:
    """该事件所在会话应当使用的人设 (id, prompt)。私聊用默认人设。"""
    group_id = event.group_id if isinstance(event, GroupMessageEvent) else None
    return personas.for_group(group_id)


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

    persona_id, persona_prompt = _persona_for(event)

    async def responder(messages: list[dict]) -> str:
        result = await client.chat(messages)
        logger.info(
            "模型回复 model=%s persona=%s tokens=%d+%d finish=%s",
            result.model,
            persona_id,
            result.prompt_tokens,
            result.completion_tokens,
            result.finish_reason,
        )
        return result.text

    try:
        reply = await memory.run(key, text, responder, system_prompt=persona_prompt)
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


# ------------------------------------------------------------------ /persona

_persona_perm = SUPERUSER | GROUP_ADMIN | GROUP_OWNER

persona_cmd = on_command(
    "persona", rule=to_me(), permission=_persona_perm, priority=10, block=True
)


def _command_arg(event: MessageEvent) -> str:
    """取命令后面的第一个参数（on_command 已保证首词是命令）。"""
    text = event.get_plaintext().strip()
    parts = text.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""


@persona_cmd.handle()
async def handle_persona(event: MessageEvent) -> None:
    if not isinstance(event, GroupMessageEvent):
        await persona_cmd.finish("这个命令只能在群里用。")

    arg = _command_arg(event)
    ids = personas.list_ids()

    if not arg:
        current = personas.current_id(event.group_id)
        await persona_cmd.finish(
            f"本群人设：{current}\n"
            f"可用：{', '.join(ids)}\n"
            f"切换：/persona <id>    恢复默认：/persona {DEFAULT_ID}"
        )

    if arg.lower() in ("list", "列表"):
        await persona_cmd.finish("可用人设：" + ", ".join(ids))

    if arg not in ids:
        await persona_cmd.finish(
            f"没有叫人设「{arg}」的，可用：{', '.join(ids)}"
        )

    personas.set_group(event.group_id, arg)
    cleared = memory.reset_group(event.group_id)
    logger.info(
        "群 %s 人设切换为 %s（清空 %d 个会话）", event.group_id, arg, cleared
    )
    await persona_cmd.finish(
        f"本群人设已切换为「{arg}」，清空了 {cleared} 个会话上下文。"
    )


# ------------------------------------------------------------------ 生命周期


driver = get_driver()


@driver.on_startup
async def _on_startup() -> None:
    logger.info("deepseek_chat 已加载 | %s", settings.safe_repr())
    logger.info("可用人设：%s", personas.list_ids())
    # 参数合理性检查：不阻止启动，但要让问题在日志里一眼可见
    for note in settings.check():
        logger.warning("配置检查: %s", note)


@driver.on_shutdown
async def _on_shutdown() -> None:
    await client.aclose()
