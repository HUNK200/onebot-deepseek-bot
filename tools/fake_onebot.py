"""本地假 OneBot v11 协议端（正向 WebSocket 服务端）。

作用：**替代 NeroNet**，让 NoneBot2 能在没有 QQ 的情况下完整跑起来。

原理：
    NoneBot2（配置 ONEBOT_WS_URLS）作为客户端连上来；
    你在这个终端里输入一行文字 → 脚本构造一条 OneBot 群消息事件推给 NoneBot
    → NoneBot 的插件处理后发 send_group_msg → 脚本打印出来。

用法：
    # 终端 A：先启动假协议端（默认 127.0.0.1:3001）
    python tools/fake_onebot.py --token 你的token

    # 终端 B：启动 NoneBot2（.env 里 ONEBOT_WS_URLS 指向 3001）
    python bot.py

    # 回到终端 A 输入文字，就是"群里 @ 了机器人"

命令：
    /user <id>     切换发言人
    /group <id>    切换群
    /noat          切换是否带 @（默认带）
    /quit          退出
"""

from __future__ import annotations

import argparse
import asyncio
import json
import pathlib
import sys
import time

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "plugins" / "deepseek_chat"))

try:
    import websockets
except ImportError:
    sys.exit("缺少依赖：pip install websockets")


