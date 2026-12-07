#!/usr/bin/python3
"""Native control center. Reads use the island's helper and live local psutil telemetry."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys
import threading

from PySide6.QtCore import (
    QMetaObject,
    QObject,
    Property,
    QProcess,
    Qt,
    QTimer,
    QUrl,
    Signal,
    Slot,
    qInstallMessageHandler,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from instance import AppInstance
from jellyfin_client import JellyfinClient
from media_library import MediaLibrary
from process_monitor import ProcessCollector, terminate_targets
from stream_proxy import MediaProxy
from tmdb_catalog import TMDBCatalog

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'com.arvin.dynamicisland/contents/code/linux_tools.py'


class Monitor(QObject):
    changed = Signal()
    processesChanged = Signal()
    _snapshotReady = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._data: dict = {}
        self._errors: dict[str, str] = {}
        self._models: list[str] = []
        self._jobs: dict[str, QProcess] = {}
        self._stopping = False
        self._model_reply = None
        self.network = QNetworkAccessManager(self)

        self._collector = ProcessCollector()
        self._proc_busy = False
        self._proc_ready = False
        self._proc_paused = False
        self._proc_summary: dict = {}
        self._proc_apps: list[dict] = []
        self._proc_bg: list[dict] = []
        self._proc_message = ''
        self._snapshotReady.connect(self._apply_snapshot, Qt.QueuedConnection)

    @Property('QVariantMap', notify=changed)
    def data(self) -> dict:
        return self._data

    @Property(bool, notify=changed)
    def radioBusy(self) -> bool:
        return 'toggle' in self._jobs

    @Property('QStringList', notify=changed)
    def errors(self) -> list[str]:
        return list(self._errors.values())

    @Property('QStringList', notify=changed)
    def models(self) -> list[str]:
        return self._models

    @Property('QVariantMap', notify=processesChanged)
    def processSummary(self) -> dict:
        return self._proc_summary

    @Property('QVariantList', notify=processesChanged)
    def appMemoryList(self) -> list[dict]:
        return self._proc_apps

    @Property('QVariantList', notify=processesChanged)
    def backgroundProcesses(self) -> list[dict]:
        return self._proc_bg

    @Property(bool, notify=processesChanged)
    def processesReady(self) -> bool:
        return self._proc_ready

    @Property(bool, notify=processesChanged)
    def processBusy(self) -> bool:
        return self._proc_busy

    @Property(bool, notify=processesChanged)
    def processesPaused(self) -> bool:
        return self._proc_paused

    @Property(str, notify=processesChanged)
    def processMessage(self) -> str:
        return self._proc_message

    @Slot(object)
    def _apply_snapshot(self, snap: object) -> None:
        self._proc_busy = False
        if self._stopping or not isinstance(snap, dict):
            self.processesChanged.emit()
            return
        if 'error' in snap:
            self._proc_message = str(snap['error'])
            self.processesChanged.emit()
            return
        self._proc_summary = snap.get('summary', {})
        self._proc_apps = snap.get('apps', [])
        self._proc_bg = snap.get('background', [])
        self._proc_ready = True
        self.processesChanged.emit()

    @Slot()
    def refreshProcesses(self) -> None:
        if self._stopping or self._proc_busy:
            return
        self._proc_busy = True
        self.processesChanged.emit()

        def worker() -> None:
            try:
                snap = self._collector.collect()
            except Exception as exc:
                snap = {'error': f'İşlemler okunamadı: {exc}'}
            if not self._stopping:
                self._snapshotReady.emit(snap)

        threading.Thread(target=worker, daemon=True).start()

    @Slot(bool)
    def setProcessesPaused(self, paused: bool) -> None:
        val = bool(paused)
        if self._proc_paused == val:
            return
        self._proc_paused = val
        self.processesChanged.emit()
        if not val:
            self.refreshProcesses()

    @Slot()
    def clearProcessMessage(self) -> None:
        if self._proc_message:
            self._proc_message = ''
            self.processesChanged.emit()

    @Slot(str)
    @Slot(str, bool)
    def terminateProcess(self, identifier: str, force: bool = False) -> None:
        try:
            res = terminate_targets([identifier], force=bool(force))
            self._proc_message = str(res.get('message', 'İşlem güncellendi.'))
        except Exception as exc:
            self._proc_message = str(exc)
        self.processesChanged.emit()
        QTimer.singleShot(280, self.refreshProcesses)

    @Slot(str)
    @Slot(str, bool)
    def terminateApp(self, app_key: str, force: bool = False) -> None:
        app_entry = next((item for item in self._proc_apps if item.get('key') == app_key), None)
        if not app_entry:
            self._proc_message = 'Uygulama artık çalışmıyor.'
            self.processesChanged.emit()
            return
        targets = list(app_entry.get('targets') or [])
        if not targets:
            self._proc_message = 'Bu uygulama korumalı sistem bileşeni içeriyor.'
            self.processesChanged.emit()
            return
        try:
            res = terminate_targets(targets, force=bool(force))
            title = str(app_entry.get('title', app_key))
            sent = int(res.get('sent', 0))
            self._proc_message = f'{title}: {sent} işleme kapatma sinyali gönderildi.'
        except Exception as exc:
            self._proc_message = str(exc)
        self.processesChanged.emit()
        QTimer.singleShot(350, self.refreshProcesses)

    def request(self, kind: str, operation: str = 'read', identifier: str = '') -> None:
        if self._stopping or kind in self._jobs:
            return
        process = QProcess(self)
        self._jobs[kind] = process
        self.changed.emit()
        timer = QTimer(process)
        timer.setSingleShot(True)
        timer.setInterval(16000)
        timer.timeout.connect(process.kill)

        def finish(code: int, *_args) -> None:
            timer.stop()
            if self._stopping:
                self._jobs.pop(kind, None)
                process.deleteLater()
                return
            try:
                result = json.loads(bytes(process.readAllStandardOutput()))
                if not isinstance(result, dict):
                    raise ValueError('Geçersiz yanıt')
                if code or 'error' in result:
                    raise ValueError(result.get('error', 'Veri okunamadı.'))
                if operation == 'read':
                    self._data[kind] = result
                self._errors.pop(kind, None)
            except (ValueError, TypeError):
                self._errors[kind] = kind + ': veri alınamadı; son ölçüm korunuyor.'
            self._jobs.pop(kind, None)
            process.deleteLater()
            self.changed.emit()
            if operation != 'read':
                QTimer.singleShot(0, self.refresh)

        process.finished.connect(finish)
        process.errorOccurred.connect(lambda error: finish(-1) if error == QProcess.FailedToStart else None)
        process.setProgram('/usr/bin/python3')
        process.setArguments([str(HELPER), '-'])
        request = json.dumps({'kind': kind, 'operation': operation, 'id': identifier}).encode()

        def started() -> None:
            process.write(request)
            process.closeWriteChannel()
            timer.start()

        process.started.connect(started)
        process.start()

    @Slot()
    def refresh(self) -> None:
        for kind in ('powerstate', 'toggles'):
            self.request(kind)

    @Slot(str, bool)
    def toggleRadio(self, target: str, enabled: bool) -> None:
        if target not in ('wifi', 'bluetooth'):
            return
        self.request('toggle', 'set', json.dumps({'target': target, 'state': 'on' if enabled else 'off'}))

    @Slot()
    def refreshModels(self) -> None:
        if self._stopping or self._model_reply is not None:
            return
        reply = self.network.get(QNetworkRequest(QUrl('http://127.0.0.1:11434/api/tags')))
        self._model_reply = reply
        timeout = QTimer(reply)
        timeout.setSingleShot(True)
        timeout.timeout.connect(reply.abort)
        timeout.start(3000)

        def received() -> None:
            timeout.stop()
            self._model_reply = None
            if self._stopping:
                reply.deleteLater()
                return
            try:
                document = json.loads(bytes(reply.readAll()))
                self._models = [str(x['name']) for x in document.get('models', [])]
                self._errors.pop('ollama', None)
            except (ValueError, KeyError, TypeError):
                self._errors['ollama'] = 'Yerel Ollama servisine erişilemiyor.'
            reply.deleteLater()
            self.changed.emit()

        reply.finished.connect(received)

    def stop(self) -> None:
        self._stopping = True
        if self._model_reply is not None:
            self._model_reply.abort()
        for process in list(self._jobs.values()):
            process.kill()
            process.waitForFinished(500)


def main() -> int:
    options = argparse.ArgumentParser(description='Island kontrol ve medya merkezi')
    options.add_argument('--media', action='store_true', help='Medya merkezi sayfasını aç')
    options.add_argument('--detach', action='store_true', help='Adadan kopma animasyonuyla aç')
    options.add_argument('--web', action='store_true', help=argparse.SUPPRESS)
    options.add_argument('--smoke', action='store_true', help=argparse.SUPPRESS)
    args = options.parse_args()

    def qt_message(kind, context, message):
        message = re.sub(r'([?&](?:ticket|api_key)=)[^&\s"<>]+', r'\1[hidden]', message)
        sys.stderr.write(message + '\n')

    qInstallMessageHandler(qt_message)
    QQuickStyle.setStyle('Basic')
    from PySide6.QtWebEngineQuick import QtWebEngineQuick

    widevine = Path('/opt/google/chrome/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so')
    flags = os.environ.get('QTWEBENGINE_CHROMIUM_FLAGS', '')
    if widevine.is_file() and '--widevine-path' not in flags:
        os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = flags + ' --widevine-path=' + str(widevine)
    QtWebEngineQuick.initialize()

    app = QGuiApplication(sys.argv)
    app.setApplicationName('Island Control Center')
    media_mode = args.media or args.web
    app.setDesktopFileName('org.efon.MediaCenter' if media_mode else 'org.efon.ControlCenter')
    app.setOrganizationName('Efon')

    instance = AppInstance()
    if not args.smoke and not instance.start(5 if media_mode else -1, detach=args.detach):
        return 0

    monitor = Monitor()
    library = MediaLibrary()
    jellyfin_session = Path.home() / '.local/share/efon-control-center/jellyfin-session.json'
    jellyfin = JellyfinClient(library, session_path=jellyfin_session)
    proxy = MediaProxy(library)
    engine = QQmlApplicationEngine()
    tmdb_token_path = Path.home() / '.local/share/efon-control-center/tmdb-session.json'
    catalog = TMDBCatalog(library, Path.home() / '.local/share/efon-control-center/catalog-cache.json', token_path=tmdb_token_path)
    engine.rootContext().setContextProperty('monitor', monitor)
    engine.rootContext().setContextProperty('library', library)
    for name in ('platform-profile', 'platform-cache'):
        path = Path.home() / '.local/share/efon-control-center' / name
        path.mkdir(parents=True, exist_ok=True, mode=0o700)
        path.chmod(0o700)
        engine.rootContext().setContextProperty('platformStorage' if name == 'platform-profile' else 'platformCache', str(path))

    engine.setInitialProperties({'mediaOnly': media_mode, 'detachEpoch': 1 if args.detach else 0})
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name('Main.qml'))))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    window.mediaOnlyChanged.connect(
        lambda: app.setDesktopFileName('org.efon.MediaCenter' if window.property('mediaOnly') else 'org.efon.ControlCenter')
    )

    def activate(page: int) -> None:
        window.setProperty('mediaOnly', page in (5, 6))
        window.setProperty('page', 5 if page in (5, 6) else max(0, page))
        window.showNormal()
        window.raise_()
        window.requestActivate()

    def activate_detach(page: int) -> None:
        epoch = int(window.property('detachEpoch') or 0) + 1
        window.setProperty('detachEpoch', epoch)
        activate(page)

    instance.activate.connect(activate)
    instance.activateDetach.connect(activate_detach)
    library.raiseRequested.connect(lambda: activate(5))

    mpris = None
    if not args.smoke:
        try:
            from mpris import Mpris

            mpris = Mpris(library, lambda: activate(5), window.close)
            library._mpris = mpris
        except Exception as error:
            print('MPRIS unavailable:', type(error).__name__, file=sys.stderr)

    def shutdown() -> None:
        QMetaObject.invokeMethod(window, 'shutdownMedia', Qt.DirectConnection)
        if mpris:
            mpris.stop()
        jellyfin.stop()
        proxy.stop()
        monitor.stop()
        library.stop()
        instance.stop()

    app.aboutToQuit.connect(shutdown)

    if args.smoke:
        def snapshot() -> None:
            image = window.grabWindow()
            image.save('/tmp/island-control-center-preview.png')
            print(
                json.dumps(
                    {
                        'powerReady': 'powerstate' in monitor.data,
                        'radiosReady': 'toggles' in monitor.data,
                        'processesReady': monitor.processesReady,
                        'appCount': len(monitor.appMemoryList),
                        'bgCount': len(monitor.backgroundProcesses),
                        'errors': monitor.errors,
                    }
                ),
                flush=True,
            )
            window.close()

        QTimer.singleShot(6000, snapshot)

    result = app.exec()
    from shiboken6 import delete

    delete(engine)
    return result


if __name__ == '__main__':
    raise SystemExit(main())
