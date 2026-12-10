"""Stockage des notes : un fichier JSON + un dossier d'images."""

import json
import os
import re
import time
import uuid
from pathlib import Path

DATA_DIR = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "collant"
IMG_DIR = DATA_DIR / "images"
NOTES_FILE = DATA_DIR / "notes.json"

TRASH_MAX = 30
IMG_RE = re.compile(r'src="(images/[^"]+)"')

DEFAULT_NOTE = {
    "x": None,
    "y": None,
    "w": 280,
    "h": 260,
    "color": "jaune",
    "html": "",
    "pinned": False,
    "rolled": False,
    "opacity": 1.0,
    "font_size": 11,
    "visible": True,
}


def new_id():
    return uuid.uuid4().hex[:12]


class Store:
    def __init__(self):
        IMG_DIR.mkdir(parents=True, exist_ok=True)
        self.notes = {}
        self.trash = []
        self.extra = {}  # réglages hors notes (la calculatrice…)
        self.load()

    def load(self):
        if not NOTES_FILE.exists():
            return
        try:
            data = json.loads(NOTES_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            # fichier cassé : on le garde de côté au lieu de l'écraser
            NOTES_FILE.rename(NOTES_FILE.with_suffix(f".broken-{int(time.time())}.json"))
            return
        for nid, note in data.get("notes", {}).items():
            self.notes[nid] = {**DEFAULT_NOTE, **note}
        self.trash = data.get("trash", [])
        self.extra = data.get("extra", {})

    def save(self):
        tmp = NOTES_FILE.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"notes": self.notes, "trash": self.trash, "extra": self.extra}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        os.replace(tmp, NOTES_FILE)

    def create(self, **overrides):
        nid = new_id()
        self.notes[nid] = {**DEFAULT_NOTE, "created": time.time(), **overrides}
        return nid

    def delete(self, nid):
        note = self.notes.pop(nid, None)
        if note is None:
            return
        self.trash.append({"id": nid, "deleted": time.time(), **note})
        self.trash = self.trash[-TRASH_MAX:]
        self.cleanup_images()

    def restore_last(self):
        if not self.trash:
            return None
        note = self.trash.pop()
        nid = note.pop("id")
        note.pop("deleted", None)
        note["visible"] = True
        self.notes[nid] = {**DEFAULT_NOTE, **note}
        return nid

    def new_image_path(self):
        name = f"images/{new_id()}.png"
        return name, DATA_DIR / name

    def cleanup_images(self):
        """Vire les images qui ne sont plus utilisées par aucune note (ni la corbeille)."""
        used = set()
        for note in list(self.notes.values()) + self.trash:
            used.update(IMG_RE.findall(note.get("html", "")))
        for f in IMG_DIR.glob("*.png"):
            if f"images/{f.name}" not in used and time.time() - f.stat().st_mtime > 60:
                f.unlink(missing_ok=True)
