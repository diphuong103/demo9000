import time
from typing import Callable, Optional

import requests
from deep_translator import GoogleTranslator
from deep_translator.exceptions import TooManyRequests

from core.segment import Segment

ProgressFn = Callable[[str, float, str], None]

# Below this length, an unchanged translation is plausible on its own
# (numbers, names, single words) and not worth retrying.
_MIN_LEN_FOR_NOOP_CHECK = 8
_MAX_ATTEMPTS = 4


def _noop_progress(stage: str, pct: float, message: str) -> None:
    pass


def _translate_one(
    translator: GoogleTranslator, text: str, progress: ProgressFn, idx: int, pct: float
) -> str:
    result = text
    for attempt in range(_MAX_ATTEMPTS):
        try:
            result = translator.translate(text) or text
        except TooManyRequests:
            if attempt == _MAX_ATTEMPTS - 1:
                raise
            time.sleep(2 * (attempt + 1))
            continue
        except requests.exceptions.RequestException:
            # Transient network blips (DNS hiccup, connection reset,
            # timeout) shouldn't sink a run that already spent minutes on
            # transcribe/align/diarize -- retry before giving up.
            if attempt == _MAX_ATTEMPTS - 1:
                raise
            time.sleep(2 * (attempt + 1))
            continue

        # deep-translator's free Google endpoint occasionally returns the
        # input unchanged for a request that should have translated it
        # (not an exception -- it just silently no-ops). Left uncaught,
        # this passes untranslated source-language text down to TTS with a
        # target-language voice, where it reliably fails to synthesize.
        looks_untranslated = (
            len(text) >= _MIN_LEN_FOR_NOOP_CHECK and result.strip() == text.strip()
        )
        if not looks_untranslated:
            return result
        if attempt == _MAX_ATTEMPTS - 1:
            progress(
                "translate",
                pct,
                f"Segment {idx + 1}: translation looks unchanged after retries, keeping it as-is",
            )
            return result
        time.sleep(1.5 * (attempt + 1))

    return result


def translate_segments(
    segments: list[Segment],
    *,
    target_lang: str,
    source_lang: str = "auto",
    on_progress: Optional[ProgressFn] = None,
) -> list[Segment]:
    """Translate each Segment's text, keeping timing/speaker unchanged.

    Word-level timing does not carry over (translated text no longer maps
    1:1 to the original words), so translated segments come back with
    words=[].
    """
    progress = on_progress or _noop_progress
    translator = GoogleTranslator(source=source_lang, target=target_lang)

    total = len(segments) or 1
    translated: list[Segment] = []
    for idx, seg in enumerate(segments):
        text = seg.text.strip()
        pct = (idx + 1) / total * 100
        translated_text = _translate_one(translator, text, progress, idx, pct) if text else text

        translated.append(
            Segment(
                start=seg.start,
                end=seg.end,
                text=translated_text,
                speaker=seg.speaker,
                words=[],
                lang=target_lang,
            )
        )
        progress("translate", (idx + 1) / total * 100, f"Translated {idx + 1}/{len(segments)}")

    return translated
