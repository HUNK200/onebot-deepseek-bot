"""本地对话 CLI：不经过 QQ，直接和 deepseek_chat 的核心逻辑对话。

用来测试：人设 / 多群多人设 / 记忆 / 限流 / 输出清洗 / 成本统计
—— 全都不需要 QQ 和协议端。

用法：
    python tools/chat_cli.py
    python tools/chat_cli.py --group 10001 --user 20001
    echo "你好" | python tools/chat_cli.py       # 非交互（管道）

命令：
    /help              显示命令
    /reset             清空当前会话上下文
    /user <id>         切换发言人（模拟另一个群友）
    /group <id>        切换群（人设随群变化）
    /persona           看当前生效的人设
    /stats             本次会话统计
    /quit              退出
"""

from __future__ import annotations

import argparse
import asyncio
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "plugins" / "deepseek_chat"))

from client import DeepSeekClient, DeepSeekError, DeepSeekTimeout  # noqa: E402
from config import Settings  # noqa: E402
from guard import RateLimiter, clean_output  # noqa: E402
from memory import ConversationMemory  # noqa: E402
from personas import PersonaRegistry  # noqa: E402

HELP = """命令：
  /help            显示本帮助
  /reset           清空当前会话上下文
  /user <id>       切换发言人（模拟另一个群友）
  /group <id>      切换群（人设随群变化）
  /persona         查看当前人设
  /stats           本次会话统计
  /quit            退出

直接输入文字 = 群里 @ 机器人发了一条消息。
"""


async def amain(args) -> int:
    settings = Settings.from_env()
    print("=" * 64)
    print("本地对话 CLI（不经过 QQ）")
    print(settings.safe_repr())
    print("=" * 64)
    print(HELP)

    if not settings.api_key:
        print("❌ 没读到 API Key（.env 或 secrets/deepseek_api_key.txt）")
        return 1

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

    group: int = args.group
    user: int = args.user
    stats = {"calls": 0, "blocked": 0, "errors": 0, "pt": 0, "ct": 0}

    try:
        while True:
            persona_id, _ = personas.for_group(group)
            try:
                line = input(f"[群{group}·{persona_id} · 用户{user}] > ")
            except EOFError:
                break
            except KeyboardInterrupt:
                print()
                break

            line = line.strip()
            if not line:
                continue

            if line.startswith("/"):
                cmd, _, rest = line.partition(" ")
                cmd = cmd.lower()
                if cmd in ("/quit", "/exit", "/q"):
                    break
                if cmd == "/help":
                    print(HELP)
                elif cmd == "/reset":
                    ok = memory.reset((group, user))
                    print("  ✅ 上下文已清空" if ok else "  （本来就没有上下文）")
                elif cmd == "/user":
                    try:
                        user = int(rest.strip())
                        print(f"  ✅ 当前用户 → {user}")
                    except ValueError:
                        print("  用法：/user <数字>")
                elif cmd == "/group":
                    try:
                        group = int(rest.strip())
                        pid, _ = personas.for_group(group)
                        print(f"  ✅ 当前群 → {group}（人设：{pid}）")
                    except ValueError:
                        print("  用法：/group <数字>")
                elif cmd == "/persona":
                    pid, body = personas.for_group(group)
                    print(f"  当前人设：{pid}（{len(body)} 字）　可用：{', '.join(personas.list_ids())}")
                    print("  " + body[:400].replace("\n", "\n  "))
                elif cmd == "/stats":
                    print(
                        f"  调用 {stats['calls']} 次 · 限流 {stats['blocked']} 次 · "
                        f"失败 {stats['errors']} 次 · tokens {stats['pt']}+{stats['ct']}"
                    )
                else:
                    print("  未知命令，输入 /help 查看")
                continue

            key = (group, user)
            if not limiter.allow(key):
                stats["blocked"] += 1
                print(f"  ⏳ 触发限流，约 {limiter.retry_after(key):.0f} 秒后再试")
                continue

            persona_id, persona_prompt = personas.for_group(group)
            holder: dict = {}

            async def responder(messages: list[dict]) -> str:
                result = await client.chat(messages)
                holder["r"] = result
                return result.text

            try:
                raw = await memory.run(
                    key, line, responder, system_prompt=persona_prompt
                )
            except DeepSeekTimeout:
                stats["errors"] += 1
                print("  ❌ 模型超时")
                continue
            except DeepSeekError as exc:
                stats["errors"] += 1
                print(f"  ❌ 模型调用失败：{exc}")
                continue

            r = holder["r"]
            stats["calls"] += 1
            stats["pt"] += r.prompt_tokens
            stats["ct"] += r.completion_tokens

            cleaned = clean_output(raw, max_len=settings.reply_max_len)
            print(f"\n  🤖 {cleaned}\n")
            if cleaned != raw.strip():
                print("  （原文含 Markdown/CQ 码，已被清洗）")
            print(
                f"  tokens {r.prompt_tokens}+{r.completion_tokens} · "
                f"人设 {persona_id} · 历史 {memory.turn_count(key)} 条 · "
                f"累计调用 {stats['calls']} 次\n"
            )
    finally:
        await client.aclose()

    print("会话结束。", f"共调用 {stats['calls']} 次，tokens {stats['pt']}+{stats['ct']}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="本地对话 CLI（不经过 QQ）")
    p.add_argument("--group", type=int, default=10001, help="模拟的群号")
    p.add_argument("--user", type=int, default=20001, help="模拟的发言人 QQ")
    args = p.parse_args()
    return asyncio.run(amain(args))


if __name__ == "__main__":
    sys.exit(main())
