import os
from typing import Callable, Optional

# The machine's global site-packages has a broken TensorFlow install
# (protobuf gencode/runtime mismatch). whisperx only needs the PyTorch
# backend, but `transformers` eagerly imports TF if it's importable unless
# told not to. Must be set before transformers gets imported anywhere.
os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("USE_TORCH", "1")

import whisperx
import whisperx.diarize

from core.segment import Segment, Word

ProgressFn = Callable[[str, float, str], None]


def _noop_progress(stage: str, pct: float, message: str) -> None:
    pass


def _to_segments(aligned_result: dict) -> list[Segment]:
    language = aligned_result.get("language")
    segments: list[Segment] = []
    for seg in aligned_result.get("segments", []):
        words = [
            Word(
                text=w.get("word", ""),
                start=w.get("start", seg.get("start", 0.0)),
                end=w.get("end", seg.get("end", 0.0)),
                score=w.get("score"),
                speaker=w.get("speaker"),
            )
            for w in seg.get("words", [])
        ]
        segments.append(
            Segment(
                start=seg.get("start", 0.0),
                end=seg.get("end", 0.0),
                text=seg.get("text", "").strip(),
                speaker=seg.get("speaker"),
                words=words,
                lang=language,
            )
        )
    return segments


def transcribe(
    audio_or_video_path: str,
    *,
    model_size: str = "medium",
    device: str = "cpu",
    compute_type: str = "int8",
    language: Optional[str] = None,
    diarize: bool = True,
    min_speakers: Optional[int] = None,
    max_speakers: Optional[int] = None,
    hf_token: Optional[str] = None,
    diarize_model_name: str = "pyannote/speaker-diarization-community-1",
    download_root: Optional[str] = None,
    batch_size: int = 8,
    on_progress: Optional[ProgressFn] = None,
) -> list[Segment]:
    progress = on_progress or _noop_progress

    audio = whisperx.load_audio(audio_or_video_path)

    progress("transcribe", 0, "Loading Whisper model")
    model = whisperx.load_model(
        model_size,
        device,
        compute_type=compute_type,
        language=language,
        download_root=download_root,
    )
    result = model.transcribe(
        audio,
        batch_size=batch_size,
        language=language,
        progress_callback=lambda pct: progress("transcribe", pct, "Transcribing"),
    )
    progress("transcribe", 100, "Transcribe done")

    detected_language = result.get("language", language)

    progress("align", 0, "Loading alignment model")
    align_model, align_metadata = whisperx.load_align_model(
        language_code=detected_language, device=device
    )
    aligned_result = whisperx.align(
        result["segments"],
        align_model,
        align_metadata,
        audio,
        device,
        progress_callback=lambda pct: progress("align", pct, "Aligning"),
    )
    aligned_result["language"] = detected_language
    progress("align", 100, "Align done")

    if diarize:
        progress("diarize", 0, "Loading diarization model")
        diarize_pipeline = whisperx.diarize.DiarizationPipeline(
            model_name=diarize_model_name, token=hf_token, device=device
        )
        diarize_df = diarize_pipeline(
            audio,
            min_speakers=min_speakers,
            max_speakers=max_speakers,
            progress_callback=lambda pct: progress("diarize", pct, "Diarizing"),
        )
        aligned_result = whisperx.assign_word_speakers(diarize_df, aligned_result)
        progress("diarize", 100, "Diarize done")

    progress("subtitle", 0, "Building segments")
    segments = _to_segments(aligned_result)
    progress("subtitle", 100, "Done")
    return segments
