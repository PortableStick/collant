"""L'application Qt : la liste des notes, la sauvegarde, la barre système."""

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import ipc
from .note import COLORS, NoteWindow
from .screenshot import PortalScreenshot
from .store import DEFAULT_NOTE, Store


def make_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 50))
    p.drawRect(8, 10, 50, 50)
    p.setBrush(QColor(COLORS["jaune"]))
    p.drawPolygon([QPoint(6, 6), QPoint(56, 6), QPoint(56, 42), QPoint(42, 56), QPoint(6, 56)])
    p.setBrush(QColor("#f9a825"))
    p.drawPolygon([QPoint(56, 42), QPoint(42, 42), QPoint(42, 56)])
    p.setBrush(QColor("#e53935"))
    p.drawEllipse(25, 2, 12, 12)
    p.end()
    return QIcon(pm)


class Collant(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self.setApplicationName("collant")
        self.setApplicationDisplayName("Collant")
        self.setDesktopFileName("collant")
        self.setQuitOnLastWindowClosed(False)
        self.setWindowIcon(make_icon())

        self.store = Store()
        self.windows = {}
        self.last_active = None
        self.quitting = False
        self._capture_target = None
        self.aboutToQuit.connect(lambda: setattr(self, "quitting", True))

        self._save_timer = QTimer(self, singleShot=True, interval=600, timeout=self.store.save)
        self.aboutToQuit.connect(self.store.save)

        self.shot = PortalScreenshot(self)
        self.shot.finished.connect(self._capture_finished)

        self.server = ipc.listen(self.run_command, self)
        self.calc = None
        self._tray()

    # --- démarrage ------------------------------------------------------
    def start(self, command):
        for nid, data in self.store.notes.items():
            w = self._make_window(nid, data)
            if data.get("visible", True) and command != "hide":
                w.show()
        self.store.cleanup_images()
        if command != "show" or not self.windows:
            self.run_command(command)

    def _make_window(self, nid, data):
        w = NoteWindow(self, nid, data)
        w.changed.connect(lambda _nid: self._save_timer.start())
        self.windows[nid] = w
        return w

    def run_command(self, cmd):
        if cmd == "open":
            if not self.windows:
                self.new_note()
            else:
                self.show_all()
        elif cmd == "new":
            self.new_note()
        elif cmd == "capture":
            w = self.new_note()
            QTimer.singleShot(150, w.capture)
        elif cmd == "top":
            w = self._current()
            if w:
                if not w.isVisible():
                    self._show(w)
                w.toggle_pinned()
        elif cmd == "toggle":
            if any(w.isVisible() for w in self.windows.values()):
                self.hide_all()
            else:
                self.show_all()
        elif cmd == "show":
            self.show_all()
        elif cmd == "hide":
            self.hide_all()
        elif cmd == "calc":
            self.toggle_calc()
        elif cmd == "restore":
            self.restore_last()
        elif cmd == "quit":
            self.quit_app()

    def _current(self):
        if self.last_active in self.windows:
            return self.windows[self.last_active]
        visible = [w for w in self.windows.values() if w.isVisible()]
        return (visible or list(self.windows.values()) or [None])[-1]

    # --- actions --------------------------------------------------------
    def new_note(self):
        src = self._current()
        kw = {}
        if src is not None and src.isVisible():
            # la nouvelle note apparaît décalée par rapport à la courante, même couleur
            kw = {"x": src.x() + 30, "y": src.y() + 30, "color": src.data["color"]}
        else:
            # près de la souris, mais entièrement sur l'écran
            pos = QCursor.pos()
            screen = self.screenAt(pos) or self.primaryScreen()
            area = screen.availableGeometry()
            w, h = DEFAULT_NOTE["w"], DEFAULT_NOTE["h"]
            x = min(max(pos.x() - w // 2, area.left() + 10), area.right() - w - 10)
            y = min(max(pos.y() - 20, area.top() + 10), area.bottom() - h - 10)
            kw = {"x": x, "y": y}
        nid = self.store.create(**kw)
        w = self._make_window(nid, self.store.notes[nid])
        self._show(w)
        w.edit.setFocus()
        self.last_active = nid
        self._save_timer.start()
        return w

    def _show(self, w):
        w.data["visible"] = True
        w.show()
        w.raise_()
        w.activateWindow()

    def show_all(self):
        for w in self.windows.values():
            self._show(w)
        self._save_timer.start()

    def hide_all(self):
        for w in self.windows.values():
            w.hide()  # on garde visible=True pour qu'elles reviennent au prochain lancement
        self.store.save()

    def delete_note(self, nid):
        w = self.windows.pop(nid, None)
        if w:
            w.hide()
            w.deleteLater()
        self.store.delete(nid)
        self.store.save()
        if self.last_active == nid:
            self.last_active = None

    def restore_last(self):
        nid = self.store.restore_last()
        if nid:
            self._show(self._make_window(nid, self.store.notes[nid]))
            self.store.save()

    def save_soon(self):
        self._save_timer.start()

    def toggle_calc(self):
        """Ouvre la calculatrice, ou la masque si elle est déjà au premier plan."""
        from .calc import CalcWindow  # chargé seulement quand on s'en sert
        if self.calc is None:
            self.calc = CalcWindow(self)
        if self.calc.isVisible() and self.calc.isActiveWindow():
            self.calc.hide()
        else:
            self.calc.open()

    def quit_app(self):
        self.quitting = True
        if self.calc is not None:
            self.calc.stop()
        self.store.save()
        self.quit()

    # --- capture --------------------------------------------------------
    def start_capture(self, note):
        if self._capture_target is not None:
            return
        self._capture_target = note
        note.hide()  # sinon la note cache ce qu'on veut capturer
        # petit délai pour que la fenêtre ait vraiment disparu
        QTimer.singleShot(250, self._do_capture)

    def _do_capture(self):
        if not self.shot.take(interactive=True):
            self._capture_finished("")

    def _capture_finished(self, path):
        note, self._capture_target = self._capture_target, None
        if note is not None and note.nid in self.windows:
            note.capture_done(path)

    # --- barre système --------------------------------------------------
    def _tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(make_icon(), self)
        self.tray.setToolTip("Collant")
        m = QMenu()
        m.addAction("Nouvelle note", self.new_note)
        m.addAction("Nouvelle note avec capture", lambda: self.run_command("capture"))
        m.addAction("Calculatrice NumWorks", self.toggle_calc)
        m.addSeparator()
        m.addAction("Afficher toutes les notes", self.show_all)
        m.addAction("Masquer toutes les notes", self.hide_all)
        m.addAction("Restaurer la dernière supprimée", self.restore_last)
        m.addSeparator()
        m.addAction("Quitter", self.quit_app)
        self._tray_menu = m
        self.tray.setContextMenu(m)
        self.tray.activated.connect(
            lambda r: self.run_command("toggle") if r == QSystemTrayIcon.Trigger else None
        )
        self.tray.show()
