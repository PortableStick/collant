"""Récupère le code source d'Epsilon (le logiciel des calculatrices NumWorks) et compile
son simulateur Linux sur la machine de l'utilisateur.

Rien de NumWorks n'est distribué avec Collant : le code est téléchargé depuis le dépôt
officiel et compilé en local, pour un usage personnel.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from .store import DATA_DIR

REPO = "https://github.com/numworks/epsilon.git"
CALC_DIR = DATA_DIR / "numworks"
SRC_DIR = CALC_DIR / "epsilon-src"
BINARY = CALC_DIR / "epsilon.bin"

PKGCONFIG = ["freetype2", "libpng", "libjpeg", "x11", "xext"]
TOOLS = ["git", "make", "g++", "pkg-config"]
PY_DEPS = ["setuptools", "lz4", "parse", "pyelftools", "pypng", "pyyaml", "rich", "stringcase"]

DNF = "sudo dnf install git make gcc-c++ pkgconf-pkg-config freetype-devel libpng-devel libjpeg-turbo-devel libX11-devel libXext-devel"
APT = "sudo apt install git build-essential pkg-config libfreetype6-dev libpng-dev libjpeg-dev libx11-dev libxext-dev"


def installed():
    return BINARY.exists() and os.access(BINARY, os.X_OK)


def _missing_deps():
    missing = [t for t in TOOLS if not shutil.which(t)]
    if shutil.which("pkg-config"):
        for pkg in PKGCONFIG:
            if subprocess.run(["pkg-config", "--exists", pkg]).returncode != 0:
                missing.append(pkg)
    return missing


def _run(cmd, **kw):
    print("  $", " ".join(str(c) for c in cmd))
    subprocess.run(cmd, check=True, **kw)


def build():
    print("Compilation de la calculatrice NumWorks (Epsilon) pour Collant.\n")
    missing = _missing_deps()
    if missing:
        print("Il manque des outils pour compiler :", ", ".join(missing))
        print("Sous Fedora :\n  " + DNF)
        print("Sous Debian / Ubuntu :\n  " + APT)
        return 1

    CALC_DIR.mkdir(parents=True, exist_ok=True)
    try:
        if (SRC_DIR / ".git").exists():
            print("Mise à jour du code source…")
            _run(["git", "-C", SRC_DIR, "pull", "--ff-only", "--depth", "1"])
        else:
            print("Téléchargement du code source (~60 Mo)…")
            _run(["git", "clone", "--depth", "1", REPO, SRC_DIR])

        venv = SRC_DIR / ".venv"
        python = venv / "bin" / "python3"
        if not python.exists():
            print("Outils Python de compilation…")
            base = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
            _run([base, "-m", "venv", venv])
            _run([python, "-m", "pip", "install", "-q", *PY_DEPS])

        print("Compilation (quelques minutes)…")
        _run(["make", "-C", SRC_DIR / "epsilon", f"-j{os.cpu_count() or 2}",
              "PLATFORM=simulator", f"PYTHON={python}", "epsilon.bin"])
    except subprocess.CalledProcessError as e:
        print(f"\nÉchec : {e}")
        return 1

    built = sorted((SRC_DIR / "epsilon" / "output").rglob("epsilon.bin"), key=lambda p: p.stat().st_mtime)
    if not built:
        print("Compilation terminée mais epsilon.bin introuvable.")
        return 1
    shutil.copy2(built[-1], BINARY)
    BINARY.chmod(0o755)
    print(f"\nCalculatrice prête : {BINARY}")
    print("Elle s'ouvre avec le bouton calculatrice d'une note, Ctrl+K, ou `collant calc`.")
    return 0


def remove():
    shutil.rmtree(CALC_DIR, ignore_errors=True)
    print("Calculatrice et code source supprimés.")
    return 0
