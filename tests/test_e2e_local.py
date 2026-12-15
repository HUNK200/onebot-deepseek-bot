"""L3：本地端到端自动化测试。

链路：FakeOneBot(WS 服务端) → NoneBot2(bot.py 子进程) → deepseek_chat → 假 DeepSeek(HTTP)

- 不碰 QQ、不碰 NeroNet、不花 token
- 覆盖：@ 触发、引用回复、群白名单、不 @ 不回复

直接运行：
    python tests/test_e2e_local.py
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import websockets  # noqa: E402
from fake_onebot import FakeOneBot  # noqa: E402

REPLY_TEXT = "这是本地测试回复。"
SELF_ID = 10001
ALLOWED_GROUP = 70001
DENIED_GROUP = 79999
USER_ID = 20001
TOKEN = "e2e-test-token"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# --------------------------------------------------------------- 假 DeepSeek


class FakeOpenAIHandler(BaseHTTPRequestHandler):
    """任意 POST 都返回一条 OpenAI 兼容的 chat.completion。"""

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)

        payload = {
            "id": "chatcmpl-e2e",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": "deepseek-flash",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": REPLY_TEXT},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # noqa: D102
        pass


# --------------------------------------------------------------- 可记录的假协议端


class RecordingFakeOneBot(FakeOneBot):
    """在 FakeOneBot 基础上记录（a）连上了吗（b）机器人发了什么。"""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.sent: list[dict] = []
        self.connected = asyncio.Event()

    async def handler(self, ws) -> None:  # noqa: D102
        self.connected.set()
        try:
            await super().handler(ws)
        finally:
            if not self.clients:
                self.connected.clear()

    async def on_action(self, ws, data: dict) -> None:  # noqa: D102
        if data.get("action") in ("send_group_msg", "send_private_msg", "send_msg"):
            self.sent.append(data)
        await super().on_action(ws, data)


# --------------------------------------------------------------- 辅助


def segment_text(message) -> str:
    if isinstance(message, str):
        return message
    parts = []
    for seg in message or []:
        if isinstance(seg, dict) and seg.get("type") == "text":
            parts.append((seg.get("data") or {}).get("text", ""))
    return "".join(parts)


def segment_types(message) -> list[str]:
    if isinstance(message, str):
        return ["text"]
    return [seg.get("type", "") for seg in (message or []) if isinstance(seg, dict)]


async def wait_until(predicate, timeout: float, label: str) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        await asyncio.sleep(0.15)
    raise AssertionError(f"超时（{timeout}s）：{label}")


# --------------------------------------------------------------- 主流程


async def run() -> int:
    results: list[tuple[str, bool, str]] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        results.append((name, bool(cond), detail))
        print(("PASS  " if cond else "FAIL  ") + name + (f"  | {detail}" if detail else ""))

    port_ws = free_port()
    port_openai = free_port()
    port_http = free_port()

    # 假 DeepSeek
    httpd = ThreadingHTTPServer(("127.0.0.1", port_openai), FakeOpenAIHandler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    bot = RecordingFakeOneBot(
        self_id=SELF_ID, group_id=ALLOWED_GROUP, user_id=USER_ID, token=TOKEN
    )

    env = os.environ.copy()
    env.update(
        {
            "ENVIRONMENT": "prod",
            "HOST": "127.0.0.1",
            "PORT": str(port_http),
            "LOG_LEVEL": "INFO",
            "PYTHONUNBUFFERED": "1",
            "ONEBOT_WS_URLS": f'["ws://127.0.0.1:{port_ws}"]',
            "ONEBOT_ACCESS_TOKEN": TOKEN,
            "DEEPSEEK_API_KEY": "sk-e2e-fake",
            "DEEPSEEK_BASE_URL": f"http://127.0.0.1:{port_openai}",
            "DEEPSEEK_MODEL": "deepseek-flash",
            "DEEPSEEK_TIMEOUT": "15",
            "DEEPSEEK_MAX_RETRIES": "0",
            "BOT_ALLOWED_GROUPS": str(ALLOWED_GROUP),
            "BOT_RATE_LIMIT": "100",
            "BOT_RATE_WINDOW": "60",
            "BOT_SESSION_TTL": "600",
            "SUPERUSERS": f"[\"{USER_ID}\"]",
        }
    )

    log_path = REPO / "docs" / "local" / "e2e-bot.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = log_path.open("w", encoding="utf-8")

    proc = None
    server = None
    try:
        server = await websockets.serve(bot.handler, "127.0.0.1", port_ws)
        print(f"FakeOneBot 已启动 ws://127.0.0.1:{port_ws}")
        print(f"FakeDeepSeek 已启动 http://127.0.0.1:{port_openai}")

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            "bot.py",
            cwd=str(REPO),
            env=env,
            stdout=log_file,
            stderr=asyncio.subprocess.STDOUT,
        )
        print(f"bot.py 子进程 PID={proc.pid}，等待它连上假协议端……")

        try:
            await asyncio.wait_for(bot.connected.wait(), timeout=60)
        except asyncio.TimeoutError:
            print("❌ 60s 内 bot.py 没有连上；日志尾部：")
            print(log_path.read_text(encoding="utf-8", errors="replace")[-2000:])
            check("bot.py 能连上假协议端", False, "超时")
            return summarize(results)

        check("bot.py 能连上假协议端", True)
        # 等 lifecycle/connect 握手事件发出去（否则第一条消息可能被丢弃）
        await asyncio.sleep(1.0)

        # 场景 1：白名单群 + @ → 应当回复，且带引用段
        bot.sent.clear()
        bot.group_id = ALLOWED_GROUP
        bot.with_at = True
        event = bot.build_group_message("你好")
        await bot.push(event)
        await wait_until(lambda: bot.sent, 25, "等待 send_group_msg")

        sent = bot.sent[-1]
        params = sent.get("params") or {}
        message = params.get("message")
        check(
            "@ 触发：收到发送消息的 API 调用",
            sent.get("action") in ("send_group_msg", "send_msg"),
            str(sent.get("action")),
        )
        check("回复发往正确的群", int(params.get("group_id", 0)) == ALLOWED_GROUP)
        check("回复内容是假模型文本", REPLY_TEXT in segment_text(message))
        check("回复带引用段（reply）", "reply" in segment_types(message))
        check(
            "引用的是原消息 id",
            any(
                isinstance(s, dict)
                and s.get("type") == "reply"
                and str((s.get("data") or {}).get("id")) == str(event["message_id"])
                for s in (message or [])
            ),
        )

        # 场景 2：非白名单群 → 不回复
        bot.sent.clear()
        bot.group_id = DENIED_GROUP
        await bot.push(bot.build_group_message("白名单外的群"))
        await asyncio.sleep(3)
        check("非白名单群不回复", not bot.sent)

        # 场景 3：白名单群但没 @ → 不回复
        bot.sent.clear()
        bot.group_id = ALLOWED_GROUP
        bot.with_at = False
        await bot.push(bot.build_group_message("没有 at"))
        await asyncio.sleep(3)
        check("没有 @ 时不回复", not bot.sent)

        # 场景 4：再 @ 一次仍能回复（说明上一轮没把状态搞坏）
        bot.sent.clear()
        bot.with_at = True
        await bot.push(bot.build_group_message("第二条"))
        await asyncio.wait_for(_wait_sent(bot), timeout=25)
        check("连续对话仍能回复", bool(bot.sent))

        # 场景 5：/persona 命令（测试用户是 SUPERUSER，能过权限）
        bot.sent.clear()
        await bot.push(bot.build_group_message("/persona"))
        await asyncio.wait_for(_wait_sent(bot), timeout=25)
        _params = (bot.sent[-1].get("params") or {})
        persona_reply = segment_text(_params.get("message"))
        check("/persona 命令有回复", bool(persona_reply))
        check(
            "/persona 显示本群人设",
            "本群人设" in persona_reply,
            persona_reply[:60].replace("\n", " / "),
        )

    finally:
        if proc is not None and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=10)
            except asyncio.TimeoutError:
                proc.kill()
        if server is not None:
            server.close()
            await server.wait_closed()
        httpd.shutdown()
        log_file.close()

    return summarize(results)


async def _wait_sent(bot: RecordingFakeOneBot) -> None:
    while not bot.sent:
        await asyncio.sleep(0.15)


def summarize(results: list[tuple[str, bool, str]]) -> int:
    fails = [r for r in results if not r[1]]
    print()
    print(f"总计 {len(results)} 项，通过 {len(results) - len(fails)}，失败 {len(fails)}")
    if fails:
        for name, _, detail in fails:
            print(f"  ❌ {name} {detail}")
        print("（bot.py 日志见 docs/local/e2e-bot.log）")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
