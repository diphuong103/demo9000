from pathlib import Path
from typing import Callable, Optional

from demucs.api import Separator, save_audio

ProgressFn = Callable[[str, float, str], None]


def _noop_progress(stage: str, pct: float, message: str) -> None:
    pass


def split_bgm(
    audio_or_video_path: str,
    vocals_out: str,
    instrumental_out: str,
    *,
    model_name: str = "htdemucs",
    device: str = "cpu",
    on_progress: Optional[ProgressFn] = None,
) -> None:
    """Split an audio/video's audio track into a vocals stem and an
    instrumental ("no vocals") stem using demucs, for mixing translated
    dubbing back in over the original background music later.
    """
    progress = on_progress or _noop_progress

    def _demucs_callback(info: dict) -> None:
        if info.get("state") != "end":
            return
        audio_length = info.get("audio_length") or 1
        offset = info.get("segment_offset", 0)
        pct = min(offset / audio_length, 1.0) * 100
        progress("bgm_split", pct, "Separating vocals/instrumental")

    progress("bgm_split", 0, "Loading demucs model")
    separator = Separator(model=model_name, device=device, progress=False, callback=_demucs_callback)

    progress("bgm_split", 0, "Separating audio")
    _, stems = separator.separate_audio_file(Path(audio_or_video_path))

    vocals = stems["vocals"]
    instrumental = sum(wave for name, wave in stems.items() if name != "vocals")

    save_audio(vocals, vocals_out, samplerate=separator.samplerate)
    save_audio(instrumental, instrumental_out, samplerate=separator.samplerate)
    progress("bgm_split", 100, "Done")
