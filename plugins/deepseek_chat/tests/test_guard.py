"""guard.py 的行为测试：输出清洗 + 限流。无网络、无依赖。

直接运行：python plugins/deepseek_chat/tests/test_guard.py
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from guard import RateLimiter, clean_output  # noqa: E402


def test_strip_bold_and_heading() -> None:
    out = clean_output("## 标题\n这是**加粗**的文字")
    assert out == "标题\n这是加粗的文字"


def test_strip_code_fence_but_keep_body() -> None:
    out = clean_output("看这段：\n```python\nprint(1)\n```\n完事")
    assert "print(1)" in out
    assert "```" not in out


def test_strip_inline_code_and_link() -> None:
    out = clean_output("运行 `pip install x`，详见[官方文档](https://example.com)")
    assert out == "运行 pip install x，详见官方文档"


def test_strip_blockquote_and_extra_blank_lines() -> None:
    out = clean_output("> 引用一行\n\n\n\n正文")
    assert out == "引用一行\n\n正文"


def test_cq_code_fully_removed() -> None:
    out = clean_output("你好[CQ:face,id=1]世界")
    assert out == "你好世界"


def test_partial_cq_is_neutralized() -> None:
    # 残缺的 CQ 码不能被协议端当成指令执行
    out = clean_output("试试 [CQ:at,qq=all")
    assert "[CQ:" not in out
    assert "［CQ:" in out


def test_truncate_with_ellipsis() -> None:
    out = clean_output("一" * 100, max_len=10)
    assert len(out) == 10
    assert out.endswith("…")


def test_empty_input() -> None:
    assert clean_output("") == ""
    assert clean_output("   ", max_len=10) == ""


def test_crlf_normalized() -> None:
    assert clean_output("第一行\r\n第二行") == "第一行\n第二行"


def test_rate_limiter_allows_then_blocks() -> None:
    now = [0.0]
    rl = RateLimiter(limit=3, window=60, clock=lambda: now[0])

    assert rl.allow("u") is True
    assert rl.allow("u") is True
    assert rl.allow("u") is True
    assert rl.allow("u") is False

    # 另一个用户不受影响
    assert rl.allow("v") is True


def test_rate_limiter_window_slides() -> None:
    now = [0.0]
    rl = RateLimiter(limit=2, window=10, clock=lambda: now[0])

    assert rl.allow("u") is True
    assert rl.allow("u") is True
    assert rl.allow("u") is False

    now[0] = 11.0  # 窗口滑过去了
    assert rl.allow("u") is True


def test_retry_after() -> None:
    now = [0.0]
    rl = RateLimiter(limit=2, window=30, clock=lambda: now[0])

    assert rl.allow("u") is True
    assert rl.retry_after("u") == 0.0  # 未达上限，不阻塞

    assert rl.allow("u") is True
    assert rl.allow("u") is False  # 第 3 次被拦
    assert 29.0 < rl.retry_after("u") <= 30.0

    now[0] = 10.0
    assert 19.0 < rl.retry_after("u") <= 20.0


def test_reset() -> None:
    now = [0.0]
    rl = RateLimiter(limit=1, window=60, clock=lambda: now[0])
    assert rl.allow("u") is True
    assert rl.allow("u") is False
    rl.reset("u")
    assert rl.allow("u") is True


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
