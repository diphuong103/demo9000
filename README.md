# Demo9000

Video → lồng tiếng ngôn ngữ khác tự động: transcribe + diarize (whisperx) → dịch (deep-translator) → text-to-speech (edge-tts) → tách nhạc nền (demucs) → render video cuối (ffmpeg). Chạy CPU-only.

## Setup

```powershell
cd D:\Project_x\Demo9000
python -m venv .venv --system-site-packages
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -c "import torch, whisperx; print(torch.__version__, torch.cuda.is_available())"
copy config\settings.example.json config\settings.json
```

Kỳ vọng in ra `2.8.0+cpu False`.

`config/settings.json` không nằm trong git (chứa token thật, xem `.gitignore`) — copy từ `config/settings.example.json` rồi tự điền token vào máy mình, không commit file đã điền token.

## Bật diarize (làm 1 lần)

1. Tạo token (read scope) tại https://hf.co/settings/tokens
2. Vào https://huggingface.co/pyannote/speaker-diarization-community-1, bấm đồng ý điều khoản.
3. Dán token vào `config/settings.json` → `api_keys.huggingface`.

Chưa làm bước này thì chạy với `--no-diarize`.

## Dùng

Cách nhanh nhất — chạy toàn bộ pipeline trong 1 lệnh:
```powershell
.\.venv\Scripts\Activate.ps1
python cli.py dub path\to\video.mp4 --out final.mp4 --to vi --srt-out out_vi.srt
```

Hoặc dùng giao diện web (Gradio):
```powershell
.\.venv\Scripts\Activate.ps1
python ui.py
```
Mở `http://127.0.0.1:7860` — upload video, chọn ngôn ngữ đích, bật/tắt diarize, bấm "Lồng tiếng". Video + phụ đề kết quả lưu vào `outputs/` (đồng thời hiện trực tiếp trên trang để xem/tải), có log tiến trình theo từng giai đoạn.

Hoặc chạy từng bước riêng (để kiểm tra/chỉnh sửa giữa chừng, ví dụ sửa tay phụ đề dịch trước khi TTS):
```powershell
.\.venv\Scripts\Activate.ps1
python cli.py transcribe path\to\video.mp4 --out out.srt
python cli.py transcribe path\to\video.mp4 --out out.srt --no-diarize

# Dịch 1 file .srt có sẵn (kể cả .srt vừa tạo ở bước trên) sang ngôn ngữ khác
python cli.py translate out.srt --out out_vi.srt --to vi
python cli.py translate out.srt --out out_en.srt --to en --from vi

# Đọc phụ đề (đã dịch) thành 1 track audio, mỗi dòng đặt đúng vị trí timestamp gốc
python cli.py tts out_vi.srt --out dubbed.wav
python cli.py tts out_vi.srt --out dubbed.wav --voice vi-VN-NamMinhNeural --rate +10%

# Tách giọng gốc / nhạc nền từ video
python cli.py bgm-split path\to\video.mp4 --vocals-out vocals.wav --instrumental-out instrumental.wav

# Ghép video gốc + audio đã lồng tiếng (+ nhạc nền, nếu có) thành video cuối
python cli.py render path\to\video.mp4 --dubbed-vocals dubbed.wav --instrumental instrumental.wav --out final.mp4
```

