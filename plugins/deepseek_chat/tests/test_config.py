"""config.py 的测试：key 的解析优先级、群号解析、数值兜底。

直接运行：python plugins/deepseek_chat/tests/test_config.py
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from config import Settings  # noqa: E402


def _key_file(tmpdir: str, text: str) -> str:
    path = pathlib.Path(tmpdir) / "key.txt"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_env_key_wins_over_file() -> None:
    with tempfile.TemporaryDirectory() as d:
        kf = _key_file(d, "sk-from-file\n")
        settings = Settings.from_env(
            {"DEEPSEEK_API_KEY": "sk-from-env", "DEEPSEEK_KEY_FILE": kf}
        )
        assert settings.api_key == "sk-from-env"


def test_blank_env_falls_back_to_file() -> None:
    with tempfile.TemporaryDirectory() as d:
        kf = _key_file(d, "sk-from-file\n")
        settings = Settings.from_env(
            {"DEEPSEEK_API_KEY": "   ", "DEEPSEEK_KEY_FILE": kf}
        )
        assert settings.api_key == "sk-from-file"


def test_key_file_skips_comments_and_blank_lines() -> None:
    with tempfile.TemporaryDirectory() as d:
        kf = _key_file(d, "# 注释\n\n  \nsk-real-key  \nsk-second\n")
        settings = Settings.from_env({"DEEPSEEK_KEY_FILE": kf})
        assert settings.api_key == "sk-real-key"


def test_missing_key_file_yields_empty() -> None:
    settings = Settings.from_env({"DEEPSEEK_KEY_FILE": "no/such/path.txt"})
    assert settings.api_key == ""


def test_default_key_file_path_is_relative_to_repo() -> None:
    # 不设置 DEEPSEEK_KEY_FILE 时，应去读 secrets/deepseek_api_key.txt；
    # 该文件若只有注释，则 api_key 为空（不应报错）
    settings = Settings.from_env({})
    assert isinstance(settings.api_key, str)


def test_group_ids_parsing() -> None:
    assert Settings.from_env({"BOT_ALLOWED_GROUPS": "[123, 456]"}).allowed_groups == frozenset(
        {123, 456}
    )
    assert Settings.from_env({"BOT_ALLOWED_GROUPS": "111,222"}).allowed_groups == frozenset(
        {111, 222}
    )
    # 全角逗号也能分隔（int() 本身接受全角数字，这里验的是分隔符归一化）
    assert Settings.from_env({"BOT_ALLOWED_GROUPS": "123，456"}).allowed_groups == frozenset(
        {123, 456}
    )
    assert Settings.from_env({}).allowed_groups == frozenset()


def test_number_fallbacks() -> None:
    settings = Settings.from_env(
        {"BOT_RATE_LIMIT": "abc", "DEEPSEEK_TEMPERATURE": "", "DEEPSEEK_TIMEOUT": "15"}
    )
    assert settings.rate_limit == 3
    assert settings.temperature == 1.3
    assert settings.timeout == 15.0


def test_safe_repr_hides_key() -> None:
    settings = Settings.from_env({"DEEPSEEK_API_KEY": "sk-super-secret-value"})
    text = settings.safe_repr()
    assert "sk-super-secret-value" not in text
    assert "已设置" in text


def _sane_env(**overrides) -> dict[str, str]:
    env = {
        "DEEPSEEK_API_KEY": "sk-x",
        "BOT_ALLOWED_GROUPS": "123",
        "BOT_RATE_LIMIT": "10",
        "BOT_RATE_WINDOW": "60",
        "DEEPSEEK_MAX_TOKENS": "800",
        "BOT_MAX_HISTORY_CHARS": "4000",
        "BOT_REPLY_MAX_LEN": "500",
        "BOT_SESSION_TTL": "1800",
        "DEEPSEEK_TIMEOUT": "60",
        "DEEPSEEK_TEMPERATURE": "1.3",
    }
    env.update({k: str(v) for k, v in overrides.items()})
    return env


def test_check_passes_on_sane_config() -> None:
    assert Settings.from_env(_sane_env()).check() == []


def test_check_flags_bad_rate_limit() -> None:
    notes = " ".join(Settings.from_env(_sane_env(BOT_RATE_LIMIT=0)).check())
    assert "BOT_RATE_LIMIT" in notes


def test_check_flags_bad_window_and_timeout() -> None:
    notes = " ".join(
        Settings.from_env(_sane_env(BOT_RATE_WINDOW=0, DEEPSEEK_TIMEOUT=1)).check()
    )
    assert "BOT_RATE_WINDOW" in notes
    assert "DEEPSEEK_TIMEOUT" in notes


def test_check_flags_missing_key() -> None:
    env = _sane_env()
    env["DEEPSEEK_API_KEY"] = ""
    env["DEEPSEEK_KEY_FILE"] = "no/such/file.txt"
    notes = " ".join(Settings.from_env(env).check())
    assert "API Key" in notes


def test_check_flags_empty_group_whitelist() -> None:
    notes = " ".join(Settings.from_env(_sane_env(BOT_ALLOWED_GROUPS="")).check())
    assert "BOT_ALLOWED_GROUPS" in notes


def test_check_flags_oversized_values() -> None:
    notes = " ".join(
        Settings.from_env(
            _sane_env(
                DEEPSEEK_MAX_TOKENS=9000,
                BOT_REPLY_MAX_LEN=5000,
                BOT_MAX_HISTORY_CHARS=99999,
                BOT_SESSION_TTL=5,
            )
        ).check()
    )
    for token in ("MAX_TOKENS", "REPLY_MAX_LEN", "MAX_HISTORY_CHARS", "SESSION_TTL"):
        assert token in notes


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
