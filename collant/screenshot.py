"""Capture d'écran via le portail xdg-desktop-portal (marche sous GNOME/KDE Wayland et X11).

Le portail ouvre l'outil de capture du bureau (sélection de zone, fenêtre, écran),
et nous renvoie l'URI du fichier une fois que l'utilisateur a validé.
"""

import uuid
from urllib.parse import unquote, urlparse

from PySide6.QtCore import SLOT, QObject, Signal, Slot
from PySide6.QtDBus import QDBusConnection, QDBusMessage

PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"


class PortalScreenshot(QObject):
    # chemin local du fichier, ou "" si annulé / raté
    finished = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._busy = False
        self._path = None

    def available(self):
        bus = QDBusConnection.sessionBus()
        return bus.isConnected() and bus.interface().isServiceRegistered(PORTAL).value()

    def take(self, interactive=True):
        if self._busy:
            return False
        bus = QDBusConnection.sessionBus()
        if not bus.isConnected():
            return False

        token = "collant" + uuid.uuid4().hex[:10]
        sender = bus.baseService().lstrip(":").replace(".", "_")
        self._path = f"{PORTAL_PATH}/request/{sender}/{token}"

        # on s'abonne AVANT l'appel, sinon on peut rater la réponse
        ok = bus.connect(
            PORTAL, self._path, "org.freedesktop.portal.Request", "Response",
            self, SLOT("_on_response(uint,QVariantMap)"),
        )
        if not ok:
            return False

        msg = QDBusMessage.createMethodCall(
            PORTAL, PORTAL_PATH, "org.freedesktop.portal.Screenshot", "Screenshot"
        )
        msg.setArguments(["", {"handle_token": token, "interactive": interactive}])
        reply = bus.call(msg)
        if reply.type() == QDBusMessage.ErrorMessage:
            self._disconnect()
            return False
        self._busy = True
        return True

    def _disconnect(self):
        if self._path:
            QDBusConnection.sessionBus().disconnect(
                PORTAL, self._path, "org.freedesktop.portal.Request", "Response",
                self, SLOT("_on_response(uint,QVariantMap)"),
            )
        self._path = None

    @Slot("uint", "QVariantMap")
    def _on_response(self, code, results):
        self._busy = False
        self._disconnect()
        uri = results.get("uri", "") if code == 0 else ""
        path = unquote(urlparse(uri).path) if uri.startswith("file://") else ""
        self.finished.emit(path)
