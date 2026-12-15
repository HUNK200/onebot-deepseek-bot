"""本地看门狗：守护 fake_onebot 与 bot.py，挂了自动拉起。

用法：
    python tools/watchdog.py               # 守护 [假协议端 + bot.py]（本地模式）
    python tools/watchdog.py --no-fake     # 只守护 bot.py（真协议端在别处）
    python tools/watchdog.py --interval 5 --max-restarts 5

日志：
    logs/watchdog-YYYY-MM-DD.log    看门狗自己的记录
    logs/child-<name>-YYYY-MM-DD.log 子进程的 stdout/stderr

健康检查：
    1) 进程还活着吗（poll）
    2) bot.py：HTTP 端口（.env 的 HOST:PORT）能连上吗
       连续 3 次连不上 → 认为卡死 → 重启

注意：日志一律用 ASCII 符号（>> << [!] [x]），
Windows 控制台默认 GBK，打印 emoji 会抛 UnicodeEncodeError。
"""

from __future__ import annotations

import argparse
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LOGS = REPO / "logs"

# Windows 控制台编码兜底：遇到编不了的字符不崩，替换成 ?
try:
    sys.stdout.reconfigure(errors="replace")  # type: ignore[attr-defined]
except Exception:  # noqa: BLE001
    pass


# ----------------------------------------------------------------- 工具


def _today() -> str:
    return time.strftime("%Y-%m-%d")


def log(msg: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} [watchdog] {msg}"
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        print(line.encode("ascii", "replace").decode("ascii"), flush=True)
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / f"watchdog-{_today()}.log").open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


def read_dotenv() -> dict[str, str]:
    out: dict[str, str] = {}
    path = REPO / ".env"
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


# ----------------------------------------------------------------- 子进程


def spawn(name: str, cmd: list[str], state: dict) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    log_path = LOGS / f"child-{name.replace('.py', '')}-{_today()}.log"
    fh = log_path.open("a", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO),
        stdout=fh,
        stderr=subprocess.STDOUT,
    )
    state.update(proc=proc, fh=fh, started=time.time())
    log(f">> 启动 {name}（pid={proc.pid}）")


def stop(name: str, state: dict, timeout: float = 5.0) -> None:
    proc = state.get("proc")
    if proc is not None and proc.poll() is None:
        log(f"<< 停止 {name}（pid={proc.pid}）")
        proc.terminate()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
    fh = state.get("fh")
    if fh is not None and not fh.closed:
        fh.close()


# ----------------------------------------------------------------- 主流程


def main() -> int:
    parser = argparse.ArgumentParser(description="本地看门狗")
    parser.add_argument("--no-fake", action="store_true", help="不启动假协议端")
    parser.add_argument("--interval", type=float, default=5.0, help="巡检间隔（秒）")
    parser.add_argument("--max-restarts", type=int, default=5, help="单个子进程最大重启次数")
    parser.add_argument("--backoff", type=float, default=3.0, help="重启退避基数（秒）")
    parser.add_argument("--grace", type=float, default=20.0, help="启动后健康检查宽限期（秒）")
    args = parser.parse_args()

    env = read_dotenv()
    health_host = env.get("HOST", "127.0.0.1")
    health_port = int(env.get("PORT", "8080") or 8080)

    specs: list[tuple[str, list[str], bool]] = []
    if not args.no_fake:
        specs.append(("fake_onebot.py", [sys.executable, "tools/fake_onebot.py"], False))
    specs.append(("bot.py", [sys.executable, "bot.py"], True))

    states: dict[str, dict] = {}
    for name, cmd, health in specs:
        states[name] = {
            "cmd": cmd,
            "health": health,
            "restarts": 0,
            "unhealthy": 0,
            "fh": None,
            "proc": None,
            "started": 0.0,
        }
        spawn(name, cmd, states[name])

    log(
        f"看门狗启动：守护 {', '.join(states)}；巡检间隔 {args.interval}s；"
        f"健康检查 {health_host}:{health_port}"
    )

    try:
        while True:
            time.sleep(args.interval)
            for name, st in states.items():
                proc = st["proc"]
                if proc is None:
                    continue

                # 1) 进程退出？
                if proc.poll() is not None:
                    log(f"[!] {name} 已退出（code={proc.returncode}）")
                    st["restarts"] += 1
                    if st["restarts"] > args.max_restarts:
                        log(f"[x] {name} 重启次数超过上限（{args.max_restarts}），看门狗退出")
                        return 1
                    delay = min(60.0, args.backoff * (2 ** (st["restarts"] - 1)))
                    log(f"    {delay:.0f}s 后重启 {name}（第 {st['restarts']} 次）")
                    time.sleep(delay)
                    spawn(name, st["cmd"], st)
                    continue

                # 2) 端口健康检查（仅 bot.py，且过了宽限期）
                if st["health"] and time.time() - st["started"] > args.grace:
                    if port_open(health_host, health_port):
                        st["unhealthy"] = 0
                    else:
                        st["unhealthy"] += 1
                        log(
                            f"    {name} 端口 {health_host}:{health_port} 连不上"
                            f"（{st['unhealthy']}/3）"
                        )
                        if st["unhealthy"] >= 3:
                            log(f"[!] {name} 疑似卡死，重启")
                            stop(name, st)
                            st["restarts"] += 1
                            st["unhealthy"] = 0
                            spawn(name, st["cmd"], st)

    except KeyboardInterrupt:
        log("收到 Ctrl+C，停止子进程…")
    finally:
        for name, st in states.items():
            stop(name, st)
        log("看门狗已退出")
    return 0


if __name__ == "__main__":
    sys.exit(main())
