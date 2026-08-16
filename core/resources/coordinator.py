import subprocess

class ResourcePreflightError(RuntimeError):
    pass


def ensure_media_has_audio(media_path: str) -> None:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-select_streams", "a",
            "-show_entries", "stream=index",
            "-of", "csv=p=0",
            media_path,
        ],
        capture_output=True,
        text=True,
    )
    if not result.stdout.strip():
        raise ResourcePreflightError(
            f"'{media_path}' has no audio track, nothing to transcribe."
        )


def ensure_resources_for_config(settings: dict) -> None:
    stt = settings.get("stt", {})
    if not stt.get("diarize"):
        return

    token = settings.get("api_keys", {}).get("huggingface", "")
    if not token:
        raise ResourcePreflightError(
            "Diarize is enabled but no HuggingFace token is configured.\n"
            "1. Create a read-scope token at https://hf.co/settings/tokens\n"
            "2. Accept the terms at "
            "https://huggingface.co/pyannote/speaker-diarization-community-1\n"
            "3. Put the token in config/settings.json -> api_keys.huggingface\n"
            "Or pass --no-diarize to skip diarization for now."
        )
