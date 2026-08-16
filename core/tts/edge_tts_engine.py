import asyncio
import os
import subprocess
import tempfile
import time
from typing import Callable, Optional

import edge_tts
from edge_tts.exceptions import EdgeTTSException
from pydub import AudioSegment

from core.segment import Segment

ProgressFn = Callable[[str, float, str], None]


def _noop_progress(stage: str, pct: float, message: str) -> None:
    pass


_SYNTHESIZE_MAX_ATTEMPTS = 5


def _synthesize_with_retry(text: str, voice: str, rate: str, clip_path: str) -> None:
    # edge-tts's free unofficial endpoint fails an occasional call outright
    # (NoAudioReceived / DRM token hiccup) even with valid params and
    # perfectly fine text -- observed in practice on otherwise-correct
    # segments, not just malformed ones. OSError covers transient network
    # failures (DNS hiccup, connection reset) surfacing from aiohttp
    # underneath edge-tts.
    for attempt in range(_SYNTHESIZE_MAX_ATTEMPTS):
        try:
            edge_tts.Communicate(text, voice=voice, rate=rate).save_sync(clip_path)
            return
        except (EdgeTTSException, OSError):
            if attempt == _SYNTHESIZE_MAX_ATTEMPTS - 1:
                raise
            time.sleep(1.5 * (attempt + 1))


async def _list_voice_names_for_lang(lang_prefix: str) -> list[str]:
    manager = await edge_tts.VoicesManager.create()
    matches = manager.find(Language=lang_prefix)
    return sorted({v["ShortName"] for v in matches})


def _resolve_voice_map(
    segments: list[Segment], default_voice: str, voice_map: Optional[dict[str, str]]
) -> dict[str, str]:
    """Map each distinct seg.speaker to a voice name. Speakers already in
    voice_map keep that voice; any left over get auto-assigned distinct
    voices for the segments' language (round-robin), so a multi-speaker
    video doesn't get dubbed with one flat voice for everyone.
    """
    speakers = list(dict.fromkeys(seg.speaker for seg in segments if seg.speaker))
    resolved = dict(voice_map or {})
    if len(speakers) <= 1:
        return resolved

    missing = [sp for sp in speakers if sp not in resolved]
    if not missing:
        return resolved

    lang_prefix = (next((seg.lang for seg in segments if seg.lang), None) or default_voice).split("-")[0]
    try:
        pool = asyncio.run(_list_voice_names_for_lang(lang_prefix))
    except Exception:
        pool = []
    if not pool:
        pool = [default_voice]

    for i, sp in enumerate(missing):
        resolved[sp] = pool[i % len(pool)]
    return resolved


def _fit_clip_to_duration(
    clip: AudioSegment, clip_path: str, target_ms: float, max_tempo: float
) -> AudioSegment:
    """Speed the clip up (pitch-preserving) if it overruns its subtitle
    window by more than 5%, capped at max_tempo so speech stays
    intelligible. Never slows clips down to fill extra time — silence
    filling the gap reads more natural than stretched-out speech.
    """
    if target_ms <= 0 or len(clip) <= target_ms * 1.05:
        return clip

    tempo = min(len(clip) / target_ms, max_tempo)
    sped_path = clip_path + f".tempo{tempo:.3f}.mp3"
    result = subprocess.run(
        ["ffmpeg", "-y", "-i", clip_path, "-filter:a", f"atempo={tempo:.4f}", sped_path],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return clip
    return AudioSegment.from_file(sped_path)


def synthesize_segments_to_track(
    segments: list[Segment],
    output_path: str,
    *,
    voice: str = "vi-VN-HoaiMyNeural",
    rate: str = "+0%",
    voice_map: Optional[dict[str, str]] = None,
    fit_to_duration: bool = True,
    max_tempo: float = 1.5,
    on_progress: Optional[ProgressFn] = None,
) -> None:
    """Synthesize each segment's text with edge-tts and place it on a single
    audio track at its original segment.start timestamp (silence elsewhere).

    If a segment has a speaker label (from diarization) and there's more
    than one distinct speaker, each speaker is auto-assigned a distinct
    voice (unless overridden via voice_map) instead of dubbing everyone
    with the same voice.
    """
    progress = on_progress or _noop_progress
    if not segments:
        raise ValueError("No segments to synthesize")

    resolved_voice_map = _resolve_voice_map(segments, voice, voice_map)

    track_duration_ms = int(max(seg.end for seg in segments) * 1000) + 1000
    track = AudioSegment.silent(duration=track_duration_ms)

    total = len(segments)
    with tempfile.TemporaryDirectory() as tmp_dir:
        for idx, seg in enumerate(segments):
            text = seg.text.strip()
            if text:
                seg_voice = resolved_voice_map.get(seg.speaker, voice) if seg.speaker else voice
                clip_path = os.path.join(tmp_dir, f"seg_{idx:05d}.mp3")
                try:
                    _synthesize_with_retry(text, seg_voice, rate, clip_path)
                except (EdgeTTSException, OSError) as e:
                    # One segment failing (e.g. mismatched script/voice from
                    # an upstream translation glitch, or a network hiccup
                    # that outlasted the retries) shouldn't sink the whole
                    # dub after everything already spent on
                    # transcribe/align/diarize/translate -- leave that
                    # window silent and keep going.
                    progress(
                        "tts",
                        (idx + 1) / total * 100,
                        f"Segment {idx + 1}: synthesis failed ({e}), leaving silent",
                    )
                    continue
                clip = AudioSegment.from_file(clip_path)

                if fit_to_duration:
                    target_ms = (seg.end - seg.start) * 1000
                    clip = _fit_clip_to_duration(clip, clip_path, target_ms, max_tempo)

                track = track.overlay(clip, position=int(seg.start * 1000))

            progress("tts", (idx + 1) / total * 100, f"Synthesized {idx + 1}/{total}")

    fmt = os.path.splitext(output_path)[1].lstrip(".").lower() or "wav"
    track.export(output_path, format=fmt)
