import os
import subprocess
import tempfile
from typing import Callable, Optional

from pydub import AudioSegment

ProgressFn = Callable[[str, float, str], None]


def _noop_progress(stage: str, pct: float, message: str) -> None:
    pass


def _get_media_duration(path: str) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            path,
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def render_video(
    video_path: str,
    dubbed_vocals_path: str,
    output_path: str,
    *,
    instrumental_path: Optional[str] = None,
    on_progress: Optional[ProgressFn] = None,
) -> None:
    """Mux the original video with a new audio track: the dubbed vocals,
    optionally layered over the original background music (instrumental
    stem from bgm_split). Video stream is copied untouched; only audio is
    replaced.
    """
    progress = on_progress or _noop_progress

    progress("render", 0, "Mixing audio tracks")
    mixed = AudioSegment.from_file(dubbed_vocals_path)
    if instrumental_path:
        instrumental = AudioSegment.from_file(instrumental_path)
        mixed = instrumental.overlay(mixed)

    video_duration_ms = int(_get_media_duration(video_path) * 1000)
    if len(mixed) < video_duration_ms:
        mixed += AudioSegment.silent(duration=video_duration_ms - len(mixed))
    elif len(mixed) > video_duration_ms:
        mixed = mixed[:video_duration_ms]

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        mixed_audio_path = tmp.name

    try:
        mixed.export(mixed_audio_path, format="wav")

        progress("render", 50, "Muxing video + audio")
        result = subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", video_path,
                "-i", mixed_audio_path,
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c:v", "copy",
                "-c:a", "aac",
                "-shortest",
                output_path,
            ],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"ffmpeg mux failed:\n{result.stderr}")
    finally:
        os.remove(mixed_audio_path)

    progress("render", 100, "Done")
