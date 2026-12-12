"""人设解析的测试：优先级、注释剥离、回落。

直接运行：python plugins/deepseek_chat/tests/test_persona.py
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from config import DEFAULT_SYSTEM_PROMPT, Settings  # noqa: E402


def _persona(tmpdir: str, text: str) -> str:
    path = pathlib.Path(tmpdir) / "persona.md"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_env_prompt_wins_over_persona() -> None:
    with tempfile.TemporaryDirectory() as d:
        pf = _persona(d, "我是文件人设\n")
        settings = Settings.from_env(
            {"DEEPSEEK_SYSTEM_PROMPT": "我是环境变量人设", "BOT_PERSONA_FILE": pf}
        )
        assert settings.system_prompt == "我是环境变量人设"


def test_persona_file_used_when_env_empty() -> None:
    with tempfile.TemporaryDirectory() as d:
        pf = _persona(d, "你是一只猫，只说喵。\n")
        settings = Settings.from_env({"BOT_PERSONA_FILE": pf})
        assert settings.system_prompt == "你是一只猫，只说喵。"


def test_persona_comments_stripped() -> None:
    with tempfile.TemporaryDirectory() as d:
        pf = _persona(d, "# 这是注释\n\n你是助手\n# 又一条注释\n说话要短\n")
        settings = Settings.from_env({"BOT_PERSONA_FILE": pf})
        assert settings.system_prompt == "你是助手\n说话要短"
        assert "#" not in settings.system_prompt


def test_missing_persona_falls_back_to_default() -> None:
    settings = Settings.from_env({"BOT_PERSONA_FILE": "no/such/persona.md"})
    assert settings.system_prompt == DEFAULT_SYSTEM_PROMPT


def test_comment_only_persona_falls_back_to_default() -> None:
    with tempfile.TemporaryDirectory() as d:
        pf = _persona(d, "# 只有注释\n# 什么都没有\n")
        settings = Settings.from_env({"BOT_PERSONA_FILE": pf})
        assert settings.system_prompt == DEFAULT_SYSTEM_PROMPT


def test_repo_persona_example_is_usable() -> None:
    # 仓库里的模板去掉注释后应当是一段非空人设
    example = pathlib.Path(__file__).resolve().parents[3] / "persona.example.md"
    if not example.exists():
        return
    settings = Settings.from_env({"BOT_PERSONA_FILE": str(example)})
    assert settings.system_prompt != DEFAULT_SYSTEM_PROMPT
    assert len(settings.system_prompt) > 100
    assert not settings.system_prompt.lstrip().startswith("#")


def test_safe_repr_shows_persona_length() -> None:
    settings = Settings.from_env({"DEEPSEEK_SYSTEM_PROMPT": "短人设"})
    assert "persona=3字" in settings.safe_repr()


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
