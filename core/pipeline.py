import json
import os
import shutil
import tempfile
from typing import Callable, Optional

from core.bgm_split import split_bgm
from core.render import render_video
from core.resources.coordinator import ensure_media_has_audio, ensure_resources_for_config
from core.segment import Segment
from core.stt import whisperx_engine
from core.subtitle_layout import segments_to_srt
from core.translate.translator import translate_segments
from core.tts.edge_tts_engine import synthesize_segments_to_track

ProgressFn = Callable[[str, float, str], None]


def _noop_progress(stage: str, pct: float, message: str) -> None:
    pass


def _load_settings(settings_path: str) -> dict:
    with open(settings_path, "r", encoding="utf-8") as f:
        return json.load(f)


def run_transcribe_to_srt(
    input_media: str,
    output_srt: str,
    *,
    settings_path: str = "config/settings.json",
    settings: Optional[dict] = None,
    on_progress: Optional[ProgressFn] = None,
) -> list[Segment]:
    progress = on_progress or _noop_progress
    if settings is None:
        settings = _load_settings(settings_path)
    stt_settings = settings.get("stt", {})

    progress("resources", 0, "Checking resources")
    ensure_resources_for_config(settings)
    ensure_media_has_audio(input_media)
    progress("resources", 100, "Resources OK")

    segments = whisperx_engine.transcribe(
        input_media,
        model_size=stt_settings.get("model_size", "medium"),
        device=stt_settings.get("device", "cpu"),
        compute_type=stt_settings.get("compute_type", "int8"),
        language=stt_settings.get("language"),
        diarize=stt_settings.get("diarize", True),
        min_speakers=stt_settings.get("min_speakers"),
        max_speakers=stt_settings.get("max_speakers"),
        hf_token=settings.get("api_keys", {}).get("huggingface") or None,
        download_root=settings.get("paths", {}).get("model_cache"),
        on_progress=progress,
    )

    progress("subtitle", 0, "Writing SRT")
    segments_to_srt(segments, output_srt)
    progress("subtitle", 100, "SRT written")

    return segments


def run_full_dub(
    video_path: str,
    output_video: str,
    *,
    settings_path: str = "config/settings.json",
    settings: Optional[dict] = None,
    target_lang: Optional[str] = None,
    output_srt: Optional[str] = None,
    on_progress: Optional[ProgressFn] = None,
) -> list[Segment]:
    """Full pipeline: transcribe(+diarize) -> translate -> tts -> bgm-split
    -> render. Returns the translated segments (also optionally written to
    `output_srt`).
    """
    progress = on_progress or _noop_progress
    if settings is None:
        settings = _load_settings(settings_path)

    stt_settings = settings.get("stt", {})
    translate_settings = settings.get("translate", {})
    tts_settings = settings.get("tts", {})
    bgm_settings = settings.get("bgm_split", {})

    progress("resources", 0, "Checking resources")
    ensure_resources_for_config(settings)
    ensure_media_has_audio(video_path)
    progress("resources", 100, "Resources OK")

    segments = whisperx_engine.transcribe(
        video_path,
        model_size=stt_settings.get("model_size", "medium"),
        device=stt_settings.get("device", "cpu"),
        compute_type=stt_settings.get("compute_type", "int8"),
        language=stt_settings.get("language"),
        diarize=stt_settings.get("diarize", True),
        min_speakers=stt_settings.get("min_speakers"),
        max_speakers=stt_settings.get("max_speakers"),
        hf_token=settings.get("api_keys", {}).get("huggingface") or None,
        download_root=settings.get("paths", {}).get("model_cache"),
        on_progress=progress,
    )

    if not segments:
        # No speech detected (e.g. music-only or silent video) -- there's
        # nothing to dub. Pass the original through unchanged rather than
        # crashing on an empty-track synthesis step.
        progress("tts", 100, "No speech detected, copying original video through")
        shutil.copyfile(video_path, output_video)
        if output_srt:
            segments_to_srt([], output_srt)
        return []

    translated = translate_segments(
        segments,
        target_lang=target_lang or translate_settings.get("target_lang", "vi"),
        source_lang=translate_settings.get("source_lang") or "auto",
        on_progress=progress,
    )

    if output_srt:
        segments_to_srt(translated, output_srt)

    with tempfile.TemporaryDirectory() as tmp_dir:
        dubbed_path = os.path.join(tmp_dir, "dubbed.wav")
        synthesize_segments_to_track(
            translated,
            dubbed_path,
            voice=tts_settings.get("voice", "vi-VN-HoaiMyNeural"),
            rate=tts_settings.get("rate", "+0%"),
            voice_map=tts_settings.get("voice_map") or None,
            fit_to_duration=tts_settings.get("fit_to_duration", True),
            max_tempo=tts_settings.get("max_tempo", 1.5),
            on_progress=progress,
        )

        vocals_path = os.path.join(tmp_dir, "vocals.wav")
        instrumental_path = os.path.join(tmp_dir, "instrumental.wav")
        split_bgm(
            video_path,
            vocals_path,
            instrumental_path,
            model_name=bgm_settings.get("model_name", "htdemucs"),
            device=bgm_settings.get("device", "cpu"),
            on_progress=progress,
        )

        render_video(
            video_path,
            dubbed_path,
            output_video,
            instrumental_path=instrumental_path,
            on_progress=progress,
        )

    return translated
