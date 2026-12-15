"""多群 / 多人设测试：映射、优先级、回退、持久化。

直接运行：python plugins/deepseek_chat/tests/test_personas.py
"""

from __future__ import annotations

import asyncio
import json
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from memory import ConversationMemory  # noqa: E402
from personas import DEFAULT_ID, PersonaRegistry  # noqa: E402


def _registry(tmp: str, files: dict[str, str] | None = None, mapping: dict | None = None):
    root = pathlib.Path(tmp)
    pdir = root / "personas"
    pdir.mkdir(parents=True, exist_ok=True)
    for name, body in (files or {}).items():
        (pdir / f"{name}.md").write_text(body, encoding="utf-8")
    mpath = root / "personas.json"
    if mapping is not None:
        mpath.write_text(json.dumps(mapping, ensure_ascii=False), encoding="utf-8")
    return PersonaRegistry("默认人设", persona_dir=str(pdir), map_file=str(mpath))


def test_no_map_file_uses_default() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d)
        pid, prompt = reg.for_group(123)
        assert pid == DEFAULT_ID
        assert prompt == "默认人设"


def test_group_mapped_to_persona() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d, {"tech": "你是技术群的老哥"}, {"456": "tech"})
        pid, prompt = reg.for_group(456)
        assert pid == "tech"
        assert prompt == "你是技术群的老哥"


def test_unmapped_group_falls_back_to_default() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d, {"tech": "技术人设"}, {"456": "tech"})
        pid, prompt = reg.for_group(999)
        assert pid == DEFAULT_ID
        assert prompt == "默认人设"


def test_missing_persona_file_falls_back() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d, {}, {"456": "并不存在"})
        pid, prompt = reg.for_group(456)
        assert pid == DEFAULT_ID
        assert prompt == "默认人设"


def test_comments_stripped() -> None:
    with tempfile.TemporaryDirectory() as d:
        body = "# 注释\n你是猫娘\n# 又一条注释\n只喵\n"
        reg = _registry(d, {"cat": body}, {"456": "cat"})
        _, prompt = reg.for_group(456)
        assert prompt == "你是猫娘\n只喵"
        assert "#" not in prompt


def test_list_ids_skips_readme_and_underscore() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(
            d,
            {"tech": "t", "game": "g", "_draft": "x"},
            {},
        )
        (pathlib.Path(d) / "personas" / "README.md").write_text("# readme", encoding="utf-8")
        ids = reg.list_ids()
        assert ids[0] == DEFAULT_ID
        assert "tech" in ids and "game" in ids
        assert "_draft" not in ids
        assert "README" not in ids


def test_set_group_persists_to_json() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d, {"tech": "技术人设"}, {})
        reg.set_group(456, "tech")
        assert reg.for_group(456)[0] == "tech"

        raw = json.loads((pathlib.Path(d) / "personas.json").read_text(encoding="utf-8"))
        assert raw == {"456": "tech"}

        # 重新加载后仍然生效
        reg2 = _registry(d, {"tech": "技术人设"})
        assert reg2.for_group(456)[0] == "tech"


def test_set_group_default_removes_mapping() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d, {"tech": "技术人设"}, {"456": "tech"})
        reg.set_group(456, DEFAULT_ID)
        assert reg.for_group(456)[0] == DEFAULT_ID
        raw = json.loads((pathlib.Path(d) / "personas.json").read_text(encoding="utf-8"))
        assert "456" not in raw


def test_multiple_groups_share_persona() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d, {"tech": "技术人设"}, {"1": "tech", "2": "tech"})
        assert reg.for_group(1)[0] == "tech"
        assert reg.for_group(2)[0] == "tech"


def test_current_id_for_unknown_group() -> None:
    with tempfile.TemporaryDirectory() as d:
        reg = _registry(d, {"tech": "t"}, {"456": "tech"})
        assert reg.current_id(456) == "tech"
        assert reg.current_id(999) == DEFAULT_ID


# ---------------------------------------------------------------- memory 联动


def test_memory_run_accepts_system_prompt_override() -> None:
    seen: list[str] = []

    async def responder(messages):
        seen.append(messages[0]["content"])
        return "ok"

    mem = ConversationMemory("默认提示")

    async def main():
        await mem.run(("group", 1, 2), "你好", responder)
        await mem.run(("group", 1, 2), "再来", responder, system_prompt="另一个提示")

    asyncio.run(main())
    assert seen[0] == "默认提示"
    assert seen[1] == "另一个提示"


def test_memory_reset_group_only_clears_that_group() -> None:
    mem = ConversationMemory("p")

    async def responder(messages):
        return "ok"

    async def main():
        await mem.run(("group", 1, 10), "a", responder)
        await mem.run(("group", 1, 11), "b", responder)
        await mem.run(("group", 2, 10), "c", responder)
        cleared = mem.reset_group(1)
        return cleared, mem.turn_count(("group", 1, 10)), mem.turn_count(("group", 2, 10))

    cleared, g1, g2 = asyncio.run(main())
    assert cleared == 2
    assert g1 == 0
    assert g2 == 2


def test_map_file_with_bom() -> None:
    """Windows PowerShell 的 UTF8 会带 BOM，读的时候要能消化。"""
    with tempfile.TemporaryDirectory() as d:
        root = pathlib.Path(d)
        (root / "personas").mkdir(parents=True, exist_ok=True)
        (root / "personas" / "tech.md").write_text("技术人设", encoding="utf-8")
        (root / "personas.json").write_text('{"456": "tech"}', encoding="utf-8-sig")
        reg = PersonaRegistry(
            "默认人设",
            persona_dir=str(root / "personas"),
            map_file=str(root / "personas.json"),
        )
        assert reg.for_group(456)[0] == "tech"


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS  {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL  {name}: {exc}")
    print("全部通过" if failures == 0 else f"{failures} 个失败")
    sys.exit(1 if failures else 0)
