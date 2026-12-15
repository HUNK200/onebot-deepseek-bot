"""NoneBot2 入口。

启动：
    python bot.py

前置：
    1. 协议端在跑（真机：NeroNet；本地测试：tools/fake_onebot.py）
    2. .env 已填好 ONEBOT_ACCESS_TOKEN 与 DEEPSEEK_API_KEY

日志：
    终端输出 + logs/bot-YYYY-MM-DD.log（按天切分，默认保留 14 天）
"""

from __future__ import annotations

import os
from pathlib import Path

import nonebot
from nonebot.adapters.onebot.v11 import Adapter as OneBotV11Adapter


def setup_file_logging() -> None:
    """把日志同时写到 logs/bot-YYYY-MM-DD.log（按天切分）。"""
    from nonebot.log import logger

    log_dir = Path(os.environ.get("LOG_DIR", "logs"))
    log_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("LOG_DIR", str(log_dir))

    raw_level = getattr(nonebot.get_driver().config, "log_level", "INFO")
    level = raw_level if isinstance(raw_level, int) else str(raw_level).upper()
    retention = os.environ.get("LOG_RETENTION", "14 days")

    logger.add(
        log_dir / "bot-{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention=retention,
        encoding="utf-8",
        enqueue=True,
        level=level,
        backtrace=False,
        diagnose=False,
    )


def main() -> None:
    nonebot.init()
    setup_file_logging()
    driver = nonebot.get_driver()
    driver.register_adapter(OneBotV11Adapter)
    nonebot.load_plugins("plugins")
    nonebot.run()


if __name__ == "__main__":
    main()
