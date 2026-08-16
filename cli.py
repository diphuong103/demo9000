import argparse
import copy
import sys

from core.bgm_split import split_bgm
from core.pipeline import _load_settings, run_full_dub, run_transcribe_to_srt
from core.render import render_video
from core.subtitle_layout import segments_to_srt, srt_to_segments
from core.translate.translator import translate_segments
from core.tts.edge_tts_engine import synthesize_segments_to_track


def _print_progress(stage: str, pct: float, message: str) -> None:
    print(f"[{stage}] {pct:6.2f}% - {message}")


def cmd_transcribe(args: argparse.Namespace) -> int:
    settings = _load_settings(args.settings)
    if args.no_diarize:
        settings = copy.deepcopy(settings)
        settings["stt"]["diarize"] = False

    run_transcribe_to_srt(
        args.input,
        args.out,
        settings=settings,
        on_progress=_print_progress,
    )

    return 0


def cmd_translate(args: argparse.Namespace) -> int:
    settings = _load_settings(args.settings)
    translate_settings = settings.get("translate", {})
    target_lang = args.target_lang or translate_settings.get("target_lang", "vi")
    source_lang = args.source_lang or translate_settings.get("source_lang") or "auto"

    segments = srt_to_segments(args.input)
    translated = translate_segments(
        segments,
        target_lang=target_lang,
        source_lang=source_lang,
        on_progress=_print_progress,
    )
    segments_to_srt(translated, args.out)

    return 0


def cmd_tts(args: argparse.Namespace) -> int:
    settings = _load_settings(args.settings)
    tts_settings = settings.get("tts", {})
    voice = args.voice or tts_settings.get("voice", "vi-VN-HoaiMyNeural")
    rate = args.rate or tts_settings.get("rate", "+0%")

    segments = srt_to_segments(args.input)
    synthesize_segments_to_track(
        segments,
        args.out,
        voice=voice,
        rate=rate,
        voice_map=tts_settings.get("voice_map") or None,
        fit_to_duration=tts_settings.get("fit_to_duration", True),
        max_tempo=tts_settings.get("max_tempo", 1.5),
        on_progress=_print_progress,
    )

    return 0


def cmd_bgm_split(args: argparse.Namespace) -> int:
    settings = _load_settings(args.settings)
    bgm_settings = settings.get("bgm_split", {})
    model_name = args.model or bgm_settings.get("model_name", "htdemucs")
    device = bgm_settings.get("device", "cpu")

    split_bgm(
        args.input,
        args.vocals_out,
        args.instrumental_out,
        model_name=model_name,
        device=device,
        on_progress=_print_progress,
    )

    return 0


def cmd_render(args: argparse.Namespace) -> int:
    render_video(
        args.video,
        args.dubbed_vocals,
        args.out,
        instrumental_path=args.instrumental,
        on_progress=_print_progress,
    )

    return 0


def cmd_dub(args: argparse.Namespace) -> int:
    settings = _load_settings(args.settings)
    if args.no_diarize:
        settings = copy.deepcopy(settings)
        settings["stt"]["diarize"] = False

    run_full_dub(
        args.input,
        args.out,
        settings=settings,
        target_lang=args.target_lang,
        output_srt=args.srt_out,
        on_progress=_print_progress,
    )

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="cli.py")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_transcribe = subparsers.add_parser("transcribe", help="Transcribe + diarize a video/audio file to .srt")
    p_transcribe.add_argument("input", help="Path to input video/audio file")
    p_transcribe.add_argument("--out", required=True, help="Path to output .srt file")
    p_transcribe.add_argument("--no-diarize", action="store_true", help="Disable speaker diarization")
    p_transcribe.add_argument("--settings", default="config/settings.json", help="Path to settings.json")
    p_transcribe.set_defaults(func=cmd_transcribe)

    p_translate = subparsers.add_parser("translate", help="Translate an .srt file to another language")
    p_translate.add_argument("input", help="Path to input .srt file")
    p_translate.add_argument("--out", required=True, help="Path to output .srt file")
    p_translate.add_argument("--to", dest="target_lang", default=None, help="Target language code (default: settings.translate.target_lang)")
    p_translate.add_argument("--from", dest="source_lang", default=None, help="Source language code (default: settings.translate.source_lang, or auto-detect)")
    p_translate.add_argument("--settings", default="config/settings.json", help="Path to settings.json")
    p_translate.set_defaults(func=cmd_translate)

    p_tts = subparsers.add_parser("tts", help="Synthesize speech from an .srt file onto a single timed audio track")
    p_tts.add_argument("input", help="Path to input .srt file")
    p_tts.add_argument("--out", required=True, help="Path to output audio file (.wav/.mp3, format from extension)")
    p_tts.add_argument("--voice", default=None, help="edge-tts voice name (default: settings.tts.voice)")
    p_tts.add_argument("--rate", default=None, help="Speech rate delta, e.g. +10%% (default: settings.tts.rate)")
    p_tts.add_argument("--settings", default="config/settings.json", help="Path to settings.json")
    p_tts.set_defaults(func=cmd_tts)

    p_bgm = subparsers.add_parser("bgm-split", help="Split a video/audio's audio track into vocals + instrumental stems")
    p_bgm.add_argument("input", help="Path to input video/audio file")
    p_bgm.add_argument("--vocals-out", required=True, help="Path to output vocals-only audio file")
    p_bgm.add_argument("--instrumental-out", required=True, help="Path to output instrumental (no vocals) audio file")
    p_bgm.add_argument("--model", default=None, help="demucs model name (default: settings.bgm_split.model_name)")
    p_bgm.add_argument("--settings", default="config/settings.json", help="Path to settings.json")
    p_bgm.set_defaults(func=cmd_bgm_split)

    p_render = subparsers.add_parser("render", help="Mux original video with dubbed audio (+ optional background music) into a final video")
    p_render.add_argument("video", help="Path to original video file")
    p_render.add_argument("--dubbed-vocals", required=True, help="Path to dubbed vocals audio track (from `tts`)")
    p_render.add_argument("--instrumental", default=None, help="Path to instrumental/background-music track (from `bgm-split`), optional")
    p_render.add_argument("--out", required=True, help="Path to output video file")
    p_render.set_defaults(func=cmd_render)

    p_dub = subparsers.add_parser("dub", help="Full pipeline: transcribe -> translate -> tts -> bgm-split -> render")
    p_dub.add_argument("input", help="Path to input video file")
    p_dub.add_argument("--out", required=True, help="Path to output dubbed video file")
    p_dub.add_argument("--to", dest="target_lang", default=None, help="Target language code (default: settings.translate.target_lang)")
    p_dub.add_argument("--srt-out", default=None, help="Optional path to also save the translated .srt")
    p_dub.add_argument("--no-diarize", action="store_true", help="Disable speaker diarization")
    p_dub.add_argument("--settings", default="config/settings.json", help="Path to settings.json")
    p_dub.set_defaults(func=cmd_dub)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
