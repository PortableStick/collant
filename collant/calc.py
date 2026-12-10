"""Le post-it calculatrice : le simulateur NumWorks compilé en local, inséré dans un cadre Collant.

Le simulateur est un programme SDL qui ouvre sa propre fenêtre X11. On le lance,
on retrouve sa fenêtre grâce à son PID, puis Qt la reparente dans le post-it.
"""

from PySide6.QtCore import QEvent, QProcess, QProcessEnvironment, QSize, Qt, QTimer
from PySide6.QtGui import QCursor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMenu, QSizeGrip, QToolButton, QVBoxLayout, QWidget,
)

from . import calc_build, x11
from .note import EDGE, FOLD, TITLE_H, FramedWindow, paint_icon

CALC_COLOR = "#eceff1"
FG = "#37474f"
DEFAULT = {"x": None, "y": None, "w": 330, "h": 640, "pinned": True, "theme": "light"}


class CalcBar(QWidget):
    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setFixedHeight(TITLE_H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 0)
        lay.setSpacing(1)

        def btn(kind, tip, slot):
            b = QToolButton(self)
            b.setProperty("kind", kind)
            b.setIconSize(QSize(16, 16))
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            lay.addWidget(b)
            return b

        self.pin_btn = btn("pin", "Toujours au-dessus  (Ctrl+T)", win.toggle_pinned)
        title = QLabel("NumWorks", self)
        title.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(title, 1)
        self.menu_btn = btn("menu", "Options", win.show_menu)
        self.close_btn = btn("close", "Masquer la calculatrice  (Ctrl+W)\nelle garde ses calculs en cours", win.hide)
        self.setStyleSheet(f"""
            QLabel {{ color: {FG}; font-size: 9pt; }}
            QToolButton {{ border: none; padding: 3px; border-radius: 4px; }}
            QToolButton:hover {{ background: rgba(0,0,0,30); }}
        """)

    def recolor(self, pinned):
        for b in (self.pin_btn, self.menu_btn, self.close_btn):
            kind = b.property("kind")
            b.setIcon(paint_icon("pinned" if kind == "pin" and pinned else kind, FG))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.win.windowHandle().startSystemMove()

    def contextMenuEvent(self, e):
        self.win.show_menu(e.globalPos())