class FakeOneBot:
    def __init__(self, self_id: int, group_id: int, user_id: int, token: str) -> None:
        self.self_id = self_id
        self.group_id = group_id
        self.user_id = user_id
        self.token = token
        self.with_at = True
        self.clients: set = set()
        self.msg_id = 1000

    # ---------------------------------------------------------- 连接

    async def handler(self, ws) -> None:
        req = getattr(ws, "request", None)
        headers = getattr(req, "headers", {}) if req else {}
        auth = headers.get("Authorization") or headers.get("authorization") or ""

        if self.token and auth != f"Bearer {self.token}":
            print(f"  ⚠️ 认证失败（收到 {auth!r}），断开")
            await ws.close()
            return

        self.clients.add(ws)
        # OneBot v11 握手：必须先发 lifecycle/connect 元事件，
        # NoneBot 的适配器收到它才会创建 Bot 实例；否则后续消息会被丢弃。
        try:
            await ws.send(
                json.dumps(
                    {
                        "time": int(time.time()),
                        "self_id": self.self_id,
                        "post_type": "meta_event",
                        "meta_event_type": "lifecycle",
                        "sub_type": "connect",
                    },
                    ensure_ascii=False,
                )
            )
        except Exception:  # noqa: BLE001
            pass
        print(f"  ✅ NoneBot 已连接（当前 {len(self.clients)} 个连接）")

        try:
            async for raw in ws:
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                await self.on_action(ws, data)
        except Exception:  # noqa: BLE001
            pass
        finally:
            self.clients.discard(ws)
            print("  ⚠️ NoneBot 连接断开")

    async def on_action(self, ws, data: dict) -> None:
        action = data.get("action")
        echo = data.get("echo")
        params = data.get("params") or {}

        if action == "get_login_info":
            result = {"user_id": self.self_id, "nickname": "本地测试号"}
        elif action == "get_version_info":
            result = {"app_name": "FakeOneBot", "app_version": "0.1", "protocol_version": "v11"}
        elif action == "get_status":
            result = {"online": True, "good": True}
        elif action in ("send_group_msg", "send_private_msg", "send_msg"):
            text = self._message_text(params.get("message"))
            where = params.get("group_id") or params.get("user_id")
            print(f"\n  📤 机器人发出 → {action} 目标={where}")
            print(f"     {text}\n")
            result = {"message_id": self._next_id()}
        else:
            result = None

        if echo is not None:
            await ws.send(json.dumps(
                {"status": "ok", "retcode": 0, "data": result, "echo": echo},
                ensure_ascii=False,
            ))

    # ---------------------------------------------------------- 构造事件

    @staticmethod
    def _message_text(message) -> str:
        if isinstance(message, str):
            return message
        parts = []
        for seg in message or []:
            if not isinstance(seg, dict):
                continue
            t = seg.get("type")
            d = seg.get("data") or {}
            if t == "text":
                parts.append(d.get("text", ""))
            elif t == "at":
                parts.append(f"@{d.get('qq')}")
            elif t == "reply":
                parts.append(f"[引用 {d.get('id')}]")
            else:
                parts.append(f"[{t}]")
        return "".join(parts)

    def _next_id(self) -> int:
        self.msg_id += 1
        return self.msg_id

    def build_group_message(self, text: str) -> dict:
        message = []
        raw = ""
        if self.with_at:
            message.append({"type": "at", "data": {"qq": str(self.self_id)}})
            raw += f"[CQ:at,qq={self.self_id}] "
        message.append({"type": "text", "data": {"text": f" {text}"}})
        raw += text

        return {
            "time": int(time.time()),
            "self_id": self.self_id,
            "post_type": "message",
            "message_type": "group",
            "sub_type": "normal",
            "message_id": self._next_id(),
            "group_id": self.group_id,
            "user_id": self.user_id,
            "message": message,
            "raw_message": raw,
            "font": 0,
            "sender": {
                "user_id": self.user_id,
                "nickname": "测试群友",
                "card": "",
                "sex": "unknown",
                "age": 0,
                "role": "member",
                "title": "",
            },
        }

    async def push(self, event: dict) -> None:
        if not self.clients:
            print("  ⚠️ 还没有 NoneBot 连接（先启动 python bot.py）")
            return
        payload = json.dumps(event, ensure_ascii=False)
        for ws in list(self.clients):
            try:
                await ws.send(payload)
            except Exception:  # noqa: BLE001
                self.clients.discard(ws)

    # ---------------------------------------------------------- 主循环

    async def repl(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            try:
                line = await loop.run_in_executor(
                    None, input, f"[假QQ 群{self.group_id} · 用户{self.user_id}] 发消息 > "
                )
            except EOFError:
                # 没有 stdin（后台运行 / 管道）时不要退出，改为无交互继续提供服务
                self.stdin_closed = True
                break
            except KeyboardInterrupt:
                break

            line = line.strip()
            if not line:
                continue
            if line.startswith("/"):
                cmd, _, rest = line.partition(" ")
                cmd = cmd.lower()
                if cmd in ("/quit", "/exit", "/q"):
                    break
                if cmd == "/user":
                    try:
                        self.user_id = int(rest.strip())
                        print(f"  ✅ 发言人 → {self.user_id}")
                    except ValueError:
                        print("  用法：/user <数字>")
                elif cmd == "/group":
                    try:
                        self.group_id = int(rest.strip())
                        print(f"  ✅ 群号 → {self.group_id}")
                    except ValueError:
                        print("  用法：/group <数字>")
                elif cmd == "/noat":
                    self.with_at = not self.with_at
                    print(f"  ✅ 带 @：{'是' if self.with_at else '否'}")
                else:
                    print("  命令：/user <id>  /group <id>  /noat  /quit")
                continue

            await self.push(self.build_group_message(line))
            print("  ↪ 事件已推送给 NoneBot，等待它的回复……")


async def amain(args) -> int:
    bot = FakeOneBot(args.self_id, args.group, args.user, args.token)
    async with websockets.serve(bot.handler, args.host, args.port, max_size=2**25):
        print("=" * 64)
        print(f"假 OneBot v11 协议端已启动： ws://{args.host}:{args.port}")
        print(f"机器人 QQ={args.self_id}  群={args.group}  用户={args.user}  "
              f"{'需要 token' if args.token else '不校验 token'}")
        print("请另开一个终端运行： python bot.py")
        print("=" * 64)
        await bot.repl()
        if getattr(bot, "stdin_closed", False):
            print("  (stdin 已关闭：继续以无交互模式运行，Ctrl+C 退出)")
            await asyncio.Event().wait()
    return 0


def main() -> int:
    import os

    p = argparse.ArgumentParser(description="本地假 OneBot v11 协议端")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=3001)
    p.add_argument(
        "--token",
        default=None,
        help="默认自动读取 .env 的 ONEBOT_ACCESS_TOKEN；传空字符串则不校验",
    )
    p.add_argument("--self-id", type=int, default=10001, help="机器人 QQ 号（假）")
    p.add_argument("--group", type=int, default=10001, help="群号（假）")
    p.add_argument("--user", type=int, default=20001, help="发言人 QQ（假）")
    args = p.parse_args()

    if args.token is None:
        try:
            from dotenv import load_dotenv

            load_dotenv(override=False)
        except ImportError:
            pass
        args.token = os.environ.get("ONEBOT_ACCESS_TOKEN", "")

    return asyncio.run(amain(args))


if __name__ == "__main__":
    sys.exit(main())
