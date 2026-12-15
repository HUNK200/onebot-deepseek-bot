"""会话记忆：按「群 × 用户」保存短期上下文。

设计要点：
- 每个会话独立的 deque 存 user/assistant 轮次，system prompt 单独存放、永不裁剪
- 按字符预算裁剪（从头丢最老的一轮）
- TTL 过期自动清空，避免用一周前的上下文回答今天的问题
- 每个会话一把 asyncio.Lock：同一会话的请求串行，不同会话互不阻塞
- system prompt 可在调用 run() 时覆盖（多群 / 多人设用）
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Deque, Hashable

Message = dict[str, str]
Responder = Callable[[list[Message]], Awaitable[str]]


@dataclass
class _Session:
    turns: Deque[Message] = field(default_factory=deque)
    last_active: float = 0.0


class ConversationMemory:
    def __init__(
        self,
        system_prompt: str,
        *,
        max_chars: int = 4000,
        max_turns: int = 12,
        ttl: float = 1800.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.system_prompt = system_prompt
        self.max_chars = max(1, max_chars)
        self.max_turns = max(1, max_turns)
        self.ttl = max(0.0, ttl)
        self._clock = clock
        self._sessions: dict[Hashable, _Session] = {}
        self._locks: dict[Hashable, asyncio.Lock] = {}

    # ---------------------------------------------------------- 内部

    def _lock_for(self, key: Hashable) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    def _get(self, key: Hashable, now: float) -> _Session:
        session = self._sessions.get(key)
        if session is None:
            session = _Session(last_active=now)
            self._sessions[key] = session
            return session
        if self.ttl and now - session.last_active > self.ttl:
            # 过期：清空历史但保留会话对象，避免来回创建
            session.turns.clear()
            session.last_active = now
        return session

    @staticmethod
    def _chars(turns: Deque[Message]) -> int:
        return sum(len(turn.get("content") or "") for turn in turns)

    def _trim(self, session: _Session) -> None:
        # 1) 条数上限（一轮 = user + assistant，所以 ×2）
        while len(session.turns) > self.max_turns * 2:
            session.turns.popleft()
        # 2) 字符预算
        while session.turns and self._chars(session.turns) > self.max_chars:
            session.turns.popleft()
        # 3) 历史必须以 user 开头，否则模型会困惑
        while session.turns and session.turns[0].get("role") != "user":
            session.turns.popleft()

    # ---------------------------------------------------------- 对外

    async def run(
        self,
        key: Hashable,
        user_text: str,
        responder: Responder,
        *,
        system_prompt: str | None = None,
    ) -> str:
        """把用户消息交给 responder（它返回回复文本），并记录整轮对话。

        responder 收到的是完整的 messages（system + 历史 + 本轮 user）。
        system_prompt 不为 None 时用它替代默认的人设提示词（多群 / 多人设）。
        """
        prompt = self.system_prompt if system_prompt is None else system_prompt

        async with self._lock_for(key):
            now = self._clock()
            session = self._get(key, now)
            session.turns.append({"role": "user", "content": user_text})
            self._trim(session)

            messages: list[Message] = [
                {"role": "system", "content": prompt},
                *[dict(turn) for turn in session.turns],
            ]

            reply = await responder(messages)

            session.turns.append({"role": "assistant", "content": reply})
            self._trim(session)
            session.last_active = self._clock()
            return reply

    def reset(self, key: Hashable) -> bool:
        """清空某个会话，返回是否确实存在。"""
        session = self._sessions.pop(key, None)
        self._locks.pop(key, None)
        return session is not None

    def reset_group(self, group_id: int) -> int:
        """清空某个群下所有用户的会话，返回清理数量（切人设时用）。"""
        keys = [
            key
            for key in list(self._sessions)
            if isinstance(key, tuple)
            and len(key) >= 2
            and key[0] == "group"
            and key[1] == group_id
        ]
        for key in keys:
            self.reset(key)
        return len(keys)

    def purge_expired(self) -> int:
        """清掉所有过期会话，返回清理数量。"""
        if not self.ttl:
            return 0
        now = self._clock()
        stale = [
            key
            for key, session in self._sessions.items()
            if now - session.last_active > self.ttl
        ]
        for key in stale:
            self._sessions.pop(key, None)
            self._locks.pop(key, None)
        return len(stale)

    def turn_count(self, key: Hashable) -> int:
        session = self._sessions.get(key)
        return len(session.turns) if session else 0

    def snapshot(self, key: Hashable) -> list[Message]:
        session = self._sessions.get(key)
        return [dict(turn) for turn in session.turns] if session else []
