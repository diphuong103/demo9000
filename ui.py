import copy
import os
import time

import gradio as gr

from core.pipeline import _load_settings, run_full_dub

OUTPUTS_DIR = "outputs"
SETTINGS_PATH = "config/settings.json"


def _output_paths(video_path: str) -> tuple[str, str]:
    os.makedirs(OUTPUTS_DIR, exist_ok=True)
    stem = os.path.splitext(os.path.basename(video_path))[0]
    ts = time.strftime("%Y%m%d_%H%M%S")
    return (
        os.path.join(OUTPUTS_DIR, f"{stem}_{ts}.mp4"),
        os.path.join(OUTPUTS_DIR, f"{stem}_{ts}.srt"),
    )


def handle_dub(
    video_path: str,
    target_lang: str,
    diarize: bool,
    voice: str,
    progress: gr.Progress = gr.Progress(),
):
    if not video_path:
        raise gr.Error("Vui lòng chọn video đầu vào.")
    if not os.path.exists(SETTINGS_PATH):
        raise gr.Error(
            f"Không tìm thấy {SETTINGS_PATH}. Copy config/settings.example.json "
            "thành config/settings.json rồi điền HF token (nếu cần diarize)."
        )

    settings = copy.deepcopy(_load_settings(SETTINGS_PATH))
    settings["stt"]["diarize"] = diarize
    if voice:
        settings["tts"]["voice"] = voice

    log_lines: list[str] = []

    def on_progress(stage: str, pct: float, message: str) -> None:
        log_lines.append(f"[{stage}] {pct:6.2f}% - {message}")
        progress(max(0.0, min(pct, 100.0)) / 100, desc=f"{stage}: {message}")

    out_video, out_srt = _output_paths(video_path)

    try:
        run_full_dub(
            video_path,
            out_video,
            settings=settings,
            target_lang=target_lang or None,
            output_srt=out_srt,
            on_progress=on_progress,
        )
    except Exception as e:
        log_lines.append(f"LỖI: {e}")
        raise gr.Error(str(e)) from e

    return out_video, out_srt, "\n".join(log_lines)


with gr.Blocks(title="Demo9000 - Video Dubbing") as demo:
    gr.Markdown(
        "# Demo9000 — Lồng tiếng video tự động\n"
        "Transcribe + diarize (whisperx) → dịch (deep-translator) → "
        "text-to-speech (edge-tts) → tách nhạc nền (demucs) → render (ffmpeg)."
    )

    with gr.Row():
        with gr.Column():
            video_in = gr.Video(label="Video đầu vào", sources=["upload"])
            target_lang = gr.Textbox(label="Ngôn ngữ đích (--to)", value="vi", placeholder="vi, en, ja, ko, ...")
            diarize = gr.Checkbox(label="Tách người nói (diarize) — cần HF token", value=True)
            voice = gr.Textbox(
                label="Giọng đọc mặc định (edge-tts, để trống = dùng settings.json)",
                value="",
                placeholder="vi-VN-HoaiMyNeural",
            )
            run_btn = gr.Button("Lồng tiếng", variant="primary")

        with gr.Column():
            video_out = gr.Video(label="Video đã lồng tiếng")
            srt_out = gr.File(label="Phụ đề đã dịch (.srt)")
            log_out = gr.Textbox(label="Log tiến trình", lines=15, max_lines=30)

    run_btn.click(
        fn=handle_dub,
        inputs=[video_in, target_lang, diarize, voice],
        outputs=[video_out, srt_out, log_out],
    )


if __name__ == "__main__":
    demo.queue().launch()
