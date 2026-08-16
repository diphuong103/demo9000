from core.segment import Segment
from core.subtitle_layout import _format_timestamp, _parse_timestamp, segments_to_srt, srt_to_segments


def test_format_timestamp_basic():
    assert _format_timestamp(0) == "00:00:00,000"
    assert _format_timestamp(9.339) == "00:00:09,339"
    assert _format_timestamp(3661.5) == "01:01:01,500"


def test_format_timestamp_negative_clamped_to_zero():
    assert _format_timestamp(-1.5) == "00:00:00,000"


def test_parse_timestamp_roundtrips_format_timestamp():
    for seconds in (0, 9.339, 3661.5, 125.001):
        assert abs(_parse_timestamp(_format_timestamp(seconds)) - round(seconds, 3)) < 0.001


def test_parse_timestamp_rejects_garbage():
    import pytest

    with pytest.raises(ValueError):
        _parse_timestamp("not a timestamp")


def test_segments_to_srt_writes_speaker_tag(tmp_path):
    segments = [
        Segment(start=0.0, end=2.5, text="hello", speaker="SPEAKER_00"),
        Segment(start=2.5, end=5.0, text="world", speaker=None),
    ]
    out_path = tmp_path / "out.srt"
    segments_to_srt(segments, str(out_path))

    content = out_path.read_text(encoding="utf-8")
    assert "[SPEAKER_00] hello" in content
    assert "world" in content
    assert "[SPEAKER_00] world" not in content
    assert "1\n00:00:00,000 --> 00:00:02,500" in content


def test_srt_round_trip_preserves_timing_text_and_speaker(tmp_path):
    original = [
        Segment(start=0.0, end=2.5, text="Hello, how are you?", speaker="SPEAKER_00"),
        Segment(start=3.5, end=6.0, text="I am fine.", speaker="SPEAKER_01"),
        Segment(start=7.0, end=8.0, text="No speaker here", speaker=None),
    ]
    path = tmp_path / "roundtrip.srt"
    segments_to_srt(original, str(path))
    parsed = srt_to_segments(str(path))

    assert len(parsed) == len(original)
    for orig, got in zip(original, parsed):
        assert abs(got.start - orig.start) < 0.001
        assert abs(got.end - orig.end) < 0.001
        assert got.text == orig.text
        assert got.speaker == orig.speaker


def test_srt_to_segments_handles_multiline_cue_text(tmp_path):
    path = tmp_path / "multiline.srt"
    path.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nFirst line\nSecond line\n\n",
        encoding="utf-8",
    )
    segments = srt_to_segments(str(path))
    assert len(segments) == 1
    assert segments[0].text == "First line Second line"


def test_segments_to_srt_empty_list_writes_empty_file(tmp_path):
    path = tmp_path / "empty.srt"
    segments_to_srt([], str(path))
    assert path.read_text(encoding="utf-8") == ""


def test_srt_to_segments_empty_file_returns_empty_list(tmp_path):
    path = tmp_path / "empty.srt"
    path.write_text("", encoding="utf-8")
    assert srt_to_segments(str(path)) == []
