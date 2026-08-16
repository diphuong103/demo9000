# Demo9000 — Kế hoạch triển khai: Giai đoạn 00 (khung dự án) + 01 (MVP transcribe+diarize)

## Bối cảnh

Bản "Demo9000 Blueprint" trước đó mới dừng ở kiến trúc/roadmap tổng quan (9 giai đoạn, chưa code). Yêu cầu lần này là lên plan đủ chi tiết để **bắt đầu code thật**. Khảo sát máy (read-only) phát hiện vài thứ làm thay đổi cách triển khai so với Blueprint gốc:

- **`D:\Project_x\Demo9000` đã tồn tại sẵn, hoàn toàn trống** (đúng tên dự án, không phải trùng hợp — user có thói quen đặt sẵn thư mục `demoXXXX` cho mỗi dự án cá nhân) → dùng làm nơi scaffold, không cần chọn vị trí khác.
- Python 3.13.4 (`C:\Python313`, mặc định trên PATH) đã cài sẵn global rất nhiều thư viện trùng khớp nhu cầu: `torch`/`torchaudio`/`torchvision`, **`whisperx` bản editable trỏ vào `D:\Project_x\demo3001\whisperx`** (checkout sạch, đúng bản chính chủ `m-bain/whisperx`, không phải fork tuỳ biến), `pyannote-audio`, `edge-tts`, `gTTS`, `deep-translator`, `moviepy`, `transformers`, `gradio`, `streamlit`... `ffmpeg` 8.0.1 và `git` đã có trên PATH.
- **Phát hiện quan trọng nhất:** whisperx tự tích hợp STT (faster-whisper) + word-alignment + diarization (pyannote) trong 1 lần gọi, dùng chung 1 audio đã load. → Gộp được "Giai đoạn 01: MVP transcribe" và phần diarize của "Giai đoạn 03" trong Blueprint gốc thành **1 milestone đầu tiên**, nhanh hơn kế hoạch cũ (vốn định nối STT + diarize riêng bằng tay).
- Đã xác minh trực tiếp (không phải giả định): **máy đang CPU-only thật sự** — `torch.cuda.is_available()` trả `False` dù bản torch cài là bản có hỗ trợ CUDA, không có `nvidia-smi` trên PATH. Việc này quyết định chọn `model_size`/`compute_type` bên dưới.
- Model diarize mặc định của whisperx (`pyannote/speaker-diarization-community-1`) bị **HuggingFace gate** — cần user tự tạo token 1 lần, không script hoá được bước này.
- Ổ C còn ~69GB, ổ D còn ~41GB — không nhiều dư địa để cài lại một bộ torch/CUDA riêng cho project này.

Đã đọc trực tiếp `whisperx/diarize.py` và `whisperx/alignment.py` trong `D:\Project_x\demo3001\whisperx` để xác nhận các chữ ký hàm dùng bên dưới khớp với bản đang cài trên máy (không suy đoán từ trí nhớ về whisperx bản cũ).

## Milestone A — Khung dự án & môi trường

**venv:** `python -m venv .venv --system-site-packages` tại `D:\Project_x\Demo9000`. Lý do: kế thừa toàn bộ torch/whisperx/pyannote đã cài global (nhiều GB) mà không tải lại, không đụng tới các project `demoXXXX` khác đang dùng chung Python 3.13, đồng thời `pip install` bên trong venv vẫn chỉ ghi vào site-packages riêng của venv khi Demo9000 cần thêm thư viện riêng ở các milestone sau (VieNeu-TTS, RapidOCR...).

```powershell
cd D:\Project_x\Demo9000
python -m venv .venv --system-site-packages
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -c "import torch, whisperx; print(torch.__version__, torch.cuda.is_available())"
```
Kỳ vọng in ra `2.8.0+cpu False` — xác nhận lại máy đang CPU-only trước khi chạy pipeline thật.

**Cấu trúc thư mục** (chỉ dựng phần milestone A/B cần, chưa tạo `translate/`, `tts/`, `bgm_split.py`, `render.py`, `project/`, `ui/` — những phần đó thuộc các milestone sau trong Blueprint, dựng trước sẽ là code chết):

```
D:\Project_x\Demo9000\
├── .venv\                     (git-ignored)
├── .gitignore
├── config\settings.json
├── core\
│   ├── __init__.py
│   ├── segment.py              # Word/Segment dataclass — hợp đồng dữ liệu chung
│   ├── pipeline.py             # orchestrator, run_transcribe_to_srt()
│   ├── subtitle_layout.py      # Segment list -> .srt
│   ├── stt\
│   │   ├── __init__.py
│   │   └── whisperx_engine.py  # wrap whisperx: transcribe+align+diarize
│   └── resources\
│       ├── __init__.py
│       └── coordinator.py      # thin pass-through + preflight check HF token
├── cli.py
├── requirements.txt             # optional — chỉ ghi lại version đang dùng
└── README.md
```

