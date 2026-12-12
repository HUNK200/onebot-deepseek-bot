"""client.py 的行为测试：用假的 create 函数模拟 API，不联网、不需要 key。

直接运行：python plugins/deepseek_chat/tests/test_client.py
"""

from __future__ import annotations

import asyncio
import pathlib
import sys
from types import SimpleNamespace

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from client import (  # noqa: E402
    DeepSeekClient,
    DeepSeekEmptyReply,
    DeepSeekError,
    DeepSeekTimeout,
)


class RateLimitError(Exception):
    """名字与 openai.RateLimitError 一致，_retryable 靠名字+状态码判断。"""

    status_code = 429


class AuthenticationError(Exception):
    status_code = 401


def _response(text: str, prompt: int = 12, completion: int = 7):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=text), finish_reason="stop")],
        usage=SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion),
        model="deepseek-flash",
    )


def _fake_create(script):
    """script 里依次是异常或返回值；用完后一直返回最后一个。"""
    calls = {"count": 0, "payloads": []}

    async def create(**kwargs):
        calls["payloads"].append(kwargs)
        index = min(calls["count"], len(script) - 1)
        calls["count"] += 1
        item = script[index]
        if isinstance(item, Exception):
            raise item
        return item

    return create, calls


async def _no_sleep(_delay: float) -> None:
    return None


def _client(script, **kwargs) -> tuple[DeepSeekClient, dict]:
    create, calls = _fake_create(script)
    client = DeepSeekClient(create=create, sleep=_no_sleep, **kwargs)
    return client, calls


def test_success_parses_text_and_usage() -> None:
    client, calls = _client([_response("你好呀")])
    result = asyncio.run(client.chat([{"role": "user", "content": "hi"}]))

    assert result.text == "你好呀"
    assert result.prompt_tokens == 12
    assert result.completion_tokens == 7
    assert result.total_tokens == 19
    assert calls["count"] == 1


def test_payload_disables_thinking_and_uses_flash() -> None:
    client, calls = _client([_response("ok")], model="deepseek-flash", max_tokens=321)
    asyncio.run(client.chat([{"role": "user", "content": "hi"}]))

    payload = calls["payloads"][0]
    assert payload["model"] == "deepseek-flash"
    assert payload["max_tokens"] == 321
    assert payload["stream"] is False
    assert payload["extra_body"] == {"thinking": {"type": "disabled"}}


def test_can_keep_thinking_enabled() -> None:
    client, calls = _client([_response("ok")], disable_thinking=False)
    asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    assert "extra_body" not in calls["payloads"][0]


def test_retry_then_success() -> None:
    client, calls = _client([RateLimitError("429"), _response("第二次成功")], max_retries=2)
    result = asyncio.run(client.chat([{"role": "user", "content": "hi"}]))

    assert result.text == "第二次成功"
    assert calls["count"] == 2


def test_retry_exhausted_raises() -> None:
    client, calls = _client([RateLimitError("429")], max_retries=2)
    try:
        asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    except DeepSeekError as exc:
        assert "重试" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("应当抛出 DeepSeekError")
    assert calls["count"] == 3  # 1 次原始 + 2 次重试


def test_auth_error_not_retried() -> None:
    client, calls = _client([AuthenticationError("401"), _response("不该到这里")])
    try:
        asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    except DeepSeekError:
        pass
    else:  # pragma: no cover
        raise AssertionError("应当抛出 DeepSeekError")
    assert calls["count"] == 1


def test_empty_reply_raises() -> None:
    client, _ = _client([_response("   ")])
    try:
        asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    except DeepSeekEmptyReply:
        pass
    else:  # pragma: no cover
        raise AssertionError("应当抛出 DeepSeekEmptyReply")


def test_timeout_raises() -> None:
    async def slow_create(**_kwargs):
        await asyncio.sleep(0.3)
        return _response("太晚了")

    client = DeepSeekClient(create=slow_create, timeout=0.05, max_retries=0, sleep=_no_sleep)
    try:
        asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    except DeepSeekTimeout:
        pass
    else:  # pragma: no cover
        raise AssertionError("应当抛出 DeepSeekTimeout")


def test_missing_api_key_defers_error_to_call() -> None:
    # 构造不应抛错：否则 NoneBot 会因插件导入失败而跳过整个插件
    client = DeepSeekClient(api_key="")
    assert client.configured is False

    try:
        asyncio.run(client.chat([{"role": "user", "content": "hi"}]))
    except DeepSeekError as exc:
        assert "DEEPSEEK_API_KEY" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("应当抛出 DeepSeekError")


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
    print("全部通过" if failures == 0 else f"{failures} 个失败")
    sys.exit(1 if failures else 0)
