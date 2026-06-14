# FFmpeg Video Tool — Anti-Copyright

> Công cụ xử lý video Python với giao diện đồ họa (Dark UI) powered by FFmpeg.

## 🚀 Cài đặt nhanh

### 1. Cài Python dependencies
```bash
pip install -r requirements.txt
```

### 2. Cài FFmpeg
**Windows (khuyến nghị):**
```powershell
winget install ffmpeg
```
Hoặc tải từ: https://ffmpeg.org/download.html → giải nén → thêm `bin/` vào PATH.

> **Lưu ý:** Nếu không cài được PATH, bạn có thể copy `ffmpeg.exe` vào thư mục `bin/` trong project này. Tool sẽ tự tìm thấy.

### 3. Chạy ứng dụng
```bash
python main.py
```
hoặc double-click `run.bat`

---

## 🎬 Tính năng

| Chức năng | Chi tiết |
|-----------|----------|
| **↔ Lật ngang** | Mirror / Hflip video |
| **⚡ Thay tốc độ** | 0.5x – 2.0x (video + audio sync) |
| **🎼 Thay pitch** | ±12 semitones (via FFmpeg rubberband) |
| **🔇 Xóa nhạc gốc** | Tắt audio gốc hoàn toàn |
| **🎵 Thêm nhạc** | Mix nhạc royalty-free từ thư viện cá nhân |
| **✂️ Crop** | Cắt bớt viền 0–20% |
| **🔍 Zoom** | Zoom vào giữa 0–20% |
| **🌈 Hue** | Xoay màu ±30° |
| **✨ Saturation** | Tăng/giảm bão hòa màu 0.5x–2.0x |
| **🎥 Preview** | Real-time preview với PIL transforms |

---

## 📁 Cấu trúc project

```
tool_ffmpeg/
├── main.py              # UI chính (customtkinter)
├── processor.py         # FFmpeg command builder + runner
├── music_library.py     # Quản lý thư viện nhạc
├── requirements.txt     # Python dependencies
├── run.bat              # Click để chạy (Windows)
└── assets/
    └── music/
        └── library.json # Danh sách nhạc đã thêm
```

---

## 🔧 FFmpeg Filter Pipeline

```bash
ffmpeg -i input.mp4 -i music.mp3 \
  -filter_complex "
    [0:v] hflip, setpts=PTS/1.1, crop=..., hue=h=5:s=1.2 [vout];
    [0:a] atempo=1.1, rubberband=pitch=1.12 [a0];
    [a0][1:a] amix=inputs=2 [aout]
  " \
  -map [vout] -map [aout] -c:v libx264 -c:a aac output.mp4
```

---

## ⚠️ Lưu ý

- **Rubberband pitch:** FFmpeg cần build với libRubberBand. Nếu báo lỗi, pitch shift sẽ bị bỏ qua.
- **Preview** chỉ là xấp xỉ (CSS-like PIL transforms), output thực tế do FFmpeg quyết định.
- File video lớn > 4GB cần FFmpeg 64-bit.
