"""DeepSeek 连通性自检：读 .env，发一次真实请求，打印回复与用量。

用法：
    python tools/test_deepseek.py                 # 用默认问题
    python tools/test_deepseek.py "帮我写个请假条"  # 自定义问题

不需要 QQ 和任何协议端，只验证 key、网络和模型名。
"""

from __future__ import annotations

import asyncio
import pathlib
import sys

PLUGIN_DIR = pathlib.Path(__file__).resolve().parents[1] / "plugins" / "deepseek_chat"
sys.path.insert(0, str(PLUGIN_DIR))

from client import DeepSeekClient, DeepSeekError  # noqa: E402
from config import Settings  # noqa: E402


async def amain(question: str) -> int:
    settings = Settings.from_env()
    print("配置:", settings.safe_repr())

    if not settings.api_key:
        print()
        print("❌ 没有读到 DEEPSEEK_API_KEY")
        print("   1. 复制 .env.example 为 .env")
        print("   2. 填 DEEPSEEK_API_KEY=sk-...")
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

    print(f"\n→ {question}\n")
    try:
        result = await client.chat(
            [
                {"role": "system", "content": settings.system_prompt},
                {"role": "user", "content": question},
            ]
        )
    except DeepSeekError as exc:
        print(f"❌ 调用失败: {exc}")
        return 1
    finally:
        await client.aclose()

    print(f"← {result.text}\n")
    print(
        f"用量: prompt={result.prompt_tokens} completion={result.completion_tokens} "
        f"total={result.total_tokens} model={result.model} finish={result.finish_reason}"
    )
    return 0


if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "用一句话介绍你自己，20 字以内"
    sys.exit(asyncio.run(amain(question)))