## Test

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest                # test nhanh (~7s), logic thuần, không đụng mạng/model ML
python -m pytest -m slow         # test chậm/thật, gọi whisperx/demucs/edge-tts/Google dịch — chạy tay khi cần
```

## Ghi chú

- `ui.py` dùng `gradio` (đã cài sẵn global) — giao diện gọi thẳng `core.pipeline.run_full_dub()`, dùng chung logic/cấu hình với CLI (`config/settings.json`), không lặp lại code. Output mỗi lần chạy lưu vào `outputs/<tên-video>_<timestamp>.mp4` + `.srt` (thư mục này git-ignore, tự tích luỹ theo thời gian — dọn tay khi cần).
- Có audio track nhưng không phát hiện tiếng nói nào (video toàn nhạc/im lặng) → `dub` copy nguyên video gốc sang output, không lỗi. Video hoàn toàn không có audio track → báo lỗi rõ ràng ngay từ đầu (preflight check), không chạy phí thời gian.
- `dub` gộp cả 5 bước, dùng file audio trung gian trong thư mục tạm (tự xoá sau khi xong) — chỉ giữ lại video cuối (và `.srt` nếu truyền `--srt-out`).
- `translate` dùng `deep-translator` (`GoogleTranslator`, miễn phí, không cần API key) — mỗi dòng phụ đề là 1 HTTP request riêng. Với phụ đề dài (hàng trăm dòng) sẽ mất một lúc và có thể bị Google chặn tạm (`TooManyRequests`) — CLI tự retry nhẹ. Endpoint miễn phí này đôi khi **âm thầm không dịch** (trả nguyên văn gốc, không báo lỗi) — nếu văn bản đủ dài mà kết quả giống hệt bản gốc, CLI tự phát hiện và thử lại (tối đa 4 lần); nếu vẫn không dịch được thì giữ nguyên bản gốc và báo qua progress log, không crash.
- `tts` dùng `edge-tts` (giọng neural Microsoft Edge qua mạng, miễn phí, không cần API key) + `pydub` (cần `ffmpeg` trên PATH, đã có sẵn) để ghép các đoạn thành 1 track duy nhất theo đúng timestamp gốc. Endpoint miễn phí này khá flaky trong thực tế — kể cả câu hoàn toàn hợp lệ đôi khi vẫn lỗi (`NoAudioReceived`) vài lần liên tiếp trước khi qua — CLI tự retry tới 5 lần (backoff tăng dần) cho từng đoạn/lỗi mạng. Nếu 1 đoạn vẫn lỗi sau khi retry hết (vd. do đoạn đó lỡ không dịch được ở bước trước, đưa sai ngôn ngữ vào giọng đọc), đoạn đó bị bỏ qua (để im lặng) thay vì làm crash toàn bộ `dub` — tránh mất hết công sức transcribe/diarize đã chạy trước đó.
  - **Đa giọng theo speaker:** nếu phụ đề có nhiều `[SPEAKER_XX]` khác nhau (từ diarize), mỗi speaker tự động được gán 1 giọng riêng (tra qua `edge_tts.VoicesManager` theo đúng ngôn ngữ đích), trừ khi chỉ định tay qua `config/settings.json` → `tts.voice_map` (vd. `{"SPEAKER_00": "vi-VN-HoaiMyNeural", "SPEAKER_01": "vi-VN-NamMinhNeural"}`).
  - **Co tốc độ cho khớp khung phụ đề:** nếu clip TTS dài hơn khoảng `[start, end]` gốc > 5%, tự động tăng tốc (giữ nguyên cao độ, qua `ffmpeg atempo`) để vừa khung, giới hạn tối đa `tts.max_tempo` (mặc định 1.5x) để giọng không bị méo/nghe không tự nhiên — vượt quá giới hạn đó thì chấp nhận tràn nhẹ qua đoạn kế tiếp thay vì làm hỏng chất lượng giọng. Tắt bằng `tts.fit_to_duration: false`.
- `bgm-split` dùng `demucs` (model `htdemucs`, chạy trên PyTorch — không dùng `spleeter` vì thư viện đó cần TensorFlow, mà TensorFlow global trên máy này đang lỗi protobuf, xem ghi chú `USE_TF=0` ở trên). Model tự tải qua HuggingFace hub lần đầu chạy (~80MB, cache tại `~/.cache/huggingface/hub`). CPU-only nên clip dài sẽ mất vài phút.
- `render` dùng `pydub` để mix giọng lồng tiếng (`tts`) đè lên nhạc nền (`bgm-split`, tuỳ chọn), pad/cắt cho khớp độ dài video gốc, rồi gọi `ffmpeg` (subprocess) mux vào video — copy nguyên track video (không re-encode), chỉ thay audio.
- `whisperx` cài editable, trỏ thẳng `D:\Project_x\demo3001\whisperx` (checkout sạch của `m-bain/whisperx`, bản `3.8.7rc1`), dùng chung với các project `demoXXXX` khác trên máy — không pin version riêng cho Demo9000. Nếu bên đó `git pull`, hành vi whisperx ở đây có thể đổi theo.
- Máy đang CPU-only (không có GPU vật lý/`nvidia-smi`) — video dài sẽ mất vài phút, không phải vài giây.
- `config/settings.json` chứa `api_keys.huggingface` — nếu đưa project lên git riêng, thêm file này vào `.gitignore` hoặc tách secret ra biến môi trường trước.
