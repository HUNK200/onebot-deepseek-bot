#!/usr/bin/env python3
"""OneBot v11 冒烟测试工具

适用于任何 OneBot v11 实现（LLBot / NeroNet / NapCat / ...）。
用于 Phase 0.5 的分层验收：先确认能连上、能拿到登录信息，再做收发。

依赖:
    pip install websockets

用法:
    # 只探测（Gate 3 用）：连上 -> 打印版本/登录/状态 -> 退出
    python tools/smoke_onebot.py --ws ws://127.0.0.1:3001 --probe

    # 交互模式：在群里发 「/echo 你好」，机器人会把内容回给你
    python tools/smoke_onebot.py --ws ws://127.0.0.1:3001 --token YOUR_TOKEN

注意:
    - 正向 WebSocket（协议端作为 server）用本脚本即可
    - 反向 WebSocket（协议端主动连你）需要本脚本改造成 server，暂不支持
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from typing import Any

try:
    import websockets
except ImportError:
    sys.exit("缺少依赖：pip install websockets")

MAX_MSG = 32 * 1024 * 1024
REPLY_PREFIX = "/echo"


def load_token_from_json(path: str) -> str:
    """从 NeroNet 的 OneBot 配置文件里读 accessToken。

    避开 PowerShell 5.1 的编码坑：Get-Content 默认按 ANSI 读 UTF-8 文件，
    会把中文读成乱码并破坏 JSON 结构。
    """
    import glob
    import json as _json

    paths = glob.glob(path) or [path]
    for p in paths:
        try:
            with open(p, encoding="utf-8") as f:
                data = _json.load(f)
        except OSError as e:
            raise SystemExit(f"读不到配置文件: {p} ({e})")
        except ValueError as e:
            raise SystemExit(f"配置文件不是合法 JSON: {p} ({e})")

        nets = data.get("networks") or {}
        for key in ("wsServers", "httpServers"):
            for server in nets.get(key) or []:
                token = server.get("accessToken")
                if token:
                    return token
    raise SystemExit(f"在 {path} 里没找到 accessToken")


# ---------------------------------------------------------------- 连接


async def connect(ws_url: str, token: str, timeout: float = 15.0):
    """兼容 websockets 新旧版本的 header 参数名。"""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    base: dict[str, Any] = {"max_size": MAX_MSG, "open_timeout": timeout}

    if headers:
        try:
            return await websockets.connect(ws_url, additional_headers=headers, **base)
        except TypeError:  # websockets <= 11
            return await websockets.connect(ws_url, extra_headers=headers, **base)
    return await websockets.connect(ws_url, **base)


class OneBotClient:
    """极薄的 OneBot v11 客户端：只做 请求-响应 与 事件分发。"""

    def __init__(self, ws):
        self.ws = ws
        self._pending: list[dict] = []

    async def call(self, action: str, params: dict | None = None,
                   timeout: float = 20.0) -> dict:
        echo = f"{action}-{id(params)}-{timeout}"
        payload = {"action": action, "params": params or {}, "echo": echo}
        await self.ws.send(json.dumps(payload, ensure_ascii=False))

        while True:
            raw = await asyncio.wait_for(self.ws.recv(), timeout=timeout)
            msg = json.loads(raw)

            if msg.get("echo") == echo:
                if msg.get("status") not in (None, "ok"):
                    print(f"  [!] {action} 返回 status={msg.get('status')} "
                          f"retcode={msg.get('retcode')} {msg.get('message', '')}")
                return msg

            # 不是本次请求的回执 -> 当作事件缓存起来
            self._pending.append(msg)

    async def recv_event(self, timeout: float | None = None) -> dict:
        if self._pending:
            return self._pending.pop(0)
        raw = await asyncio.wait_for(self.ws.recv(), timeout=timeout)
        return json.loads(raw)


# ---------------------------------------------------------------- 工具


def extract_at_qqs(event: dict) -> list[str]:
    """从 array 格式消息里提取被 @ 的 QQ 号。"""
    out: list[str] = []
    message = event.get("message")
    if isinstance(message, list):
        for seg in message:
            if isinstance(seg, dict) and seg.get("type") == "at":
                qq = (seg.get("data") or {}).get("qq")
                if qq:
                    out.append(str(qq))
    return out


def plain_text(event: dict) -> str:
    """只取 text 段，避免把 CQ 码 / 表情混进正文。"""
    message = event.get("message")
    if isinstance(message, list):
        return "".join(
            (seg.get("data") or {}).get("text", "")
            for seg in message
            if isinstance(seg, dict) and seg.get("type") == "text"
        ).strip()
    return str(event.get("raw_message", "")).strip()


# ---------------------------------------------------------------- 流程


async def probe(cli: OneBotClient) -> bool:
    """Gate 3：能不能拿到登录信息 = 协议端是否真的接上了 QQ。"""
    ok = True

    print("[1/3] get_version_info")
    try:
        r = await cli.call("get_version_info")
        print("     ", r.get("data"))
    except Exception as e:  # noqa: BLE001
        print(f"     失败: {e}")
        ok = False

    print("[2/3] get_login_info")
    try:
        r = await cli.call("get_login_info")
        data = r.get("data") or {}
        if data.get("user_id"):
            print(f"     登录账号: {data.get('user_id')}  昵称: {data.get('nickname')}")
        else:
            print(f"     未返回登录信息: {r}")
            ok = False
    except Exception as e:  # noqa: BLE001
        print(f"     失败: {e}")
        ok = False

    print("[3/3] get_status")
    try:
        r = await cli.call("get_status")
        print("     ", r.get("data"))
    except Exception as e:  # noqa: BLE001
        print(f"     失败: {e}")

    return ok


async def interactive(cli: OneBotClient, show_raw: int) -> None:
    print()
    print(f"等待消息中…… 在群里发：{REPLY_PREFIX} 你好")
    print("（Ctrl+C 退出）")
    print()

    seen = 0
    while True:
        try:
            event = await cli.recv_event(timeout=None)
        except asyncio.TimeoutError:
            continue

        post_type = event.get("post_type")

        if post_type == "meta_event":
            # 心跳，静默处理
            continue

        if seen < show_raw:
            print(f"[原始事件 #{seen}] {json.dumps(event, ensure_ascii=False)[:600]}")
            seen += 1

        # 机器人自己发出的消息，在 OneBot v11（go-cqhttp 扩展）里是 "message_sent"
        is_self = post_type == "message_sent"
        if post_type not in ("message", "message_sent"):
            print(f"[事件] {post_type} {event.get('notice_type') or event.get('request_type', '')}")
            continue

        msg_type = event.get("message_type")
        gid = event.get("group_id")
        uid = event.get("user_id")
        text = plain_text(event)
        ats = extract_at_qqs(event)

        tag = " （自己发的）" if is_self else ""
        print(f"[消息] {msg_type} 群={gid or '-'} 用户={uid} @={ats or '-'}{tag} | {text}")

        if not text.startswith(REPLY_PREFIX):
            continue

        body = text[len(REPLY_PREFIX):].strip() or "(空)"
        try:
            if msg_type == "group":
                # 带引用回复，同时验证 reply 段
                msg = [
                    {"type": "reply", "data": {"id": str(event.get("message_id", ""))}},
                    {"type": "text", "data": {"text": f"收到：{body}"}},
                ]
                r = await cli.call("send_group_msg", {"group_id": gid, "message": msg})
            else:
                r = await cli.call("send_private_msg",
                                   {"user_id": uid, "message": f"收到：{body}"})
            print(f"       已发送 message_id={ (r.get('data') or {}).get('message_id') }")
        except Exception as e:  # noqa: BLE001
            print(f"       发送失败: {e}")


async def amain(args) -> int:
    print(f"连接 {args.ws} ……")
    try:
        ws = await connect(args.ws, args.token, args.connect_timeout)
    except Exception as e:  # noqa: BLE001
        print(f"连接失败: {e}")
        print()
        print("排查顺序：")
        print("  1. 协议端是否在跑？正向 WS 端口是否开启？")
        print("  2. 端口是否写对（LLBot 默认正向 WS 3001，HTTP 3000）")
        print("  3. Token 是否与协议端配置一致？")
        return 2

    print("已连接")
    cli = OneBotClient(ws)
    try:
        ok = await probe(cli)
        if args.probe:
            print()
            print("探测结果:", "通过 ✅" if ok else "未通过 ❌")
            return 0 if ok else 1
        await interactive(cli, args.show_raw)
    except KeyboardInterrupt:
        print("\n已退出")
    finally:
        await ws.close()
    return 0


def main() -> None:
    p = argparse.ArgumentParser(description="OneBot v11 冒烟测试")
    p.add_argument("--ws", default="ws://127.0.0.1:3001",
                   help="正向 WebSocket 地址（默认 ws://127.0.0.1:3001）")
    p.add_argument("--token", default="", help="Access Token，没有就留空")
    p.add_argument("--token-json", default="",
                   help="从 NeroNet 的 OneBot 配置文件读取 accessToken（支持通配符）")
    p.add_argument("--probe", action="store_true",
                   help="只探测版本/登录/状态，不进交互")
    p.add_argument("--connect-timeout", type=float, default=15.0)
    p.add_argument("--show-raw", type=int, default=3,
                   help="打印前 N 条原始事件，便于排查字段（默认 3）")
    args = p.parse_args()

    if args.token_json:
        args.token = load_token_from_json(args.token_json)

    try:
        sys.exit(asyncio.run(amain(args)))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
