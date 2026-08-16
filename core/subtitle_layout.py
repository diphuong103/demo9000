import re

from core.segment import Segment

_SPEAKER_TAG_RE = re.compile(r"^\[(?P<speaker>[^\]]+)\]\s*(?P<text>.*)$", re.DOTALL)
_TIMESTAMP_RE = re.compile(r"(\d+):(\d{2}):(\d{2}),(\d{3})")


def _format_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    total_ms = round(seconds * 1000)
    hours, rem_ms = divmod(total_ms, 3_600_000)
    minutes, rem_ms = divmod(rem_ms, 60_000)
    secs, ms = divmod(rem_ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _parse_timestamp(ts: str) -> float:
    m = _TIMESTAMP_RE.match(ts.strip())
    if not m:
        raise ValueError(f"Invalid SRT timestamp: {ts!r}")
    hours, minutes, secs, ms = (int(g) for g in m.groups())
    return hours * 3600 + minutes * 60 + secs + ms / 1000


def segments_to_srt(segments: list[Segment], output_path: str) -> None:
    lines = []
    for idx, seg in enumerate(segments, start=1):
        text = seg.text.strip()
        if seg.speaker:
            text = f"[{seg.speaker}] {text}"
        lines.append(str(idx))
        lines.append(f"{_format_timestamp(seg.start)} --> {_format_timestamp(seg.end)}")
        lines.append(text)
        lines.append("")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def srt_to_segments(input_path: str) -> list[Segment]:
    with open(input_path, "r", encoding="utf-8") as f:
        content = f.read()

    segments: list[Segment] = []
    for block in re.split(r"\n\s*\n", content.strip()):
        lines = [ln for ln in block.splitlines() if ln.strip() != ""]
        if len(lines) < 2:
            continue
        start_str, end_str = (part.strip() for part in lines[1].split("-->"))
        text = " ".join(lines[2:]).strip()

        speaker = None
        m = _SPEAKER_TAG_RE.match(text)
        if m:
            speaker = m.group("speaker")
            text = m.group("text").strip()

        segments.append(
            Segment(
                start=_parse_timestamp(start_str),
                end=_parse_timestamp(end_str),
                text=text,
                speaker=speaker,
            )
        )

    return segments
