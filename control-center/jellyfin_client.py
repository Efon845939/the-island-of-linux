"""Jellyfin API client. Passwords stay in memory; optional 0600 session file stores only access token."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlencode, urlsplit

from PySide6.QtCore import QIODevice, QObject, QSaveFile, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest


class JellyfinClient(QObject):
    def __init__(self, library, session_path: Path | None = None) -> None:
        super().__init__(library)
        self.library = library
        library._jellyfin = self
        self.network = QNetworkAccessManager(self)
        self._token = ''
        self._user = ''
        self._username = ''
        self._session_path = session_path
        self.status = 'Bağlı değil'
        self.server_state = 'unknown'  # 'unknown' | 'offline' | 'needs_setup' | 'ready' | 'connected'
        self.busy = False
        self._closed = False
        self._generation = 0
        self._covers = Path.home() / '.cache/efon-control-center/covers'
        self._covers.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.media_dir = Path.home() / '.local/share/efon-control-center/jellyfin/media'
        if self._session_path is not None:
            QTimer.singleShot(50, self._restore_or_probe)

    def _emit_changed(self) -> None:
        if not self._closed:
            self.library.changed.emit()

    def _save_session(self) -> None:
        if self._session_path is None or not self._token or not self._user:
            return
        self._session_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self._session_path.parent, 0o700)
        payload = json.dumps(
            {
                'url': self.library.jellyfinUrl,
                'userId': self._user,
                'username': self._username,
                'token': self._token,
            },
            ensure_ascii=False,
        )
        fd, tmp = tempfile.mkstemp(dir=self._session_path.parent, prefix='.jf-sess-')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                out.write(payload)
            os.chmod(tmp, 0o600)
            os.replace(tmp, self._session_path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _clear_session(self) -> None:
        if self._session_path is not None:
            try:
                self._session_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _restore_or_probe(self) -> None:
        if self._closed:
            return
        if self._session_path is not None and self._session_path.is_file() and not self._session_path.is_symlink():
            try:
                data = json.loads(self._session_path.read_text(encoding='utf-8'))
                url = str(data.get('url') or '').strip()
                uid = str(data.get('userId') or '').strip()
                uname = str(data.get('username') or '').strip()
                tok = str(data.get('token') or '').strip()
                if url and tok and re.fullmatch(r'[a-fA-F0-9-]{8,64}', uid) and self.library.setJellyfinUrl(url):
                    self._token = tok
                    self._user = uid
                    self._username = uname
                    self.server_state = 'connected'
                    self.status = 'Oturum geri yükleniyor…'
                    self._emit_changed()
                    self.refresh()
                    return
            except (OSError, ValueError, TypeError):
                self._clear_session()
        self.probe()

    def headers(self) -> dict[str, str]:
        value = 'MediaBrowser Client="Island", Device="Linux", DeviceId="efon-island", Version="1.0"'
        if self._token:
            value += ', Token="' + self._token + '"'
        return {'Authorization': value}

    def request(
        self,
        path: str,
        callback,
        payload=None,
        raw: bool = False,
        optional: bool = False,
        error_cb=None,
        timeout_ms: int = 10000,
    ) -> None:
        generation = self._generation
        request = QNetworkRequest(QUrl(self.library.jellyfinUrl + path))
        request.setTransferTimeout(timeout_ms)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        for key, value in self.headers().items():
            request.setRawHeader(key.encode(), value.encode())
        if payload is None:
            reply = self.network.get(request)
        else:
            request.setHeader(QNetworkRequest.ContentTypeHeader, 'application/json')
            reply = self.network.post(request, json.dumps(payload).encode())
        reply.readyRead.connect(lambda: reply.abort() if reply.bytesAvailable() > 8000000 else None)

        def finish() -> None:
            try:
                code = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
                if reply.error() != QNetworkReply.NoError or not code or not 200 <= int(code) < 300:
                    raise ValueError(f'HTTP {code or 0}')
                content = bytes(reply.readAll())
                data = content if raw else (json.loads(content) if content.strip() else {})
                if not self._closed and generation == self._generation:
                    callback(data)
            except (ValueError, TypeError) as exc:
                if error_cb is not None and not self._closed and generation == self._generation:
                    error_cb(exc)
                elif not optional and not self._closed and generation == self._generation:
                    self.status = 'Sunucuya erişilemedi veya oturum reddedildi.'
                    self.busy = False
                    self._emit_changed()
            finally:
                reply.deleteLater()

        reply.finished.connect(finish)

    def probe(self) -> None:
        if self._closed or self._token:
            if self._token:
                self.server_state = 'connected'
                self._emit_changed()
            return
        if not self.library.jellyfinUrl:
            self.server_state = 'offline'
            self._emit_changed()
            return

        def ok(data) -> None:
            if self._token:
                self.server_state = 'connected'
                self._emit_changed()
                return
            completed = bool(data.get('StartupWizardCompleted', True))
            name = str(data.get('ServerName') or 'Jellyfin')
            if not completed:
                self.server_state = 'needs_setup'
                self.status = 'Sunucu açık · ilk kurulum bekleniyor'
            else:
                self.server_state = 'ready'
                self.status = f'{name} hazır · giriş bekleniyor'
            self._emit_changed()

        def fail(_exc) -> None:
            if not self._token:
                self.server_state = 'offline'
                self.status = 'Yerel Jellyfin sunucusuna ulaşılamadı'
                self._emit_changed()

        self.request('/System/Info/Public', ok, optional=True, error_cb=fail, timeout_ms=2500)

    def start_local_service(self) -> None:
        self.busy = True
        self.status = 'Jellyfin sunucusu başlatılıyor…'
        self._emit_changed()
        try:
            subprocess.Popen(
                ['systemctl', '--user', 'start', 'efon-jellyfin.service'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError:
            self.busy = False
            self.status = 'efon-jellyfin.service başlatılamadı.'
            self._emit_changed()
            return
        QTimer.singleShot(1800, self._finish_service_start)

    def _finish_service_start(self) -> None:
        self.busy = False
        self.probe()

    def quick_setup(self, url: str, username: str, password: str) -> None:
        username = username.strip()
        if not self.library.setJellyfinUrl(url):
            return
        if not username:
            self.status = 'Lütfen bir kullanıcı adı gir.'
            self._emit_changed()
            return
        if not password:
            self.status = 'Lütfen yönetici hesabı için bir parola belirle.'
            self._emit_changed()
            return
        self.busy = True
        self.status = 'Jellyfin yapılandırılıyor…'
        self._emit_changed()

        def step_fail(_exc) -> None:
            self.busy = False
            self.status = 'İlk kurulum tamamlanamadı. Web panelini deneyebilirsin.'
            self.probe()

        def step4_complete(_data) -> None:
            self.server_state = 'ready'
            self.login(url, username, password, ensure_media_lib=True)

        def step3_remote(_data) -> None:
            self.request(
                '/Startup/Complete',
                step4_complete,
                payload={},
                optional=True,
                error_cb=step_fail,
            )

        def step2_user(_data) -> None:
            self.request(
                '/Startup/RemoteAccess',
                step3_remote,
                payload={'EnableRemoteAccess': True, 'EnableAutomaticPortMapping': False},
                optional=True,
                error_cb=step_fail,
            )

        def step1_cfg(_data) -> None:
            self.request(
                '/Startup/User',
                step2_user,
                payload={'Name': username, 'Password': password},
                optional=True,
                error_cb=step_fail,
            )

        self.request(
            '/Startup/Configuration',
            step1_cfg,
            payload={
                'ServerName': 'Island Jellyfin',
                'UICulture': 'en-US',
                'MetadataCountryCode': 'TR',
                'PreferredMetadataLanguage': 'tr',
            },
            optional=True,
            error_cb=step_fail,
        )

    def _ensure_default_media_library(self) -> None:
        self.media_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

        def checked(data) -> None:
            folders = data if isinstance(data, list) else []
            has_media = any(
                '/media' in [str(loc) for loc in (f.get('Locations') or [])]
                for f in folders
                if isinstance(f, dict)
            )
            if has_media:
                return
            query = urlencode(
                {
                    'name': 'Medya',
                    'collectionType': 'movies',
                    'paths': '/media',
                    'refreshLibrary': 'true',
                }
            )
            self.request(
                '/Library/VirtualFolders?' + query,
                lambda _res: QTimer.singleShot(900, self.refresh),
                payload={'LibraryOptions': {'EnableRealtimeMonitor': True}},
                optional=True,
            )

        self.request('/Library/VirtualFolders', checked, optional=True)

    def login(self, url: str, username: str, password: str, ensure_media_lib: bool = False) -> None:
        if not self.library.setJellyfinUrl(url) or not username:
            return
        self.logout(probe_after=False)
        self.busy = True
        self._username = username.strip()
        self.status = 'Bağlanıyor…'
        self._emit_changed()

        def authenticated(data) -> None:
            self._token = data.get('AccessToken', '')
            self._user = data.get('User', {}).get('Id', '')
            if not self._token or not self._user:
                self.status = 'Oturum açılamadı.'
                self.busy = False
                self._emit_changed()
                return
            self.server_state = 'connected'
            self._save_session()
            if ensure_media_lib:
                self._ensure_default_media_library()
            self.refresh()

        self.request('/Users/AuthenticateByName', authenticated, {'Username': self._username, 'Pw': password})

    def logout(self, probe_after: bool = True) -> None:
        if self._token:
            self.request('/Sessions/Logout', lambda data: None, payload={}, optional=True)
        self._generation += 1
        self._token = ''
        self._user = ''
        self.library._remote = []
        self.busy = False
        self.server_state = 'ready'
        self.status = 'Bağlı değil'
        self._clear_session()
        self._emit_changed()
        if probe_after:
            self.probe()

    def refresh(self) -> None:
        if not self._token:
            self.probe()
            return
        self.busy = True
        self.library._remote = []
        self._load(0)

    def scan_library(self) -> None:
        if not self._token:
            self.probe()
            return
        self.busy = True
        self.status = 'Jellyfin kütüphanesi taranıyor…'
        self._emit_changed()
        self.request('/Library/Refresh', lambda _d: QTimer.singleShot(1400, self.refresh), payload={}, optional=True)

    def open_media_dir(self) -> None:
        self.media_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.media_dir)))

    def _load(self, start: int) -> None:
        query = urlencode(
            {
                'userId': self._user,
                'recursive': 'true',
                'includeItemTypes': 'Movie,Episode,Audio,Video',
                'fields': 'Overview,Genres,MediaSources',
                'limit': 200,
                'startIndex': start,
            }
        )

        def received(data) -> None:
            for raw in data.get('Items', []):
                identifier = raw.get('Id', '')
                if not re.fullmatch('[a-fA-F0-9-]{8,64}', identifier):
                    continue
                kind = raw.get('Type', 'Video')
                cover = self._covers / (identifier + '.jpg')
                series_name = str(raw.get('SeriesName') or '')
                season_num = raw.get('ParentIndexNumber')
                ep_num = raw.get('IndexNumber')
                ep_tag = ''
                if kind == 'Episode' and (series_name or season_num is not None or ep_num is not None):
                    se = f'S{int(season_num):02d}' if isinstance(season_num, int) else ''
                    ep = f'E{int(ep_num):02d}' if isinstance(ep_num, int) else ''
                    ep_tag = ' · '.join(x for x in (series_name, se + ep) if x)
                self.library._remote.append(
                    {
                        'id': 'jf-' + identifier,
                        'remoteId': identifier,
                        'source': 'jellyfin',
                        'name': raw.get('Name', 'İsimsiz'),
                        'kind': kind,
                        'category': {'Audio': 'music', 'Episode': 'series'}.get(kind, 'movies'),
                        'artist': ep_tag or ', '.join(raw.get('Artists', [])),
                        'album': raw.get('Album', ''),
                        'genre': ', '.join(raw.get('Genres', [])),
                        'summary': raw.get('Overview', ''),
                        'duration': int(raw.get('RunTimeTicks', 0) / 10000),
                        'size': 0,
                        'season': season_num,
                        'episode': ep_num,
                        'series': series_name,
                        'language': '',
                        'cover': cover.as_uri() if cover.exists() else '',
                        'resume': int(raw.get('UserData', {}).get('PlaybackPositionTicks', 0) / 10000),
                        'playable': True,
                        'url': self.library.jellyfinUrl + '/web/index.html#!/details?id=' + identifier,
                    }
                )
            total = data.get('TotalRecordCount', 0)
            self._emit_changed()
            if start + 200 < min(total, 2000):
                self._load(start + 200)
            else:
                self.busy = False
                self.server_state = 'connected'
                self.status = str(len(self.library._remote)) + ' içerik · bağlı'
                self._emit_changed()

        def failed(_exc) -> None:
            # Expired / invalid saved token: clear cleanly and fall back to login state.
            self._token = ''
            self._user = ''
            self.library._remote = []
            self.busy = False
            self._clear_session()
            self.status = 'Oturum süresi doldu veya sunucu erişilemez.'
            self.probe()

        self.request('/Items?' + query, received, error_cb=failed)

    def cover(self, identifier: str) -> None:
        item = self.library.entry(identifier)
        if not item or item['source'] != 'jellyfin' or item.get('cover'):
            return

        def received(data: bytes) -> None:
            file = self._covers / (item['remoteId'] + '.jpg')
            output = QSaveFile(str(file))
            if output.open(QIODevice.WriteOnly):
                output.write(data)
                output.commit()
                file.chmod(0o600)
                item['cover'] = file.as_uri()
                self._emit_changed()

        self.request(
            '/Items/' + item['remoteId'] + '/Images/Primary?maxWidth=320&quality=85',
            received,
            raw=True,
            optional=True,
        )

    def stream(self, item: dict) -> tuple[str, dict[str, str]]:
        prefix = '/Audio/' if item['kind'] == 'Audio' else '/Videos/'
        return self.library.jellyfinUrl + prefix + item['remoteId'] + '/stream?static=true', self.headers()

    def play(self, item: dict) -> None:
        if not self.library._proxy:
            self.status = 'Yerel oynatma köprüsü hazır değil.'
            self._emit_changed()
            return
        url = self.library._proxy.stream_url(item['id'])
        self.library._source_ids[url] = item['id']
        position = self.library._positions.get(item['id'], {}).get('position', item.get('resume', 0))
        self.library.playRequested.emit(QUrl(url), item['name'], int(position))
        self.cover(item['id'])

    def stop(self) -> None:
        self._closed = True
        self._token = ''
        self.network.clearAccessCache()
