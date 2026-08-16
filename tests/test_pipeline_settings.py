import json

from core.pipeline import _load_settings


def test_load_settings_reads_json_file(tmp_path):
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(json.dumps({"stt": {"engine": "whisperx"}}), encoding="utf-8")

    settings = _load_settings(str(settings_path))
    assert settings == {"stt": {"engine": "whisperx"}}


def test_repo_settings_json_has_expected_top_level_sections():
    settings = _load_settings("config/settings.json")
    for key in ("stt", "translate", "tts", "bgm_split", "paths", "api_keys"):
        assert key in settings
