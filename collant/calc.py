"""Le post-it calculatrice : le simulateur NumWorks compilé en local, inséré dans un cadre Collant.

Le simulateur est un programme SDL qui ouvre sa propre fenêtre X11. On le lance,
on retrouve sa fenêtre grâce à son PID, on lui enlève sa bordure, on la rattache
au post-it, puis on la pose sur la zone prévue et on la fait suivre le post-it.
"""

from PySide6.QtCore import QEvent, QPoint, QProcess, QProcessEnvironment, QSize, Qt, QTimer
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
        # zone vide sur laquelle on pose la fenêtre du simulateur
        self.slot = QWidget(self)
        self.slot.hide()
        self.body.addWidget(self.slot, 1)
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(FOLD, FOLD)
        self.grip.setStyleSheet("background: transparent;")

        self.proc = None
        self.follower = None
        self._tries = 0
        # suivi : on relit la vraie position du post-it auprès de X11, parce que Qt
        # ne signale pas toujours les déplacements faits à la souris par GNOME
        self._track = QTimer(self, interval=80, timeout=self._tick)
        self._ticks = 0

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

    def xid(self):
        """Id X11 réel du post-it. QWidget.winId() garde l'ancien id quand Qt recrée
        la fenêtre (changement de drapeaux), windowHandle().winId() est toujours à jour."""
        handle = self.windowHandle()
        return int(handle.winId()) if handle else int(self.winId())

    # --- le simulateur ------------------------------------------------------
    def open(self):
        self.show()
        self.raise_()
        self.activateWindow()
        if self.proc is None or self.proc.state() == QProcess.NotRunning:
            self.start()
        elif self.follower:
            self._place()
            self.follower.raise_()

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
        self.follower = x11.Follower(wid)
        self.follower.setup(self.xid(), self.data["pinned"])
        self.status.hide()
        self.slot.show()
        self._ticks = 0
        self._track.start()
        # GNOME place la fenêtre (et oublie nos états) quand il la prend en charge :
        # on recale et on renvoie les états plusieurs fois au début
        for delay in (0, 100, 300, 800, 1500, 3000):
            QTimer.singleShot(delay, self._place)

    def _place(self):
        """Pose la fenêtre du simulateur pile sur la zone prévue du post-it."""
        if not self.follower or not self.isVisible():
            return
        # Qt recrée parfois la fenêtre du post-it (changement de drapeaux…) :
        # on rattache le simulateur à la fenêtre actuelle, sinon il passe derrière
        self.follower.set_owner(self.xid())
        r = self.slot.devicePixelRatioF()
        # position du post-it lue auprès de X11 + décalage de la zone dans le post-it
        fx, fy = self.follower.window_pos(self.xid())
        off = self.slot.mapTo(self, QPoint(0, 0))
        self.follower.place(fx + round(off.x() * r), fy + round(off.y() * r),
                            round(self.slot.width() * r), round(self.slot.height() * r))

    def _tick(self):
        if not self.follower or not self.isVisible():
            self._track.stop()
            return
        self._place()
        self._ticks += 1
        # états revérifiés souvent juste après l'affichage, puis environ une fois par seconde
        if self._ticks % 12 == 0 or (self._ticks < 24 and self._ticks % 3 == 0):
            self.follower.ensure_states(self.data["pinned"])

    def _drop_container(self):
        if self.follower is not None:
            self.follower.close()
            self.follower = None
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
        if self.follower:
            # Qt a recréé la fenêtre du post-it : on rattache le simulateur à la nouvelle
            self.follower.set_owner(self.xid())
            self.follower.set_above(on)
            QTimer.singleShot(50, self._place)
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
        self._place()
        self.app.save_soon()

    def moveEvent(self, e):
        super().moveEvent(e)
        self.data["x"], self.data["y"] = self.x(), self.y()
        self._place()  # le simulateur suit le post-it
        if self.follower:
            QTimer.singleShot(50, self._bring_front)
        self.app.save_soon()

    def changeEvent(self, e):
        # clic sur le post-it : GNOME le met au premier plan, on remet la calculatrice devant
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and self.follower:
            self._bring_front()
        super().changeEvent(e)

    def _bring_front(self):
        """Remet la calculatrice devant le cadre, une fois le clic relâché
        (on ne touche à rien pendant que GNOME déplace le post-it)."""
        if not self.follower:
            return
        if self.follower.buttons_down():
            QTimer.singleShot(100, self._bring_front)
            return
        self._place()
        self.follower.raise_()

    def showEvent(self, e):
        super().showEvent(e)
        if self.follower:
            self.follower.show(self.data["pinned"])
            QTimer.singleShot(0, self._place)
            for delay in (150, 500, 1500):
                QTimer.singleShot(delay, self._place)
            self._ticks = 0
            self._track.start()

    def hideEvent(self, e):
        super().hideEvent(e)
        if self.follower and not self.app.quitting:
            self.follower.hide()

    def closeEvent(self, e):
        if self.app.quitting:
            self.stop()
            e.accept()
            return
        e.ignore()
        self.hide()

