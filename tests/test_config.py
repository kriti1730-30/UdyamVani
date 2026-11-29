from pathlib import Path

from app.config import Settings, get_settings

ROOT = Path(__file__).resolve().parents[1]


def env_example_names() -> set[str]:
    names = set()
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            names.add(line.split("=", 1)[0].strip())
    return names


def test_settings_have_exactly_the_names_in_env_example():
    assert {name.upper() for name in Settings.model_fields} == env_example_names()


def test_settings_are_read_from_an_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "STT_PROVIDER=someprovider\n"
        "CHANNELS=web, meta\n"
        "DEMO_MODE=false\n"
        "DELETE_AFTER_SILENCE_DAYS=30\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env_file)
    assert settings.stt_provider == "someprovider"
    assert settings.channel_list == ["web", "meta"]
    assert settings.demo_mode is False
    assert settings.delete_after_silence_days == 30


def test_env_example_loads_as_settings():
    settings = Settings(_env_file=ROOT / ".env.example")
    assert settings.language_list == ["hi", "en", "gu", "mr", "ta", "te"]
    assert settings.default_language == "hi"
    assert settings.channel_list == ["meta", "web"]


def test_environment_variables_override_the_env_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("TTS_PROVIDER=from-file\n", encoding="utf-8")
    monkeypatch.setenv("TTS_PROVIDER", "from-environment")
    assert Settings(_env_file=env_file).tts_provider == "from-environment"


def test_tests_run_with_mock_providers_and_no_keys():
    settings = get_settings()
    assert settings.stt_provider == settings.tts_provider == settings.translate_provider == "mock"
    assert not any(
        [settings.stt_api_key, settings.tts_api_key, settings.translate_api_key, settings.nlu_api_key]
    )
    assert not settings.whatsapp_access_token
