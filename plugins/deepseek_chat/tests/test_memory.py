"""memory.py 的行为测试。不依赖 NoneBot，也不需要网络。

直接运行：python plugins/deepseek_chat/tests/test_memory.py
        或 pytest
"""

from __future__ import annotations

import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from memory import ConversationMemory  # noqa: E402


async def _echo(messages: list[dict]) -> str:
    return "ok:" + messages[-1]["content"]


def test_system_prompt_first_and_history_grows() -> None:
    captured: list[list[dict]] = []

    async def responder(messages: list[dict]) -> str:
        captured.append(messages)
        return "答复"

    mem = ConversationMemory("SYS", max_chars=10_000, max_turns=10, ttl=0)
    asyncio.run(mem.run("k", "你好", responder))

    assert captured[0][0] == {"role": "system", "content": "SYS"}
    assert captured[0][-1] == {"role": "user", "content": "你好"}
    assert mem.turn_count("k") == 2  # user + assistant


def test_second_turn_carries_history() -> None:
    captured: list[list[dict]] = []

    async def responder(messages: list[dict]) -> str:
        captured.append(list(messages))
        return "第二答复"

    mem = ConversationMemory("SYS", ttl=0)
    asyncio.run(mem.run("k", "第一问", responder))
    asyncio.run(mem.run("k", "第二问", responder))

    roles = [m["role"] for m in captured[1]]
    assert roles == ["system", "user", "assistant", "user"]
    assert captured[1][1]["content"] == "第一问"


def test_trim_by_chars_keeps_newest_and_starts_with_user() -> None:
    async def responder(_messages: list[dict]) -> str:
        return "x" * 10

    mem = ConversationMemory("S", max_chars=20, max_turns=99, ttl=0)
    asyncio.run(mem.run("k", "a" * 10, responder))
    asyncio.run(mem.run("k", "b" * 10, responder))

    snap = mem.snapshot("k")
    assert sum(len(t["content"]) for t in snap) <= 20
    assert snap[0]["role"] == "user"
    assert snap[-1]["role"] == "assistant"


def test_ttl_expiry_clears_history() -> None:
    now = [0.0]
    mem = ConversationMemory("S", ttl=10, clock=lambda: now[0])

    asyncio.run(mem.run("k", "第一问", _echo))
    assert mem.turn_count("k") == 2

    now[0] = 100.0  # 远超 TTL
    asyncio.run(mem.run("k", "第二问", _echo))

    snap = mem.snapshot("k")
    assert len(snap) == 2
    assert snap[0] == {"role": "user", "content": "第二问"}


def test_same_session_serialized() -> None:
    order: list[str] = []

    async def slow(_messages: list[dict]) -> str:
        order.append("start")
        await asyncio.sleep(0.01)
        order.append("end")
        return "ok"

    mem = ConversationMemory("S", ttl=0)

    async def main() -> None:
        await asyncio.gather(
            mem.run("k", "1", slow),
            mem.run("k", "2", slow),
        )

    asyncio.run(main())
    assert order == ["start", "end", "start", "end"]


def test_different_sessions_not_serialized() -> None:
    order: list[str] = []

    async def slow(_messages: list[dict]) -> str:
        order.append("start")
        await asyncio.sleep(0.01)
        order.append("end")
        return "ok"

    mem = ConversationMemory("S", ttl=0)

    async def main() -> None:
        await asyncio.gather(
            mem.run("a", "1", slow),
            mem.run("b", "2", slow),
        )

    asyncio.run(main())
    # 两个不同会话应当交错执行
    assert order[:2] == ["start", "start"]


def test_reset_and_purge() -> None:
    now = [0.0]
    mem = ConversationMemory("S", ttl=10, clock=lambda: now[0])
    asyncio.run(mem.run("k", "hi", _echo))

    assert mem.reset("k") is True
    assert mem.reset("k") is False
    assert mem.turn_count("k") == 0

    asyncio.run(mem.run("k2", "hi", _echo))
    now[0] = 100.0  # 超过 TTL
    assert mem.purge_expired() == 1
    assert mem.turn_count("k2") == 0


def test_system_prompt_never_trimmed() -> None:
    async def responder(_messages: list[dict]) -> str:
        return "y" * 200

    mem = ConversationMemory("IMPORTANT-SYSTEM", max_chars=250, max_turns=99, ttl=0)
    for i in range(6):
        asyncio.run(mem.run("k", f"q{i}" + "z" * 50, responder))

    # 历史被裁剪，但 system prompt 依然完整传给模型
    captured: list[dict] = []

    async def capture(messages: list[dict]) -> str:
        captured.extend(messages)
        return "ok"

    asyncio.run(mem.run("k", "last", capture))
    assert captured[0] == {"role": "system", "content": "IMPORTANT-SYSTEM"}


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS  {name}")
            except AssertionError as exc:
                failures += 1
                print(f"FAIL  {name}: {exc}")
    print(done := ("全部通过" if failures == 0 else f"{failures} 个失败"))
    sys.exit(1 if failures else 0)