**Lệch có chủ đích so với Blueprint gốc:** KHÔNG tạo `core/diarize.py` riêng ở milestone này. whisperx gói STT+align+diarize quanh 1 lần load audio; tách sớm chỉ để viết lại phần dây nối nội bộ của whisperx mà không lợi gì. `pipeline.py` vẫn chỉ biết "1 bước STT nhận audio → trả Segment chuẩn hoá" (đúng nguyên tắc "mỗi bước là module độc lập" của Blueprint) — khi thêm engine STT khác không tự có diarize (FunASR, Deepgram), lúc đó mới tách `diarize.py` ra, không phải sửa lại gì ở milestone này.

**`config/settings.json`** (schema tối thiểu cho milestone này, mở rộng dần sau):
```json
{
  "stt": {
    "engine": "whisperx",
    "model_size": "medium",
    "device": "cpu",
    "compute_type": "int8",
    "language": null,
    "diarize": true,
    "min_speakers": null,
    "max_speakers": null
  },
  "paths": { "model_cache": null },
  "api_keys": { "huggingface": "" }
}
```
`engine` giữ là field (không hardcode) dù giờ chỉ có 1 lựa chọn — đúng nguyên tắc config-driven của Blueprint. `api_keys` cần vào `.gitignore` nếu sau này đưa project lên git riêng.

**`core/resources/coordinator.py`:** CHƯA xây resource manager thật — whisperx tự tải & cache model qua HuggingFace hub cache rồi (`medium` đã cache sẵn, kiểm tra thấy `models--Systran--faster-whisper-medium` đã có ở `~/.cache/huggingface/hub`), làm lại là thừa. `ensure_resources_for_config()` ở milestone này chỉ làm 1 việc thật: **preflight kiểm tra HF token** khi `diarize: true`, báo lỗi rõ ràng kèm link hướng dẫn thay vì để lỗi khó hiểu giữa chừng. Resource manager "thật" (tải/khoá version, tránh trùng lặp) sẽ cần khi thêm VieNeu-TTS/RapidOCR ở milestone sau — hai thứ đó không tự quản cache như whisperx.

## Milestone B — video → segment chuẩn hoá → .srt

**`core/segment.py`** — 2 dataclass dùng chung cho mọi engine STT về sau (không để lộ TypedDict riêng của whisperx ra ngoài `core/stt/`):
```python
@dataclass
class Word:
    text: str; start: float; end: float
    score: Optional[float] = None
    speaker: Optional[str] = None

@dataclass
class Segment:
    start: float; end: float; text: str
    speaker: Optional[str] = None
    words: list[Word] = field(default_factory=list)
    lang: Optional[str] = None
```

**`core/stt/whisperx_engine.py`** — hàm:
```python
def transcribe(
    audio_or_video_path: str, *,
    model_size: str = "medium", device: str = "cpu", compute_type: str = "int8",
    language: Optional[str] = None, diarize: bool = True,
    min_speakers: Optional[int] = None, max_speakers: Optional[int] = None,
    hf_token: Optional[str] = None,
    diarize_model_name: str = "pyannote/speaker-diarization-community-1",
    download_root: Optional[str] = None, batch_size: int = 8,
    on_progress: Optional[Callable[[str, float, str], None]] = None,
) -> list[Segment]
```
Chuỗi gọi bên trong (đã đọc source thật để xác nhận khớp):
1. `whisperx.load_audio(path)` — tự shell ra ffmpeg, nhận thẳng file video, **không cần moviepy**.
2. `whisperx.load_model(...).transcribe(audio, batch_size=...)`.
3. `whisperx.load_align_model(language, device)` + `whisperx.align(..., progress_callback=lambda pct: on_progress("align", pct, ...))` — `progress_callback` nhận `float` 0–100 (xác nhận trong `alignment.py:127,414-415`).
4. Nếu `diarize=True`: `whisperx.diarize.DiarizationPipeline(model_name=..., token=hf_token, device=device)`, gọi với `progress_callback=lambda pct: on_progress("diarize", pct, ...)` (xác nhận trong `diarize.py:105-165`).
5. `whisperx.assign_word_speakers(diarize_df, aligned_result)` → convert sang `list[Segment]` bằng 1 hàm private `_to_segments()` — nơi duy nhất biết cấu trúc TypedDict riêng của whisperx.

