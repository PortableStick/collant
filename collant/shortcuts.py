"""Raccourcis globaux GNOME.

Sous Wayland une appli ne peut pas capter une touche quand elle n'a pas le focus.
Du coup on demande à GNOME de lancer `collant <commande>` sur un raccourci,
et l'instance qui tourne reçoit la commande.
"""

import ast
import shutil
import subprocess
import sys
from pathlib import Path

SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
KEY = "custom-keybindings"
BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/collant-"

SHORTCUTS = [
    # (id, nom, commande, raccourci)
    ("new", "Collant : nouvelle note", "new", "<Super><Shift>n"),
    ("top", "Collant : toujours au-dessus", "top", "<Super><Shift>p"),
    ("capture", "Collant : note + capture", "capture", "<Super><Shift>s"),
    ("toggle", "Collant : afficher / masquer", "toggle", "<Super><Shift>h"),
    ("calc", "Collant : calculatrice NumWorks", "calc", "<Super><Shift>c"),
]


def _gs(*args):
    return subprocess.run(["gsettings", *args], capture_output=True, text=True, check=True).stdout.strip()


def _current_list():
    raw = _gs("get", SCHEMA, KEY)
    if raw.startswith("@as"):
        raw = raw[3:].strip()
    return ast.literal_eval(raw)


def _exe():
    exe = shutil.which("collant")
    if exe:
        return exe
    return f"{sys.executable} -m collant"


def install():
    if not shutil.which("gsettings"):
        print("gsettings introuvable : ça ne marche que sous GNOME.")
        print("Sur un autre bureau, crée les raccourcis à la main avec ces commandes :")
        for _, name, cmd, key in SHORTCUTS:
            print(f"  {key:<20} {_exe()} {cmd}")
        return 1
    paths = _current_list()
    exe = _exe()
    for sid, name, cmd, key in SHORTCUTS:
        path = f"{BASE}{sid}/"
        if path not in paths:
            paths.append(path)
        rel = f"{SCHEMA}.custom-keybinding:{path}"
        _gs("set", rel, "name", name)
        _gs("set", rel, "command", f"{exe} {cmd}")
        _gs("set", rel, "binding", key)
        print(f"  {key:<20} -> collant {cmd}")
    _gs("set", SCHEMA, KEY, str(paths))
    print("Raccourcis ajoutés (modifiables dans Paramètres > Clavier > Raccourcis personnalisés).")
    return 0


def remove():
    if not shutil.which("gsettings"):
        return 1
    paths = [p for p in _current_list() if not p.startswith(BASE)]
    for sid, *_ in SHORTCUTS:
        rel = f"{SCHEMA}.custom-keybinding:{BASE}{sid}/"
        for k in ("name", "command", "binding"):
            subprocess.run(["gsettings", "reset", rel, k], capture_output=True)
    _gs("set", SCHEMA, KEY, str(paths))
    print("Raccourcis Collant retirés.")
    return 0


AUTOSTART = Path.home() / ".config" / "autostart" / "collant.desktop"
APP_ENTRY = Path.home() / ".local" / "share" / "applications" / "collant.desktop"

DESKTOP = """[Desktop Entry]
Type=Application
Name=Collant
Comment=Des post-it sur le bureau
Exec={exe} {cmd}
Icon=accessories-text-editor
Terminal=false
Categories=Utility;
"""


def autostart(enable):
    if enable:
        AUTOSTART.parent.mkdir(parents=True, exist_ok=True)
        AUTOSTART.write_text(DESKTOP.format(exe=_exe(), cmd="show") + "X-GNOME-Autostart-enabled=true\n")
        print(f"Collant se lancera à l'ouverture de session ({AUTOSTART}).")
    else:
        AUTOSTART.unlink(missing_ok=True)
        print("Lancement automatique retiré.")
    return 0


def install_menu_entry():
    APP_ENTRY.parent.mkdir(parents=True, exist_ok=True)
    APP_ENTRY.write_text(DESKTOP.format(exe=_exe(), cmd="open"))
    print(f"Collant ajouté au menu des applications ({APP_ENTRY}).")
    return 0
