"""
Music Library — Manage royalty-free music tracks for the video tool.
"""
import json
import os

_LIBRARY_FILE = os.path.join(
    os.path.dirname(__file__), "assets", "music", "library.json"
)


class MusicLibrary:
    def __init__(self):
        self.tracks: list[dict] = []
        self._load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load(self):
        os.makedirs(os.path.dirname(_LIBRARY_FILE), exist_ok=True)
        if os.path.exists(_LIBRARY_FILE):
            try:
                with open(_LIBRARY_FILE, "r", encoding="utf-8") as f:
                    self.tracks = json.load(f) or []
            except Exception:
                self.tracks = []
        else:
            self.tracks = []
            self._save()

    def _save(self):
        with open(_LIBRARY_FILE, "w", encoding="utf-8") as f:
            json.dump(self.tracks, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------
    def add_track(self, filepath: str, name: str = None) -> dict:
        fname = os.path.basename(filepath)
        track = {
            "id": self._next_id(),
            "name": name or os.path.splitext(fname)[0],
            "artist": "Custom",
            "genre": "Custom",
            "file": os.path.abspath(filepath),
        }
        self.tracks.append(track)
        self._save()
        return track

    def remove_track(self, track_id: int):
        self.tracks = [t for t in self.tracks if t["id"] != track_id]
        self._save()

    def get_all(self) -> list[dict]:
        return self.tracks

    def get_valid(self) -> list[dict]:
        """Return only tracks with existing audio files."""
        return [t for t in self.tracks if os.path.exists(t.get("file", ""))]

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------
    def _next_id(self) -> int:
        return max((t["id"] for t in self.tracks), default=0) + 1
