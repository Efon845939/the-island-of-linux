"""Single user-local window; repeated launches activate the existing process."""
from __future__ import annotations
import json
import os
from pathlib import Path
from PySide6.QtCore import QLockFile, QObject, QStandardPaths, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class AppInstance(QObject):
    activate = Signal(int)
    activateDetach = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.name = f'efon-island-control-center-{os.getuid()}'
        runtime = Path(QStandardPaths.writableLocation(QStandardPaths.RuntimeLocation))
        self.lock = QLockFile(str(runtime / 'efon-island-control-center.lock'))
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        self.server.newConnection.connect(self._connected)

    def start(self, page: int, detach: bool = False) -> bool:
        if not self.lock.tryLock(0):
            client = QLocalSocket(self)
            client.connectToServer(self.name)
            if client.waitForConnected(1000):
                payload: dict[str, object] = {'page': page}
                if detach:
                    payload['detach'] = True
                client.write((json.dumps(payload) + '\n').encode())
                client.waitForBytesWritten(500)
                client.disconnectFromServer()
            return False
        # The lock proves there is no live owner before removing an abandoned socket.
        QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):
            self.lock.unlock()
            raise RuntimeError('Kontrol merkezi başlatılamadı: ' + self.server.errorString())
        return True

    def _connected(self) -> None:
        while self.server.hasPendingConnections():
            client = self.server.nextPendingConnection()
            buffer = bytearray()

            def read(client=client, buffer=buffer) -> None:
                buffer.extend(bytes(client.readAll()))
                if len(buffer) > 512:
                    client.abort()
                    return
                if b'\n' not in buffer:
                    return
                try:
                    message = json.loads(bytes(buffer).split(b'\n', 1)[0])
                    raw_page = int(message.get('page', -1))
                    page = raw_page if -1 <= raw_page <= 6 else -1
                    self.activate.emit(page)
                    if bool(message.get('detach', False)):
                        self.activateDetach.emit(page)
                except (ValueError, TypeError, AttributeError):
                    pass
                client.disconnectFromServer()

            client.readyRead.connect(read)
            client.disconnected.connect(client.deleteLater)
            if client.bytesAvailable():
                read()

    def stop(self) -> None:
        self.server.close()
        self.lock.unlock()
