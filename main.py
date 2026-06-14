"""
FFmpeg Video Tool — Main Application
=====================================
Python desktop tool với modern dark UI cho xử lý video chống copyright.

Features:
  • Lật ngang (hflip)
  • Thay tốc độ (0.5x – 2.0x)
  • Thay pitch audio (±12 semitones)
  • Xóa nhạc gốc + thêm nhạc TikTok royalty-free
  • Crop / Zoom nhẹ
  • Hue / Saturation
  • Real-time visual preview (PIL transforms)

Dependencies:
  pip install customtkinter pillow opencv-python numpy
"""

import os
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageOps, ImageTk

from music_library import MusicLibrary
from processor import FFmpegProcessor

# ── Theme ─────────────────────────────────────────────────────────────
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

ACCENT   = "#e94560"
BG_DARK  = "#0a0a1a"
BG_MID   = "#16213e"
BG_LIGHT = "#1a2a4a"
BG_CARD  = "#0f1e35"
TEXT_DIM = "#6b7a99"
TEXT_OK  = "#4caf50"
TEXT_WARN = "#ffa500"


# ══════════════════════════════════════════════════════════════════════
#  HELPER WIDGETS
# ══════════════════════════════════════════════════════════════════════

class SectionHeader(ctk.CTkFrame):
    def __init__(self, parent, text: str, **kw):
        super().__init__(parent, fg_color=BG_MID, corner_radius=8, height=34, **kw)
        ctk.CTkLabel(self, text=text,
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=ACCENT).pack(side="left", padx=12, pady=6)


class SliderRow(ctk.CTkFrame):
    """Label + slider + value label in one row."""
    def __init__(self, parent, label: str, var, min_v, max_v,
                 fmt="{:.2f}", suffix="", on_change=None, is_int=False):
        super().__init__(parent, fg_color="transparent")
        self._var = var
        self._fmt = fmt
        self._suffix = suffix
        self._is_int = is_int
        self._cb = on_change

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text=label,
                     font=ctk.CTkFont(size=12),
                     anchor="w").pack(side="left")
        self._val_lbl = ctk.CTkLabel(top,
                                      text=self._render(var.get()),
                                      font=ctk.CTkFont(size=11),
                                      text_color=ACCENT, width=70)
        self._val_lbl.pack(side="right")

        self._slider = ctk.CTkSlider(
            self, variable=var if not is_int else None,
            from_=min_v, to=max_v,
            command=self._on_slide,
            button_color=ACCENT,
            progress_color=ACCENT,
            height=16,
        )
        if is_int:
            self._slider.set(var.get())
        self._slider.pack(fill="x", pady=(2, 0))

    def _render(self, v) -> str:
        if self._is_int:
            return f"{int(v)}{self._suffix}"
        return f"{self._fmt.format(v)}{self._suffix}"

    def _on_slide(self, raw):
        val = int(float(raw)) if self._is_int else float(raw)
        if self._is_int:
            self._var.set(val)
        self._val_lbl.configure(text=self._render(val))
        if self._cb:
            self._cb()