class Slot(QWidget):
    """Fenêtre X11 native vide dans laquelle on place la fenêtre du simulateur."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.setAttribute(Qt.WA_DontCreateNativeAncestors, True)
        self.embedder = None

    def pixel_size(self):
        r = self.devicePixelRatioF()
        return round(self.width() * r), round(self.height() * r)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.embedder:
            self.embedder.resize(*self.pixel_size())


class CalcWindow(FramedWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.data = app.store.extra.setdefault("calc", dict(DEFAULT))
        for k, v in DEFAULT.items():
            self.data.setdefault(k, v)
        self.setWindowTitle("Calculatrice — Collant")
        self.setMinimumSize(180, 300)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(EDGE // 2, 0, EDGE // 2, EDGE // 2 + 2)
        lay.setSpacing(0)
        self.bar = CalcBar(self)
        lay.addWidget(self.bar)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(self.body, 1)
        self.status = QLabel("Démarrage de la calculatrice…", self)
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {FG};")
        self.body.addWidget(self.status)
        self.slot = Slot(self)
        self.slot.hide()
        self.body.addWidget(self.slot, 1)
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(FOLD, FOLD)
        self.grip.setStyleSheet("background: transparent;")

        self.proc = None
        self.embedder = None
        self._tries = 0

        for keys, slot in (("Ctrl+T", self.toggle_pinned), ("Ctrl+W", self.hide)):
            s = QShortcut(QKeySequence(keys), self)
            s.activated.connect(slot)

        self.resize(self.data["w"], self.data["h"])
        if self.data.get("x") is not None:
            self.move(self.data["x"], self.data["y"])
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.data["pinned"])
        self.bar.recolor(self.data["pinned"])

    def frame_color(self):
        return CALC_COLOR

    # --- le simulateur ------------------------------------------------------
    def open(self):
        self.show()
        self.raise_()
        self.activateWindow()
        if self.proc is None or self.proc.state() == QProcess.NotRunning:
            self.start()
        else:
            QTimer.singleShot(100, self._focus_calc)

    def start(self):
        if not calc_build.installed():
            self.status.setText(
                "La calculatrice n'est pas encore compilée.\n\n"
                "Lance cette commande une fois dans un terminal :\n\n"
                "collant --build-calc"
            )
            self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
            return
        self._drop_container()
        self.status.setText("Démarrage de la calculatrice…")
        self.status.show()
        env = QProcessEnvironment.systemEnvironment()
        env.insert("SDL_VIDEODRIVER", "x11")  # la fenêtre doit être X11 pour être insérée
        self.proc = QProcess(self)
        self.proc.setProcessEnvironment(env)
        self.proc.setProgram(str(calc_build.BINARY))
        self.proc.setArguments(["--language", "fr", "--theme", self.data["theme"]])
        self.proc.finished.connect(self._on_exit)
        self.proc.start()
        self._tries = 0
        QTimer.singleShot(50, self._attach)

    def _attach(self):
        if self.proc is None or self.proc.state() != QProcess.Running:
            if self.proc is not None and self.proc.state() == QProcess.Starting:
                QTimer.singleShot(50, self._attach)
            return
        wid = x11.window_of_pid(self.proc.processId())
        if wid is None:
            self._tries += 1
            if self._tries < 100:  # 5 s max
                QTimer.singleShot(50, self._attach)
            else:
                self.status.setText("La fenêtre de la calculatrice n'a pas été trouvée.")
            return
        # 1) on demande au bureau de relâcher la fenêtre…
        self.embedder = x11.Embedder()
        self.embedder.withdraw(wid)
        self._tries = 0
        QTimer.singleShot(20, self._reparent)

    def _reparent(self):
        # 2) … on attend qu'il l'ait fait, puis on la met dans le post-it
        if self.embedder is None:
            return
        if not self.embedder.is_withdrawn() and self._tries < 50:
            self._tries += 1
            QTimer.singleShot(20, self._reparent)
            return
        self.status.hide()
        self.slot.show()
        self.slot.embedder = self.embedder
        self.embedder.reparent(int(self.slot.winId()), *self.slot.pixel_size())
        # SDL remet parfois sa fenêtre à son ancienne position après le reparentage :
        # on la recale en (0, 0) pendant les premiers instants
        for delay in (50, 200, 500, 1000, 2000):
            QTimer.singleShot(delay, self._realign)
        QTimer.singleShot(100, self._focus_calc)

    def _realign(self):
        if self.embedder:
            self.embedder.resize(*self.slot.pixel_size())

    def _focus_calc(self):
        """Donne le clavier au simulateur. Jamais pendant un clic maintenu : si on le fait
        pendant que GNOME déplace la fenêtre, le déplacement est annulé."""
        if not (self.embedder and self.isActiveWindow()):
            return
        if self.embedder.buttons_down():
            QTimer.singleShot(150, self._focus_calc)
            return
        self.embedder.focus()

    def _drop_container(self):
        self.slot.embedder = None
        if self.embedder is not None:
            self.embedder.close()
            self.embedder = None
        self.slot.hide()

    def _on_exit(self, *_):
        self._drop_container()
        if not self.app.quitting:
            self.status.setText("La calculatrice s'est arrêtée.\nClic droit sur la barre > Redémarrer.")
            self.status.show()

    def stop(self):
        if self.proc is not None and self.proc.state() != QProcess.NotRunning:
            self.proc.finished.disconnect(self._on_exit)
            self.proc.terminate()
            if not self.proc.waitForFinished(1500):
                self.proc.kill()
        self._drop_container()
        self.proc = None

    def restart(self):
        self.stop()
        self.start()

    # --- options ------------------------------------------------------------
    def toggle_pinned(self):
        on = not self.data["pinned"]
        self.data["pinned"] = on
        geo, visible = self.geometry(), self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.bar.recolor(on)
        if visible:
            self.setGeometry(geo)
            self.show()
        self.app.save_soon()

    def set_theme(self, theme):
        self.data["theme"] = theme
        self.app.save_soon()
        self.restart()

    def show_menu(self, pos=None):
        m = QMenu(self)
        a = m.addAction("Toujours au-dessus\tCtrl+T")
        a.setCheckable(True)
        a.setChecked(self.data["pinned"])
        a.triggered.connect(self.toggle_pinned)
        th = m.addMenu("Thème")
        for key, label in (("light", "Clair"), ("dark", "Sombre")):
            a = th.addAction(label)
            a.setCheckable(True)
            a.setChecked(self.data["theme"] == key)
            a.triggered.connect(lambda _=False, k=key: self.set_theme(k))
        m.addSeparator()
        m.addAction("Redémarrer la calculatrice", self.restart)
        m.addAction("Masquer\tCtrl+W", self.hide)
        m.addAction("Fermer (libère la mémoire)", self.close_calc)
        m.exec(pos or QCursor.pos())

    def close_calc(self):
        self.stop()
        self.hide()

    # --- événements ---------------------------------------------------------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grip.move(self.width() - FOLD, self.height() - FOLD)
        self.grip.raise_()
        self.data["w"], self.data["h"] = self.width(), self.height()
        self.app.save_soon()

    def moveEvent(self, e):
        super().moveEvent(e)
        self.data["x"], self.data["y"] = self.x(), self.y()
        self.app.save_soon()

    def changeEvent(self, e):
        # le clavier va à la calculatrice dès que le post-it est au premier plan
        if e.type() == QEvent.ActivationChange and self.isActiveWindow():
            QTimer.singleShot(50, self._focus_calc)
        super().changeEvent(e)

    def closeEvent(self, e):
        if self.app.quitting:
            self.stop()
            e.accept()
            return
        e.ignore()
        self.hide()

