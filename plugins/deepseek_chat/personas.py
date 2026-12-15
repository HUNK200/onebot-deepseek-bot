"""多群 / 多人设。

数据模型（借鉴 AstrBot 的 Persona / nonebot-plugin-real-netizens 的角色卡）：

    personas.json        群号 → 人设 id
    personas/<id>.md     人设提示词（# 开头的行为注释）

解析优先级：

    1. personas.json[群号] 指向的 personas/<id>.md（非空）
    2. persona.md（根目录默认人设，见 config.py）
    3. 内置默认 DEFAULT_SYSTEM_PROMPT

同一套人设可以被多个群复用（映射表指向同一个 id）。
"""

from __future__ import annotations

import json
import logging
import pathlib

try:  # 作为插件包导入（正常路径）
    from .config import _read_persona_file, _resolve_path
except ImportError:  # 直接作为顶层模块导入（单测 / 独立脚本）
    from config import _read_persona_file, _resolve_path

logger = logging.getLogger("deepseek_chat.personas")

DEFAULT_ID = "default"

_SKIP_STEMS = {"readme"}


def _is_persona_file(path: pathlib.Path) -> bool:
    stem = path.stem
    return not (stem.lower() in _SKIP_STEMS or stem.startswith("_") or "." in stem)


class PersonaRegistry:
    """群 → 人设 的映射与提示词加载。"""

    def __init__(
        self,
        default_prompt: str,
        *,
        persona_dir: str = "personas",
        map_file: str = "personas.json",
    ) -> None:
        self.default_prompt = default_prompt
        self.dir = _resolve_path(persona_dir)
        self.map_path = _resolve_path(map_file)
        self._map: dict[int, str] = {}
        self._cache: dict[str, str] = {}
        self.reload()

    # ---------------------------------------------------------- 读写

    def reload(self) -> None:
        """重新读 personas.json 并清空提示词缓存（改文件后调用）。"""
        self._map = self._load_map()
        self._cache = {}

    def _load_map(self) -> dict[int, str]:
        if not self.map_path.exists():
            return {}
        try:
            raw = json.loads(self.map_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            logger.warning("personas.json 解析失败（%s），按无映射处理", exc)
            return {}

        out: dict[int, str] = {}
        if isinstance(raw, dict):
            for key, value in raw.items():
                try:
                    out[int(key)] = str(value).strip()
                except (TypeError, ValueError):
                    continue
        return out

    def _save_map(self) -> None:
        data = {str(gid): pid for gid, pid in sorted(self._map.items())}
        try:
            self.map_path.parent.mkdir(parents=True, exist_ok=True)
            self.map_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("写入 personas.json 失败：%s", exc)

    # ---------------------------------------------------------- 查询

    def prompt_for(self, persona_id: str) -> str:
        """按 id 取提示词；不存在/为空返回空串。"""
        if persona_id == DEFAULT_ID:
            return self.default_prompt
        if persona_id in self._cache:
            return self._cache[persona_id]
        body = _read_persona_file(str(self.dir / f"{persona_id}.md"))
        if body:
            self._cache[persona_id] = body
        return body

    def list_ids(self) -> list[str]:
        """可用人设 id 列表（第一个永远是 default）。"""
        ids = [DEFAULT_ID]
        if self.dir.is_dir():
            for path in sorted(self.dir.glob("*.md")):
                if _is_persona_file(path):
                    ids.append(path.stem)
        return ids

    def current_id(self, group_id: int | None) -> str:
        """该群当前生效的人设 id（未映射/文件丢失时是 default）。"""
        if group_id is None:
            return DEFAULT_ID
        pid = self._map.get(int(group_id))
        if not pid:
            return DEFAULT_ID
        if pid == DEFAULT_ID or self.prompt_for(pid):
            return pid
        return DEFAULT_ID

    def for_group(self, group_id: int | None) -> tuple[str, str]:
        """返回 (人设 id, 提示词)。"""
        if group_id is not None:
            pid = self._map.get(int(group_id))
            if pid:
                prompt = self.prompt_for(pid)
                if prompt:
                    return pid, prompt
                logger.warning(
                    "群 %s 绑定的人设 %r 不存在或为空（personas/%s.md）；回退默认人设",
                    group_id,
                    pid,
                    pid,
                )
        return DEFAULT_ID, self.default_prompt

    # ---------------------------------------------------------- 修改

    def set_group(self, group_id: int, persona_id: str) -> None:
        """把某个群的人设设为 persona_id；设为 default 即清除映射。"""
        if persona_id == DEFAULT_ID:
            self._map.pop(int(group_id), None)
        else:
            self._map[int(group_id)] = persona_id
        self._save_map()
