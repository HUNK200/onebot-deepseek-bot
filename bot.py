"""NoneBot2 入口。

启动：
    python bot.py

前置：
    1. QQ 已登录
    2. NeroNet 已启动并接入（提供 ws://127.0.0.1:3001）
    3. .env 已填好 ONEBOT_ACCESS_TOKEN 与 DEEPSEEK_API_KEY
"""

from __future__ import annotations

import nonebot
from nonebot.adapters.onebot.v11 import Adapter as OneBotV11Adapter


def main() -> None:
    nonebot.init()
    driver = nonebot.get_driver()
    driver.register_adapter(OneBotV11Adapter)
    nonebot.load_plugins("plugins")
    nonebot.run()


if __name__ == "__main__":
    main()
