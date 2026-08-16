import pytest

from core.resources.coordinator import (
    ResourcePreflightError,
    ensure_media_has_audio,
    ensure_resources_for_config,
)


def test_diarize_off_skips_token_check():
    ensure_resources_for_config({"stt": {"diarize": False}, "api_keys": {}})


def test_diarize_on_without_token_raises():
    with pytest.raises(ResourcePreflightError):
        ensure_resources_for_config({"stt": {"diarize": True}, "api_keys": {"huggingface": ""}})


def test_diarize_on_with_token_passes():
    ensure_resources_for_config(
        {"stt": {"diarize": True}, "api_keys": {"huggingface": "hf_fake_token"}}
    )


def test_ensure_media_has_audio_passes_for_video_with_audio(video_with_audio):
    ensure_media_has_audio(video_with_audio)


def test_ensure_media_has_audio_raises_for_video_without_audio(video_without_audio):
    with pytest.raises(ResourcePreflightError):
        ensure_media_has_audio(video_without_audio)
