"""Point d'entrée : gère toutes les notes, le serveur local et l'icône de la barre système."""

import argparse
import os
import sys

COMMANDS = {
    "open": "affiche toutes les notes (en crée une s'il n'y en a pas, par défaut)",
    "new": "nouvelle note",
    "capture": "nouvelle note avec une capture d'écran",
    "top": "bascule « toujours au-dessus » sur la dernière note utilisée",
    "toggle": "affiche / masque toutes les notes",
    "show": "affiche toutes les notes",
    "hide": "masque toutes les notes",
    "calc": "ouvre / masque la calculatrice NumWorks",
    "restore": "restaure la dernière note supprimée",
    "quit": "ferme Collant",
}


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="collant",
        description="Des post-it sur ton bureau.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="commandes :\n" + "\n".join(f"  {k:<9} {v}" for k, v in COMMANDS.items()),
    )
    p.add_argument("command", nargs="?", default="open", choices=list(COMMANDS), metavar="commande")
    p.add_argument("--install-shortcuts", action="store_true",
                   help="ajoute les raccourcis clavier globaux dans GNOME")
    p.add_argument("--remove-shortcuts", action="store_true",
                   help="retire les raccourcis clavier globaux de GNOME")
    p.add_argument("--autostart", choices=["on", "off"],
                   help="lance Collant (notes visibles) à l'ouverture de session")
    p.add_argument("--menu-entry", action="store_true",
                   help="ajoute Collant au menu des applications")
    p.add_argument("--build-calc", action="store_true",
                   help="télécharge et compile la calculatrice NumWorks (Epsilon) en local")
    p.add_argument("--remove-calc", action="store_true",
                   help="supprime la calculatrice compilée et son code source")
    p.add_argument("--native-wayland", action="store_true",
                   help="tourne en Wayland natif (mais « toujours au-dessus » ne marchera pas sous GNOME)")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if args.build_calc or args.remove_calc:
        from . import calc_build
        return calc_build.build() if args.build_calc else calc_build.remove()

    if args.install_shortcuts or args.remove_shortcuts or args.autostart or args.menu_entry:
        from . import shortcuts
        if args.install_shortcuts:
            shortcuts.install()
        if args.remove_shortcuts:
            shortcuts.remove()
        if args.autostart:
            shortcuts.autostart(args.autostart == "on")
        if args.menu_entry:
            shortcuts.install_menu_entry()
        return 0

    # Sous Wayland, une appli ne peut pas se mettre « toujours au-dessus » toute seule.
    # En passant par XWayland (xcb), GNOME et KDE respectent la demande.
    if (os.environ.get("XDG_SESSION_TYPE") == "wayland" and not args.native_wayland
            and "QT_QPA_PLATFORM" not in os.environ):
        os.environ["QT_QPA_PLATFORM"] = "xcb"

    # bruit inutile au démarrage sous XWayland
    os.environ.setdefault("QT_LOGGING_RULES", "qt.qpa.services=false")

    from . import ipc
    if ipc.send(args.command):
        return 0  # une instance tourne déjà, elle s'en occupe
    if args.command == "quit":
        return 0

    from .manager import Collant
    app = Collant(sys.argv[:1])
    app.start(args.command)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
