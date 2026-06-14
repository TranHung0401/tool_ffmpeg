"""
FFmpeg Processor — Build & execute FFmpeg commands.
"""
import os
import shutil
import subprocess
import threading
from typing import Callable, Optional


class FFmpegProcessor:
    def __init__(self):
        self.ffmpeg_path = self._find_ffmpeg()
        self._process: Optional[subprocess.Popen] = None

    # ------------------------------------------------------------------
    # Discovery
    # ------------------------------------------------------------------
    def _find_ffmpeg(self) -> str:
        # Check local bin folder next to this script first
        script_dir = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.join(script_dir, "bin", "ffmpeg.exe"),
            os.path.join(script_dir, "ffmpeg", "bin", "ffmpeg.exe"),
            os.path.join(script_dir, "ffmpeg.exe"),
            "ffmpeg",
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\ProgramData\chocolatey\bin\ffmpeg.exe",
            r"C:\ProgramData\scoop\shims\ffmpeg.exe",
        ]
        for c in candidates:
            if os.path.isfile(c):
                return c
            if shutil.which(c):
                return c
        return "ffmpeg"

    def is_available(self) -> bool:
        try:
            subprocess.run(
                [self.ffmpeg_path, "-version"],
                capture_output=True, timeout=5
            )
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Video info
    # ------------------------------------------------------------------
    def get_video_info(self, path: str) -> dict:
        info = {"duration": 0.0, "width": 0, "height": 0, "fps": 0.0}
        try:
            result = subprocess.run(
                [self.ffmpeg_path, "-i", path],
                capture_output=True, text=True, timeout=10
            )
            output = result.stderr

            if "Duration:" in output:
                raw = output.split("Duration:")[1].split(",")[0].strip()
                h, m, s = raw.split(":")
                info["duration"] = float(h) * 3600 + float(m) * 60 + float(s)

            import re
            m = re.search(r"(\d{2,4})x(\d{2,4})", output)
            if m:
                info["width"] = int(m.group(1))
                info["height"] = int(m.group(2))

            fp = re.search(r"(\d+(?:\.\d+)?) fps", output)
            if fp:
                info["fps"] = float(fp.group(1))
        except Exception as e:
            print(f"[FFmpeg] get_video_info error: {e}")
        return info

    # ------------------------------------------------------------------
    # Command builder
    # ------------------------------------------------------------------
    def build_command(self, s: dict) -> list[str]:
        """Build full ffmpeg command from settings dict."""
        cmd = [self.ffmpeg_path, "-y", "-i", s["input"]]

        has_music = bool(s.get("music_path")) and os.path.exists(s.get("music_path", ""))
        if has_music:
            cmd += ["-i", s["music_path"]]

        vf = self._build_vf(s)
        af = self._build_af(s)

        if has_music:
            # Use filter_complex for audio mixing
            fc_parts = []
            vf_str = ",".join(vf) if vf else "copy"
            fc_parts.append(f"[0:v]{vf_str}[vout]")

            remove_orig = s.get("remove_audio", False)
            orig_vol = s.get("original_volume", 0.3)
            music_vol = s.get("music_volume", 0.7)

            if remove_orig:
                fc_parts.append(f"[1:a]volume={music_vol:.2f}[aout]")
            else:
                af_str = ",".join(af) if af else "acopy"
                fc_parts.append(f"[0:a]{af_str},volume={orig_vol:.2f}[a0]")
                fc_parts.append(f"[1:a]volume={music_vol:.2f}[a1]")
                fc_parts.append("[a0][a1]amix=inputs=2:normalize=0[aout]")

            cmd += ["-filter_complex", ";".join(fc_parts)]
            cmd += ["-map", "[vout]", "-map", "[aout]"]
        else:
            if vf:
                cmd += ["-vf", ",".join(vf)]
            if s.get("remove_audio", False):
                cmd += ["-an"]
            elif af:
                cmd += ["-filter:a", ",".join(af)]

        cmd += ["-c:v", "libx264", "-crf", "23", "-preset", "fast"]
        cmd += ["-c:a", "aac", "-b:a", "128k"]
        cmd.append(s["output"])
        return cmd

    def _build_vf(self, s: dict) -> list[str]:
        parts = []
        if s.get("hflip"):
            parts.append("hflip")

        speed = s.get("speed", 1.0)
        if abs(speed - 1.0) > 0.01:
            pts = 1.0 / speed
            parts.append(f"setpts={pts:.5f}*PTS")

        crop = s.get("crop_percent", 0)
        if crop > 0:
            c = 1.0 - crop / 100.0
            cx = f"(iw-iw*{c:.4f})/2"
            cy = f"(ih-ih*{c:.4f})/2"
            parts.append(f"crop=iw*{c:.4f}:ih*{c:.4f}:{cx}:{cy}")

        zoom = s.get("zoom_percent", 0)
        if zoom > 0:
            z = 1.0 + zoom / 100.0
            parts.append(
                f"scale=iw*{z:.4f}:ih*{z:.4f},"
                f"crop=iw/{z:.4f}:ih/{z:.4f}:"
                f"(iw-iw/{z:.4f})/2:(ih-ih/{z:.4f})/2"
            )

        hue = s.get("hue", 0)
        sat = s.get("saturation", 1.0)
        if hue != 0 or abs(sat - 1.0) > 0.01:
            parts.append(f"hue=h={hue}:s={sat:.3f}")

        return parts

    def _build_af(self, s: dict) -> list[str]:
        parts = []
        speed = s.get("speed", 1.0)
        if abs(speed - 1.0) > 0.01:
            # Chain atempo if > 2.0 or < 0.5
            if 0.5 <= speed <= 2.0:
                parts.append(f"atempo={speed:.4f}")
            elif speed > 2.0:
                parts.append("atempo=2.0")
                parts.append(f"atempo={speed/2.0:.4f}")
            else:
                parts.append("atempo=0.5")
                parts.append(f"atempo={speed/0.5:.4f}")

        pitch = s.get("pitch_semitones", 0)
        if pitch != 0:
            factor = 2 ** (pitch / 12.0)
            parts.append(f"rubberband=pitch={factor:.5f}")

        return parts

    # ------------------------------------------------------------------
    # Async processing
    # ------------------------------------------------------------------
    def process_video(
        self,
        settings: dict,
        on_progress: Callable[[float], None] = None,
        on_done: Callable[[bool, Optional[str]], None] = None,
    ):
        def _run():
            cmd = self.build_command(settings)
            print("[FFmpeg] Command:\n  " + " ".join(cmd))

            self._process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

            log_lines = []
            duration = None

            for line in self._process.stdout:
                line = line.rstrip()
                log_lines.append(line)

                if "Duration:" in line and duration is None:
                    try:
                        raw = line.split("Duration:")[1].split(",")[0].strip()
                        h, m, sec = raw.split(":")
                        duration = float(h)*3600 + float(m)*60 + float(sec)
                    except Exception:
                        pass

                if "time=" in line and duration and on_progress:
                    try:
                        raw = line.split("time=")[1].split(" ")[0].strip()
                        h, m, sec = raw.split(":")
                        current = float(h)*3600 + float(m)*60 + float(sec)
                        on_progress(min(current / duration, 1.0))
                    except Exception:
                        pass

            self._process.wait()
            ok = self._process.returncode == 0
            err = None if ok else "\n".join(log_lines[-30:])
            if on_done:
                on_done(ok, err)

        t = threading.Thread(target=_run, daemon=True)
        t.start()

    def cancel(self):
        if self._process and self._process.poll() is None:
            self._process.terminate()