# ══════════════════════════════════════════════════════════════════════
#  MAIN WINDOW
# ══════════════════════════════════════════════════════════════════════

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("🎬 FFmpeg Video Tool — Anti-Copyright")
        self.geometry("1280x780")
        self.minsize(960, 620)
        self.configure(fg_color=BG_DARK)

        self._processor = FFmpegProcessor()
        self._music_lib = MusicLibrary()

        # ── State vars ───────────────────────────────────────────────
        self._input_path  = ""
        self._output_path = ""
        self._music_path  = ""
        self._raw_frame: Image.Image | None = None
        self._photo_ref   = None           # prevent GC
        self._is_processing = False

        # ── Settings vars ────────────────────────────────────────────
        self.v_hflip   = tk.BooleanVar(value=False)
        self.v_speed   = tk.DoubleVar(value=1.0)
        self.v_pitch   = tk.IntVar(value=0)
        self.v_rmvaud  = tk.BooleanVar(value=False)
        self.v_crop    = tk.IntVar(value=0)
        self.v_zoom    = tk.IntVar(value=0)
        self.v_hue     = tk.IntVar(value=0)
        self.v_sat     = tk.DoubleVar(value=1.0)
        self.v_mvol    = tk.DoubleVar(value=0.7)
        self.v_ovol    = tk.DoubleVar(value=0.3)

        self._build()
        self._check_ffmpeg()

    # ──────────────────────────────────────────────────────────────────
    #  BUILD UI
    # ──────────────────────────────────────────────────────────────────

    def _build(self):
        self.grid_columnconfigure(0, weight=0, minsize=350)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_left()
        self._build_right()

    # ── LEFT PANEL ───────────────────────────────────────────────────

    def _build_left(self):
        left = ctk.CTkScrollableFrame(self, width=345, fg_color=BG_CARD,
                                       corner_radius=0,
                                       scrollbar_button_color=BG_LIGHT)
        left.grid(row=0, column=0, sticky="nsew")

        # ── App header ──
        hdr = ctk.CTkFrame(left, fg_color=BG_MID, corner_radius=0)
        hdr.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(hdr, text="🎬  FFmpeg Video Tool",
                     font=ctk.CTkFont(family="Segoe UI", size=17, weight="bold"),
                     text_color=ACCENT).pack(pady=14)
        ctk.CTkLabel(hdr, text="Anti-Copyright · TikTok / YouTube",
                     font=ctk.CTkFont(size=10), text_color=TEXT_DIM).pack(pady=(0, 10))

        # ── Input file ──
        SectionHeader(left, "📁  Video đầu vào").pack(fill="x", padx=8, pady=(4, 3))
        ctk.CTkButton(left, text="📂  Chọn video",
                      command=self._load_video,
                      fg_color=ACCENT, hover_color="#c73652",
                      font=ctk.CTkFont(size=13, weight="bold"),
                      height=42, corner_radius=8).pack(fill="x", padx=10, pady=(0, 4))
        self._lbl_video = ctk.CTkLabel(left, text="Chưa chọn video",
                                        font=ctk.CTkFont(size=10),
                                        text_color=TEXT_DIM, wraplength=310)
        self._lbl_video.pack(padx=10, pady=(0, 8))

        # ── Video transform ──
        SectionHeader(left, "🔄  Video Transform").pack(fill="x", padx=8, pady=(4, 3))
        self._sw_row(left, "↔  Lật ngang (Hflip)", self.v_hflip, self._refresh_preview)
        SliderRow(left, "⚡  Tốc độ", self.v_speed, 0.5, 2.0,
                  fmt="{:.2f}", suffix="x").pack(fill="x", padx=10, pady=3)

        # ── Audio ──
        SectionHeader(left, "🎵  Audio").pack(fill="x", padx=8, pady=(8, 3))
        SliderRow(left, "🎼  Pitch (semitones)", self.v_pitch, -12, 12,
                  fmt="{}", suffix=" st", is_int=True).pack(fill="x", padx=10, pady=3)
        self._sw_row(left, "🔇  Xóa nhạc gốc", self.v_rmvaud)
        SliderRow(left, "🔊  Volume gốc", self.v_ovol, 0.0, 1.0,
                  fmt="{:.2f}").pack(fill="x", padx=10, pady=3)

        # ── Music library ──
        SectionHeader(left, "🎶  Nhạc nền (Royalty-Free)").pack(fill="x", padx=8, pady=(8, 3))
        self._music_frame = ctk.CTkScrollableFrame(left, height=110,
                                                    fg_color=BG_LIGHT,
                                                    corner_radius=8)
        self._music_frame.pack(fill="x", padx=10, pady=(0, 4))
        self._refresh_music_list()

        btn_row = ctk.CTkFrame(left, fg_color="transparent")
        btn_row.pack(fill="x", padx=10, pady=(0, 3))
        ctk.CTkButton(btn_row, text="+ Thêm nhạc", width=105,
                      command=self._add_music, height=28, corner_radius=6,
                      fg_color=BG_LIGHT, hover_color=BG_MID,
                      font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btn_row, text="✕ Bỏ chọn", width=95,
                      command=self._clear_music, height=28, corner_radius=6,
                      fg_color="#3a1010", hover_color="#5a1515",
                      font=ctk.CTkFont(size=11)).pack(side="left")
        self._lbl_music = ctk.CTkLabel(left, text="Chưa chọn nhạc",
                                        font=ctk.CTkFont(size=10),
                                        text_color=TEXT_DIM)
        self._lbl_music.pack(padx=10, pady=(0, 4))
        SliderRow(left, "🎵  Volume nhạc", self.v_mvol, 0.0, 1.0,
                  fmt="{:.2f}").pack(fill="x", padx=10, pady=3)

        # ── Visual adjustments ──
        SectionHeader(left, "🎨  Hình ảnh").pack(fill="x", padx=8, pady=(8, 3))
        SliderRow(left, "✂️  Crop (%)", self.v_crop, 0, 20,
                  fmt="{}", suffix="%", is_int=True,
                  on_change=self._refresh_preview).pack(fill="x", padx=10, pady=3)
        SliderRow(left, "🔍  Zoom (%)", self.v_zoom, 0, 20,
                  fmt="{}", suffix="%", is_int=True,
                  on_change=self._refresh_preview).pack(fill="x", padx=10, pady=3)
        SliderRow(left, "🌈  Hue (°)", self.v_hue, -30, 30,
                  fmt="{}", suffix="°", is_int=True,
                  on_change=self._refresh_preview).pack(fill="x", padx=10, pady=3)
        SliderRow(left, "✨  Saturation", self.v_sat, 0.5, 2.0,
                  fmt="{:.2f}", suffix="x",
                  on_change=self._refresh_preview).pack(fill="x", padx=10, pady=3)

        # ── Export ──
        SectionHeader(left, "⬇️  Export").pack(fill="x", padx=8, pady=(10, 3))
        ctk.CTkButton(left, text="📁  Chọn file output",
                      command=self._choose_output,
                      fg_color=BG_LIGHT, hover_color=BG_MID,
                      height=34, corner_radius=8).pack(fill="x", padx=10, pady=(0, 3))
        self._lbl_output = ctk.CTkLabel(left, text="Output: chưa chọn",
                                         font=ctk.CTkFont(size=10),
                                         text_color=TEXT_DIM, wraplength=310)
        self._lbl_output.pack(padx=10, pady=(0, 6))

        self._progress = ctk.CTkProgressBar(left, height=6,
                                             progress_color=ACCENT)
        self._progress.pack(fill="x", padx=10, pady=(0, 4))
        self._progress.set(0)

        self._lbl_status = ctk.CTkLabel(left, text="Sẵn sàng",
                                         font=ctk.CTkFont(size=11),
                                         text_color=TEXT_DIM)
        self._lbl_status.pack(padx=10, pady=(0, 6))

        self._btn_export = ctk.CTkButton(
            left, text="⬇️  EXPORT VIDEO",
            command=self._export,
            fg_color=ACCENT, hover_color="#c73652",
            font=ctk.CTkFont(size=14, weight="bold"),
            height=52, corner_radius=10
        )
        self._btn_export.pack(fill="x", padx=10, pady=(0, 24))

    # ── RIGHT PANEL ──────────────────────────────────────────────────

    def _build_right(self):
        right = ctk.CTkFrame(self, fg_color=BG_DARK, corner_radius=0)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        # Header bar
        topbar = ctk.CTkFrame(right, fg_color=BG_MID, corner_radius=0, height=52)
        topbar.grid(row=0, column=0, sticky="ew")
        topbar.grid_propagate(False)
        ctk.CTkLabel(topbar, text="🎥  Preview — Real-time",
                     font=ctk.CTkFont(size=14, weight="bold"),
                     text_color=ACCENT).pack(side="left", padx=20, pady=14)
        ctk.CTkButton(topbar, text="🔄 Refresh",
                      command=self._refresh_preview,
                      fg_color=BG_LIGHT, hover_color=BG_MID,
                      width=100, height=30, corner_radius=6,
                      font=ctk.CTkFont(size=11)).pack(side="right", padx=16, pady=10)
        ctk.CTkButton(topbar, text="📋 Copy FFmpeg",
                      command=self._copy_command,
                      fg_color=BG_LIGHT, hover_color=BG_MID,
                      width=120, height=30, corner_radius=6,
                      font=ctk.CTkFont(size=11)).pack(side="right", padx=(0, 6), pady=10)

        # Canvas area
        canvas_wrap = ctk.CTkFrame(right, fg_color="#070714", corner_radius=0)
        canvas_wrap.grid(row=1, column=0, sticky="nsew")
        canvas_wrap.grid_rowconfigure(0, weight=1)
        canvas_wrap.grid_columnconfigure(0, weight=1)

        self._canvas = tk.Canvas(canvas_wrap, bg="#070714", highlightthickness=0)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._canvas.bind("<Configure>", lambda e: self._render_canvas())

        # Info bar
        infobar = ctk.CTkFrame(right, fg_color=BG_MID, corner_radius=0, height=36)
        infobar.grid(row=2, column=0, sticky="ew")
        infobar.grid_propagate(False)
        self._lbl_info = ctk.CTkLabel(infobar, text="Chưa có video",
                                       font=ctk.CTkFont(size=11),
                                       text_color=TEXT_DIM)
        self._lbl_info.pack(side="left", padx=16, pady=8)
        self._lbl_cmd = ctk.CTkLabel(infobar, text="",
                                      font=ctk.CTkFont(family="Consolas", size=10),
                                      text_color="#3a4a66",
                                      wraplength=700, justify="left")
        self._lbl_cmd.pack(side="left", padx=8, pady=8)

    # ──────────────────────────────────────────────────────────────────
    #  HELPERS
    # ──────────────────────────────────────────────────────────────────

    def _sw_row(self, parent, label: str, var: tk.BooleanVar, cb=None):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=4)
        ctk.CTkLabel(row, text=label,
                     font=ctk.CTkFont(size=12), anchor="w").pack(side="left")
        ctk.CTkSwitch(row, variable=var, text="",
                      command=cb or (lambda: None),
                      fg_color="#222", button_color=ACCENT,
                      progress_color=ACCENT).pack(side="right")

    # ──────────────────────────────────────────────────────────────────
    #  FILE ACTIONS
    # ──────────────────────────────────────────────────────────────────

    def _load_video(self):
        path = filedialog.askopenfilename(
            title="Chọn video",
            filetypes=[("Video", "*.mp4 *.avi *.mov *.mkv *.webm *.flv *.wmv"), ("All", "*.*")]
        )
        if not path:
            return

        self._input_path = path
        name = os.path.basename(path)
        self._lbl_video.configure(text=f"✓ {name}", text_color=TEXT_OK)

        # Auto output path
        base = os.path.splitext(path)[0]
        self._output_path = base + "_processed.mp4"
        self._lbl_output.configure(
            text=f"Output: {os.path.basename(self._output_path)}",
            text_color=TEXT_OK
        )

        # Extract frame in background
        threading.Thread(target=self._extract_frame, daemon=True).start()

        # Update info
        info = self._processor.get_video_info(path)
        w, h, dur, fps = info["width"], info["height"], info["duration"], info["fps"]
        self._lbl_info.configure(
            text=f"{w}×{h}  |  {dur:.1f}s  |  {fps:.1f} fps",
            text_color="#aaa"
        )

    def _extract_frame(self):
        """Read first frame with OpenCV, store as PIL Image."""
        try:
            cap = cv2.VideoCapture(self._input_path)
            ok, frame = cap.read()
            cap.release()
            if ok:
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                self._raw_frame = Image.fromarray(rgb)
                self.after(0, self._render_canvas)
        except Exception as e:
            print(f"[Preview] frame extract error: {e}")

    def _choose_output(self):
        path = filedialog.asksaveasfilename(
            title="Lưu video output",
            defaultextension=".mp4",
            filetypes=[("MP4", "*.mp4"), ("All", "*.*")]
        )
        if path:
            self._output_path = path
            self._lbl_output.configure(
                text=f"Output: {os.path.basename(path)}",
                text_color=TEXT_OK
            )

    # ──────────────────────────────────────────────────────────────────
    #  MUSIC LIBRARY
    # ──────────────────────────────────────────────────────────────────

    def _refresh_music_list(self):
        for w in self._music_frame.winfo_children():
            w.destroy()

        tracks = self._music_lib.get_all()
        if not tracks:
            ctk.CTkLabel(self._music_frame,
                         text="Chưa có nhạc — nhấn '+ Thêm nhạc'",
                         text_color=TEXT_DIM,
                         font=ctk.CTkFont(size=11)).pack(pady=12)
            return

        for t in tracks:
            exists = os.path.exists(t.get("file", ""))
            icon = "🎵" if exists else "⚠️"
            color = BG_MID if exists else "#2d1a0a"
            hcolor = BG_LIGHT if exists else "#4d2a0a"
            ctk.CTkButton(
                self._music_frame,
                text=f"{icon}  {t['name']}  —  {t['artist']}",
                anchor="w",
                fg_color=color, hover_color=hcolor,
                height=28, corner_radius=4,
                font=ctk.CTkFont(size=11),
                command=lambda track=t: self._select_music(track)
            ).pack(fill="x", pady=2)

    def _select_music(self, track: dict):
        fpath = track.get("file", "")
        if not os.path.exists(fpath):
            messagebox.showwarning(
                "Không tìm thấy",
                f"File nhạc '{track['name']}' không tồn tại.\n\nVui lòng thêm lại file."
            )
            return
        self._music_path = fpath
        self._lbl_music.configure(
            text=f"🎵  {track['name']}", text_color=TEXT_OK
        )

    def _add_music(self):
        path = filedialog.askopenfilename(
            title="Chọn file nhạc",
            filetypes=[("Audio", "*.mp3 *.aac *.wav *.m4a *.flac *.ogg"), ("All", "*.*")]
        )
        if not path:
            return
        track = self._music_lib.add_track(path)
        self._refresh_music_list()
        self._select_music(track)

    def _clear_music(self):
        self._music_path = ""
        self._lbl_music.configure(text="Chưa chọn nhạc", text_color=TEXT_DIM)

    # ──────────────────────────────────────────────────────────────────
    #  PREVIEW
    # ──────────────────────────────────────────────────────────────────

    def _apply_effects(self, img: Image.Image) -> Image.Image:
        """Apply visual effects to PIL image for real-time preview."""
        out = img.copy()

        # Hflip
        if self.v_hflip.get():
            out = ImageOps.mirror(out)

        # Crop
        crop_pct = self.v_crop.get()
        if crop_pct > 0:
            w, h = out.size
            dx = int(w * crop_pct / 200)
            dy = int(h * crop_pct / 200)
            out = out.crop((dx, dy, w - dx, h - dy))

        # Zoom (crop center then resize to original size)
        zoom_pct = self.v_zoom.get()
        if zoom_pct > 0:
            w, h = img.size        # use original dims
            zf = 1.0 + zoom_pct / 100.0
            nw, nh = int(w / zf), int(h / zf)
            x, y = (out.width - nw) // 2, (out.height - nh) // 2
            out = out.crop((x, y, x + nw, y + nh))

        # Saturation
        sat = self.v_sat.get()
        if abs(sat - 1.0) > 0.01:
            out = ImageEnhance.Color(out).enhance(sat)

        # Hue — fast numpy matrix rotation
        hue_deg = self.v_hue.get()
        if hue_deg != 0:
            out = self._apply_hue(out, hue_deg)

        return out

    @staticmethod
    def _apply_hue(img: Image.Image, degrees: float) -> Image.Image:
        arr = np.array(img, dtype=np.float32) / 255.0
        a = np.radians(degrees)
        ca, sa = np.cos(a), np.sin(a)
        # Luminance-preserving hue rotation matrix (based on CSS hue-rotate)
        M = np.array([
            [0.213 + ca*0.787 - sa*0.213,
             0.715 - ca*0.715 - sa*0.715,
             0.072 - ca*0.072 + sa*0.928],
            [0.213 - ca*0.213 + sa*0.143,
             0.715 + ca*0.285 + sa*0.140,
             0.072 - ca*0.072 - sa*0.283],
            [0.213 - ca*0.213 - sa*0.787,
             0.715 - ca*0.715 + sa*0.715,
             0.072 + ca*0.928 + sa*0.072],
        ], dtype=np.float32)
        rotated = arr @ M.T
        rotated = np.clip(rotated, 0.0, 1.0)
        return Image.fromarray((rotated * 255).astype(np.uint8))

    def _refresh_preview(self, *_):
        if self._raw_frame:
            self.after(0, self._render_canvas)

    def _render_canvas(self):
        cw = self._canvas.winfo_width()
        ch = self._canvas.winfo_height()
        self._canvas.delete("all")
        self._canvas.create_rectangle(0, 0, cw, ch, fill="#070714", outline="")

        if self._raw_frame is None:
            self._canvas.create_text(
                cw // 2, ch // 2,
                text="📂  Chọn video để xem preview",
                fill="#333",
                font=("Segoe UI", 16)
            )
            return

        processed = self._apply_effects(self._raw_frame)
        iw, ih = processed.size
        if iw == 0 or ih == 0:
            return
        scale = min(cw / iw, ch / ih, 1.0)
        nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
        thumb = processed.resize((nw, nh), Image.LANCZOS)

        self._photo_ref = ImageTk.PhotoImage(thumb)
        self._canvas.create_image(cw // 2, ch // 2,
                                   image=self._photo_ref, anchor="center")

        # Update command preview in status bar
        try:
            s = self._build_settings()
            cmd = self._processor.build_command(s)
            short = " ".join(cmd[:12]) + " …"
            self._lbl_cmd.configure(text=short)
        except Exception:
            pass

    def _copy_command(self):
        if not self._input_path:
            messagebox.showinfo("Thông báo", "Chọn video trước.")
            return
        s = self._build_settings()
        cmd = self._processor.build_command(s)
        self.clipboard_clear()
        self.clipboard_append(" ".join(cmd))
        messagebox.showinfo("Đã copy", "FFmpeg command đã được copy vào clipboard!")

    # ──────────────────────────────────────────────────────────────────
    #  EXPORT
    # ──────────────────────────────────────────────────────────────────

    def _build_settings(self) -> dict:
        return {
            "input":           self._input_path,
            "output":          self._output_path or "output_processed.mp4",
            "music_path":      self._music_path or None,
            "hflip":           self.v_hflip.get(),
            "speed":           self.v_speed.get(),
            "pitch_semitones": self.v_pitch.get(),
            "remove_audio":    self.v_rmvaud.get(),
            "crop_percent":    self.v_crop.get(),
            "zoom_percent":    self.v_zoom.get(),
            "hue":             self.v_hue.get(),
            "saturation":      self.v_sat.get(),
            "music_volume":    self.v_mvol.get(),
            "original_volume": self.v_ovol.get(),
        }

    def _export(self):
        if not self._input_path:
            messagebox.showerror("Lỗi", "Vui lòng chọn video đầu vào!")
            return
        if not self._output_path:
            messagebox.showerror("Lỗi", "Vui lòng chọn đường dẫn output!")
            return
        if self._is_processing:
            # Cancel
            self._processor.cancel()
            self._btn_export.configure(text="⬇️  EXPORT VIDEO", fg_color=ACCENT)
            self._lbl_status.configure(text="Đã hủy", text_color=TEXT_WARN)
            self._is_processing = False
            return

        self._is_processing = True
        self._btn_export.configure(text="⏹  HỦY",
                                    fg_color="#555", hover_color="#444")
        self._progress.set(0)
        self._lbl_status.configure(text="Đang khởi động FFmpeg…",
                                    text_color=TEXT_WARN)

        settings = self._build_settings()

        def on_progress(p: float):
            self.after(0, lambda: [
                self._progress.set(p),
                self._lbl_status.configure(
                    text=f"Đang xử lý: {p*100:.1f}%",
                    text_color=TEXT_WARN
                )
            ])

        def on_done(ok: bool, err: str | None):
            def _ui():
                self._is_processing = False
                self._btn_export.configure(text="⬇️  EXPORT VIDEO",
                                            fg_color=ACCENT, hover_color="#c73652")
                if ok:
                    self._progress.set(1.0)
                    self._lbl_status.configure(text="✓ Hoàn thành!", text_color=TEXT_OK)
                    messagebox.showinfo(
                        "✓ Thành công",
                        f"Video đã xuất thành công!\n\n📂 {settings['output']}"
                    )
                    out_dir = os.path.dirname(settings["output"])
                    if out_dir and os.path.isdir(out_dir):
                        os.startfile(out_dir)
                else:
                    self._progress.set(0)
                    self._lbl_status.configure(text="✗ Lỗi!", text_color=ACCENT)
                    messagebox.showerror("FFmpeg Error",
                                         f"Có lỗi xảy ra:\n\n{err or 'Unknown error'}")
            self.after(0, _ui)

        self._processor.process_video(settings, on_progress, on_done)

    # ──────────────────────────────────────────────────────────────────
    #  STARTUP CHECK
    # ──────────────────────────────────────────────────────────────────

    def _check_ffmpeg(self):
        if not self._processor.is_available():
            ans = messagebox.askyesno(
                "⚠️ FFmpeg không tìm thấy",
                "FFmpeg chưa được cài hoặc không có trong PATH.\n\n"
                "Cách cài nhanh (chạy PowerShell với Admin):\n"
                "   winget install ffmpeg\n"
                "hoặc tải tại: https://ffmpeg.org/download.html\n\n"
                "Bạn có muốn chỉ đường dẫn ffmpeg.exe thủ công không?",
                icon="warning"
            )
            if ans:
                path = filedialog.askopenfilename(
                    title="Chọn ffmpeg.exe",
                    filetypes=[("FFmpeg", "ffmpeg.exe"), ("All", "*.*")]
                )
                if path and os.path.isfile(path):
                    self._processor.ffmpeg_path = path
                    messagebox.showinfo("✓ OK", f"Đã dùng FFmpeg tại:\n{path}")


# ══════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app = App()
    app.mainloop()