Lưu ý: bước decode Whisper (`model.transcribe`) không có progress hook chi tiết trong bản whisperx đang cài — chỉ bắn `on_progress("transcribe", 0, ...)` trước và `(...,100,...)` sau, không cố giả lập tiến trình giữa chừng.

**`core/subtitle_layout.py`** — `segments_to_srt(segments, output_path)`: tự viết SRT writer ~15 dòng (không dùng `WriteSRT` có sẵn của whisperx vì nó gắn chặt TypedDict riêng, không khớp hợp đồng `Segment` chung). Mỗi `Segment` → 1 cue, prefix `[SPEAKER_XX]` nếu có diarize.

**`core/pipeline.py`** — `run_transcribe_to_srt(input_media, output_srt, *, settings_path="config/settings.json", on_progress=None) -> list[Segment]`: đọc settings → `ensure_resources_for_config()` → `whisperx_engine.transcribe(...)` → `segments_to_srt(...)`. Chữ ký `on_progress(stage: str, pct: float, message: str)` **chốt từ milestone này** — CLI (bây giờ) và GUI (Giai đoạn 08 trong Blueprint) đều bind vào đúng 1 kiểu callback, không đổi giữa chừng về sau.

**`cli.py`** — lệnh:
```powershell
python cli.py transcribe path\to\video.mp4 --out out.srt [--no-diarize] [--settings config\settings.json]
```
Dùng `argparse` (stdlib) — không thêm dependency mới cho 1 lệnh đơn giản. `--no-diarize` override bằng cách merge đè lên dict settings **trong bộ nhớ** trước khi gọi pipeline (không ghi file `.runtime.json` tạm ra đĩa — tránh để lại rác).

### Việc cần làm 1 lần trước khi bật diarize thật
1. Tạo token (read scope) tại `hf.co/settings/tokens`.
2. Vào `huggingface.co/pyannote/speaker-diarization-community-1`, bấm đồng ý điều khoản.
3. Dán token vào `config/settings.json` → `api_keys.huggingface`.

Nếu chưa làm bước này, dùng `--no-diarize` để chạy thử STT+SRT ngay, không bị chặn tiến độ code.

## Kiểm thử / Definition of Done

1. Cắt 1 clip test ngắn bằng ffmpeg đã có sẵn:
   ```powershell
   ffmpeg -i <video bất kỳ> -t 20 -c copy D:\Project_x\Demo9000\test_clip.mp4
   ```
2. Chạy:
   ```powershell
   cd D:\Project_x\Demo9000
   .\.venv\Scripts\Activate.ps1
   python cli.py transcribe test_clip.mp4 --out out.srt
   ```
3. Đạt yêu cầu khi:
   - Exit code 0, không traceback.
   - Console in đủ các stage `resources / transcribe / align / diarize / subtitle` tới 100%.
   - `out.srt` không rỗng, đúng định dạng SRT chuẩn (index tăng dần, timestamp `HH:MM:SS,mmm`, có text).
   - Có gắn `[SPEAKER_XX]` nếu bật diarize; chạy lại với `--no-diarize` thì không có tag — xác nhận diarize thực sự tuỳ chọn, không bị pipeline âm thầm yêu cầu.

## Rủi ro cần lưu ý (không chặn tiến độ)

- whisperx đang bản pre-release `3.8.7rc1`, cài kiểu editable trỏ thẳng `D:\Project_x\demo3001\whisperx`, dùng chung với các project `demoXXXX` khác, không pin version riêng cho Demo9000 — nếu sau này có `git pull` ở đó, hành vi có thể đổi mà không báo trước. Chấp nhận được (đúng tinh thần "dùng thư viện gốc chính chủ" của Blueprint), chỉ cần ghi 1 dòng trong README.
- Máy CPU-only thật (đã xác minh) — video dài 10-20 phút sẽ mất vài phút xử lý, không phải vài giây. Nếu sau này cần tốc độ GPU, đó là quyết định riêng (cần xác nhận có GPU vật lý thật trước, không chỉ cài lại torch bản CUDA).

## File quan trọng

- `D:\Project_x\demo3001\whisperx\whisperx\diarize.py` — chữ ký `DiarizationPipeline`/`assign_word_speakers` (đã đọc trực tiếp, khớp)
- `D:\Project_x\demo3001\whisperx\whisperx\alignment.py` — chữ ký `align()` + `progress_callback` (đã đọc trực tiếp, khớp)
- `D:\Project_x\Demo9000\config\settings.json` — schema điều khiển toàn bộ milestone A/B
- `D:\Project_x\Demo9000\core\pipeline.py` — hợp đồng progress-callback dùng chung cho CLI và UI sau này
