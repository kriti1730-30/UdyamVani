from pathlib import Path

from app import config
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


def test_a_server_started_in_another_folder_reads_the_project_env(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    (project / ".env").write_text("ENABLE_LANE_A=true\nSTT_PROVIDER=sarvam\n", encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    monkeypatch.setattr(config, "ENV_FILE", (str(project / ".env"), ".env"))
    config.get_settings.cache_clear()
    assert config.get_settings().enable_lane_a is True
    read, looked = config.env_files()
    assert read == [(project / ".env").resolve()] and len(looked) == 2
    # A .env in the start folder wins over the project's.
    (elsewhere / ".env").write_text("STT_PROVIDER=xai\n", encoding="utf-8")
    config.get_settings.cache_clear()
    assert config.get_settings().stt_provider == "xai"
    assert config.get_settings().enable_lane_a is True


def test_the_default_env_file_is_the_project_folders():
    assert str(config.PROJECT_DIR / ".env") in config.ENV_FILE_DEFAULT


def test_one_sarvam_key_fills_the_sarvam_providers_keys_only():
    sarvam = dict(sarvam_api_key="k", stt_provider="sarvam", tts_provider="sarvam", translate_provider="sarvam",
                  nlu_provider="llm", nlu_base_url="https://api.sarvam.ai/v1")
    filled = Settings(_env_file=None, **sarvam)
    assert (filled.stt_api_key, filled.tts_api_key, filled.translate_api_key, filled.nlu_api_key) == ("k",) * 4
    # Understanding on another host never gets the Sarvam key.
    for url in ("https://api.x.ai/v1", "https://evilsarvam.ai/v1", "https://api.sarvam.ai.example.com/v1",
                "http://api.sarvam.ai/v1"):
        assert Settings(_env_file=None, **{**sarvam, "nlu_base_url": url}).nlu_api_key == ""
    # The mock stays keyless, an explicit key is kept, and no Sarvam key fills nothing.
    assert Settings(_env_file=None, **{**sarvam, "stt_provider": "mock"}).stt_api_key == ""
    assert Settings(_env_file=None, **{**sarvam, "tts_api_key": "own"}).tts_api_key == "own"
    assert Settings(_env_file=None, **{**sarvam, "sarvam_api_key": ""}).stt_api_key == ""


def test_render_secret_files_are_read_and_environment_variables_win(tmp_path, monkeypatch):
    (tmp_path / "SARVAM_API_KEY").write_text("from-secret-file" + chr(10), encoding="utf-8")  # Render adds no newline, an editor might
    monkeypatch.setattr(config, "SECRETS_DIR", str(tmp_path))
    config.get_settings.cache_clear()
    assert config.get_settings().sarvam_api_key == "from-secret-file"
    monkeypatch.setenv("SARVAM_API_KEY", "from-environment")
    config.get_settings.cache_clear()
    assert config.get_settings().sarvam_api_key == "from-environment"
    monkeypatch.setattr(config, "SECRETS_DIR", str(tmp_path / "missing"))  # no folder: no error
    config.get_settings.cache_clear()
    assert config.secrets_dir() is None and config.get_settings().sarvam_api_key == "from-environment"
