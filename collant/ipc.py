"""Une seule instance : les appels suivants envoient juste la commande à celle qui tourne."""

import os

from PySide6.QtNetwork import QLocalServer, QLocalSocket

# COLLANT_INSTANCE permet de lancer une instance séparée (tests, dev)
SERVER_NAME = f"collant-{os.getuid()}" + (f"-{os.environ['COLLANT_INSTANCE']}" if os.environ.get("COLLANT_INSTANCE") else "")


def send(command):
    sock = QLocalSocket()
    sock.connectToServer(SERVER_NAME)
    if not sock.waitForConnected(400):
        return False
    sock.write(command.encode() + b"\n")
    sock.flush()
    sock.waitForBytesWritten(400)
    sock.disconnectFromServer()
    return True


def listen(on_command, parent=None):
    probe = QLocalSocket()
    probe.connectToServer(SERVER_NAME)
    if probe.waitForConnected(200):
        # une instance vivante répond : on ne lui vole surtout pas son socket
        probe.disconnectFromServer()
        raise RuntimeError("Collant tourne déjà")
    QLocalServer.removeServer(SERVER_NAME)  # socket orphelin d'un crash précédent
    server = QLocalServer(parent)
    server.setSocketOptions(QLocalServer.UserAccessOption)
    server.listen(SERVER_NAME)

    def on_conn():
        while server.hasPendingConnections():
            sock = server.nextPendingConnection()

            def read(s=sock):
                for line in bytes(s.readAll()).decode(errors="ignore").split():
                    on_command(line.strip())

            sock.readyRead.connect(read)
            sock.disconnected.connect(sock.deleteLater)
            if sock.bytesAvailable():
                read()  # les données sont parfois déjà là avant qu'on branche readyRead

    server.newConnection.connect(on_conn)
    return server
