"""打印当前生效的配置 + 参数检查。

不启动 NoneBot、不连 QQ、不调模型，纯读配置。

用法：
    python tools/show_config.py
"""

from __future__ import annotations

import os
import pathlib
import sys

PLUGIN_DIR = pathlib.Path(__file__).resolve().parents[1] / "plugins" / "deepseek_chat"
sys.path.insert(0, str(PLUGIN_DIR))

from config import (  # noqa: E402
    DEFAULT_KEY_FILE,
    DEFAULT_PERSONA_FILE,
    DEFAULT_SYSTEM_PROMPT,
    Settings,
)


def _mask(value: str) -> str:
    if not value:
        return "(未设置)"
    if len(value) <= 10:
        return value[:2] + "***"
    return f"{value[:6]}…{value[-4:]}（{len(value)} 字符）"


def _row(name: str, value, note: str = "") -> None:
    line = f"  {name:<24}{value}"
    if note:
        line += f"    {note}"
    print(line)


def main() -> int:
    settings = Settings.from_env()

    env_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if env_key:
        key_source = "环境变量 / .env"
    elif settings.api_key:
        key_source = f"文件 {os.environ.get('DEEPSEEK_KEY_FILE', DEFAULT_KEY_FILE)}"
    else:
        key_source = "未配置"

    persona_file = os.environ.get("BOT_PERSONA_FILE") or DEFAULT_PERSONA_FILE
    if settings.system_prompt == DEFAULT_SYSTEM_PROMPT:
        persona_source = "内置默认"
    elif os.environ.get("DEEPSEEK_SYSTEM_PROMPT", "").strip():
        persona_source = "DEEPSEEK_SYSTEM_PROMPT"
    else:
        persona_source = f"文件 {persona_file}"

    print("=" * 72)
    print("生效配置")
    print("=" * 72)

    _row("模型", settings.model)
    _row("Base URL", settings.base_url)
    _row("API Key", _mask(settings.api_key), key_source)
    _row("温度", settings.temperature)
    _row("最大输出 tokens", settings.max_tokens)
    _row("超时", f"{settings.timeout}s")
    _row("重试次数", settings.max_retries)

    print()
    _row("人设来源", persona_source)
    _row("人设长度", f"{len(settings.system_prompt)} 字")

    print()
    _row("允许的群", sorted(settings.allowed_groups) or "不限制（任何群都响应）")
    _row("限流", f"{settings.rate_limit} 次 / {settings.rate_window:g} 秒", "SUPERUSERS 不受限")
    _row("历史预算", f"{settings.max_history_chars} 字")
    _row("会话 TTL", f"{settings.session_ttl:g} 秒")
    _row("回复截断", f"{settings.reply_max_len} 字")

    print()
    print("=" * 72)
    print("参数检查")
    print("=" * 72)

    notes = settings.check()
    if not notes:
        print("  ✅ 没有发现问题")
    else:
        for note in notes:
            print(f"  ⚠️  {note}")

    print()
    print("提示：改完 .env 或 persona.md 需要重启 bot.py 才生效。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
