from pydub import AudioSegment

from core.segment import Segment
from core.tts.edge_tts_engine import _fit_clip_to_duration, _resolve_voice_map


def test_resolve_voice_map_single_speaker_returns_as_is():
    segments = [Segment(start=0, end=1, text="hi", speaker="SPEAKER_00")]
    assert _resolve_voice_map(segments, "vi-VN-HoaiMyNeural", None) == {}


def test_resolve_voice_map_no_speakers_returns_empty():
    segments = [Segment(start=0, end=1, text="hi", speaker=None)]
    assert _resolve_voice_map(segments, "vi-VN-HoaiMyNeural", None) == {}


def test_resolve_voice_map_respects_explicit_overrides_without_network():
    segments = [
        Segment(start=0, end=1, text="hi", speaker="SPEAKER_00"),
        Segment(start=1, end=2, text="yo", speaker="SPEAKER_01"),
    ]
    voice_map = {"SPEAKER_00": "vi-VN-HoaiMyNeural", "SPEAKER_01": "vi-VN-NamMinhNeural"}
    result = _resolve_voice_map(segments, "vi-VN-HoaiMyNeural", voice_map)
    assert result == voice_map


def test_fit_clip_to_duration_noop_when_already_short_enough():
    clip = AudioSegment.silent(duration=500)
    fitted = _fit_clip_to_duration(clip, "unused_path.mp3", target_ms=1000, max_tempo=1.5)
    assert len(fitted) == 500


def test_fit_clip_to_duration_noop_when_fit_disabled_via_zero_target():
    clip = AudioSegment.silent(duration=500)
    fitted = _fit_clip_to_duration(clip, "unused_path.mp3", target_ms=0, max_tempo=1.5)
    assert len(fitted) == 500
