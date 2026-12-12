"""输出清洗与限流。

清洗是为 QQ 服务的：
- QQ 不渲染 Markdown，`**加粗**`、`# 标题`、``` 代码围栏 会变成噪音
- `[CQ:` 开头的文本可能被协议端当成 CQ 码执行，必须拦掉
- 群消息有长度上限，超长会被截断甚至拒发
"""

from __future__ import annotations

import re
import time
from collections import deque
from typing import Deque, Hashable

_CODE_FENCE = re.compile(r"```[A-Za-z0-9_+#.\-]*")
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_BOLD_STAR = re.compile(r"\*\*(.+?)\*\*", re.S)
_BOLD_UNDER = re.compile(r"__(.+?)__", re.S)
_HEADING = re.compile(r"^#{1,6}\s*", re.M)
_QUOTE = re.compile(r"^>\s?", re.M)
_MD_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_CQ_CODE = re.compile(r"\[CQ:[^\]]*\]")
_MULTI_NL = re.compile(r"\n{3,}")
_SPACES = re.compile(r"[ \t]{2,}")

ELLIPSIS = "…"


def clean_output(text: str, *, max_len: int = 500) -> str:
    """把模型输出整理成适合发到 QQ 的纯文本。"""
    if not text:
        return ""

    out = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    out = _CODE_FENCE.sub("", out)           # 去掉围栏标记，保留代码内容
    out = _MD_LINK.sub(r"\1", out)           # [文字](链接) -> 文字
    out = _BOLD_STAR.sub(r"\1", out)
    out = _BOLD_UNDER.sub(r"\1", out)
    out = _INLINE_CODE.sub(r"\1", out)
    out = _HEADING.sub("", out)
    out = _QUOTE.sub("", out)

    out = _CQ_CODE.sub("", out)              # 完整 CQ 码直接删
    out = out.replace("[CQ:", "［CQ:")       # 残缺的也让它失效
    out = out.replace("[cq:", "［cq:")

    out = _MULTI_NL.sub("\n\n", out)
    out = _SPACES.sub(" ", out)
    out = out.strip()

    if max_len > 0 and len(out) > max_len:
        out = out[: max_len - len(ELLIPSIS)].rstrip() + ELLIPSIS
    return out


class RateLimiter:
    """滑动窗口限流：每个 key 在 window 秒内最多 limit 次。"""

    def __init__(
        self,
        limit: int = 3,
        window: float = 60.0,
        clock=time.monotonic,
    ) -> None:
        self.limit = max(1, limit)
        self.window = max(1.0, window)
        self._clock = clock
        self._hits: dict[Hashable, Deque[float]] = {}

    def _recent(self, key: Hashable, now: float) -> Deque[float]:
        hits = self._hits.setdefault(key, deque())
        cutoff = now - self.window
        while hits and hits[0] <= cutoff:
            hits.popleft()
        return hits

    def allow(self, key: Hashable) -> bool:
        """允许则记录一次并返回 True；超限返回 False。"""
        now = self._clock()
        hits = self._recent(key, now)
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True

    def retry_after(self, key: Hashable) -> float:
        """还要等多少秒才能再发。"""
        now = self._clock()
        hits = self._recent(key, now)
        if len(hits) < self.limit:
            return 0.0
        return max(0.0, self.window - (now - hits[0]))

    def reset(self, key: Hashable | None = None) -> None:
        if key is None:
            self._hits.clear()
        else:
            self._hits.pop(key, None)
