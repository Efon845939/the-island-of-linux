"""TMDB catalogue with atomic search batches, bounded requests and session-only credentials."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import tempfile
from urllib.parse import urlencode, urlsplit

from PySide6.QtCore import QObject, QIODevice, QSaveFile, QTimer, QUrl
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from unified_platforms import match_tmdb_provider


class TMDBCatalog(QObject):
    API = 'https://api.themoviedb.org/3'
    MAX_BYTES = 4 * 1024 * 1024

    def __init__(self, library, cache_path: Path, base_url: str = API, timeout_ms: int = 10000, token_path: Path | None = None) -> None:
        super().__init__(library)
        if base_url != self.API and urlsplit(base_url).hostname not in ('127.0.0.1', 'localhost', '::1'):
            raise ValueError('Only the official API or a loopback test server is supported.')
        self.library = library
        library._catalog = self
        self.base_url = base_url.rstrip('/')
        self.timeout_ms = timeout_ms
        self.cache_path = Path(cache_path)
        self.token_path = Path(token_path) if token_path is not None else None
        self.network = QNetworkAccessManager(self)
        self.providers: list[dict] = []
        self.selected: list[int] = []
        self.status = 'Abonelik kataloğu için TMDB bağlantısını aç.'
        self.connected = False
        self.remembered = False
        self.loading = False
        self.page = 1
        self.has_more = False
        self._token = ''
        self._generation = 0
        self._jobs = set()
        self._closed = False
        self._query = ''
        self.published_query = ''
        self._cache: dict[str, dict] = {}
        self._read_cache()
        self.library._catalog_rows = list(self._cache.values())
        if self._cache:
            self.status = 'Kayıtlı katalog · güncellemek için TMDB’ye bağlan.'
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.setInterval(450)
        self.delay.timeout.connect(self.reload)
        if self.token_path is not None:
            QTimer.singleShot(80, self._restore_token)

    @property
    def busy(self) -> bool:
        return self.loading or self.delay.isActive()

    def _notify(self) -> None:
        self.library.changed.emit()

    def _cancel(self) -> None:
        self._generation += 1
        for reply in list(self._jobs):
            reply.abort()
        self.loading = False

    def _get(self, path: str, params: dict, validator, callback) -> None:
        generation = self._generation
        request = QNetworkRequest(QUrl(self.base_url + path + '?' + urlencode(params)))
        request.setRawHeader(b'Authorization', ('Bearer ' + self._token).encode())
        request.setRawHeader(b'Accept', b'application/json')
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        request.setTransferTimeout(self.timeout_ms)
        reply = self.network.get(request)
        self._jobs.add(reply)
        raw = bytearray()
        oversized = [False]

        def collect() -> None:
            if not reply.isOpen() or not reply.isReadable():
                return
            if oversized[0]:
                reply.readAll()
                return
            raw.extend(bytes(reply.readAll()))
            if len(raw) > self.MAX_BYTES:
                raw.clear()
                oversized[0] = True
                reply.abort()

        reply.readyRead.connect(collect)

        def finished() -> None:
            self._jobs.discard(reply)
            if self._closed or generation != self._generation:
                reply.deleteLater()
                return
            collect()
            code = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            data = None
            error = ''
            if code in (401, 403):
                self.connected = False
                self._token = ''
                self._clear_token()
                self.delay.stop()
                error = 'TMDB erişimi reddedildi. API Read Access Token değerini kontrol et.'
            elif code == 429:
                error = 'TMDB istek sınırına ulaşıldı; biraz sonra Yenile ile tekrar dene.'
            elif code != 200 or oversized[0]:
                error = 'Katalog alınamadı. Önceki sonuçlar korundu; yeniden deneyebilirsin.'
            else:
                try:
                    parsed = json.loads(raw)
                    if not isinstance(parsed, dict):
                        raise ValueError()
                    data = validator(parsed)
                except (ValueError, TypeError, KeyError, AttributeError):
                    error = 'Katalog yanıtı okunamadı. Önceki sonuçlar korundu.'
            reply.deleteLater()
            callback(data, error)

        reply.finished.connect(finished)

    @staticmethod
    def _results(data: dict) -> list:
        rows = data.get('results')
        if not isinstance(rows, list):
            raise ValueError('Invalid results')
        return rows[:1000]

    def _save_token(self) -> None:
        if self.token_path is None or not self._token:
            return
        self.token_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.token_path.parent, 0o700)
        fd, tmp = tempfile.mkstemp(dir=self.token_path.parent, prefix='.tmdb-tok-')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as out:
                out.write(json.dumps({'token': self._token}))
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.token_path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _clear_token(self) -> None:
        self.remembered = False
        if self.token_path is not None:
            try:
                self.token_path.unlink(missing_ok=True)
            except OSError:
                pass

    def _restore_token(self) -> None:
        if self._closed or self.connected or self.token_path is None:
            return
        if not self.token_path.is_file() or self.token_path.is_symlink():
            return
        try:
            data = json.loads(self.token_path.read_text(encoding='utf-8'))
            tok = str(data.get('token') or '').strip()
            if tok:
                self.connect(tok, remember=True)
        except (OSError, ValueError, TypeError):
            self._clear_token()

    def _preferred_provider_ids(self) -> list[int]:
        connected_ids = set(getattr(self.library, '_unified_connected', []) or [])
        if connected_ids:
            matched = [
                r['id'] for r in self.providers
                if (plat := match_tmdb_provider(r['name'])) and plat['id'] in connected_ids
            ]
            if matched:
                return sorted(set(matched))
        return [r['id'] for r in self.providers if r['name'] in ('Netflix', 'Amazon Prime Video', 'Disney Plus', 'tabii', 'Turkcell TV+')]

    def sync_connected_platforms(self) -> None:
        """Align TMDB provider selection with signed-in streaming accounts when connected."""
        if not self.connected or not self.providers:
            return
        if self.library.settings.value('media/catalogProviders', None) is not None:
            return
        new_ids = self._preferred_provider_ids()
        if new_ids and sorted(new_ids) != sorted(self.selected):
            self.selected = new_ids
            self.reload()

    def connect(self, token: str, remember: bool = False) -> None:
        value = token.strip()
        if not re.fullmatch(r'[A-Za-z0-9._-]{20,4096}', value):
            self.status = 'TMDB API Read Access Token alanındaki değeri buraya gir.'
            self._notify()
            return
        self.delay.stop()
        self._cancel()
        self._token = value
        self.connected = False
        self.remembered = bool(remember and self.token_path is not None)
        self.providers = []
        self.loading = True
        self.status = 'Türkiye için platformlar alınıyor…'
        pending = [2]
        found: dict[int, dict] = {}
        failures: list[str] = []

        def received(rows, error: str) -> None:
            if error:
                failures.append(error)
            else:
                for row in rows:
                    if isinstance(row, dict) and type(row.get('provider_id')) is int and row['provider_id'] > 0 and isinstance(row.get('provider_name'), str):
                        found[row['provider_id']] = {'id': row['provider_id'], 'name': row['provider_name'][:200]}
            pending[0] -= 1
            if pending[0] == 0:
                self.loading = False
                if failures or not found:
                    self.status = failures[0] if failures else 'Bu bölgede platform listesi alınamadı.'
                    self._token = ''
                    self.remembered = False
                else:
                    self.providers = sorted(found.values(), key=lambda row: row['name'].casefold())
                    saved = self.library.settings.value('media/catalogProviders', None)
                    if isinstance(saved, str):
                        saved = [saved]
                    self.selected = [int(v) for v in saved if str(v).isdigit() and int(v) in found] if isinstance(saved, list) else self._preferred_provider_ids()
                    self.connected = True
                    if self.remembered:
                        self._save_token()
                    self.reload()
                self._notify()

        for kind in ('movie', 'tv'):
            self._get('/watch/providers/' + kind, {'watch_region': 'TR', 'language': 'tr-TR'}, self._results, received)
        self._notify()

    def disconnect(self) -> None:
        self.delay.stop()
        self._cancel()
        self._token = ''
        self.connected = False
        self._clear_token()
        self.providers = []
        self.has_more = False
        self.status = 'Bağlantı kapalı · kayıtlı eserler bu bilgisayarda korunuyor.'
        self._notify()

    def select(self, identifier: int, enabled: bool) -> None:
        if identifier not in {row['id'] for row in self.providers}:
            return
        values = set(self.selected)
        values.add(identifier) if enabled else values.discard(identifier)
        self.selected = sorted(values)
        self.library.settings.setValue('media/catalogProviders', [str(v) for v in self.selected])
        self.search(self._query)

    def search(self, query: str) -> None:
        self._query = query.strip()[:200]
        if self.connected:
            self._cancel()
            self.status = 'Katalog aranıyor…'
            self.delay.start()
            self._notify()

    @staticmethod
    def normalize(row: dict, kind: str) -> dict | None:
        identifier = row.get('id')
        if kind not in ('movie', 'tv') or type(identifier) is not int or identifier <= 0:
            return None
        title = row.get('title') if kind == 'movie' else row.get('name')
        if not isinstance(title, str) or not title.strip():
            return None
        poster = row.get('poster_path')
        cover = 'https://image.tmdb.org/t/p/w342' + poster if isinstance(poster, str) and re.fullmatch(r'/[A-Za-z0-9_.-]+', poster) else ''
        date = row.get('release_date') if kind == 'movie' else row.get('first_air_date')
        return {'id': f'tmdb-{kind}-{identifier}', 'workId': f'tmdb:{kind}:{identifier}', 'remoteId': identifier,
                'mediaType': kind, 'source': 'catalog', 'category': 'movies' if kind == 'movie' else 'series',
                'name': title[:500], 'kind': 'Film' if kind == 'movie' else 'Dizi', 'cover': cover,
                'summary': str(row.get('overview') or '')[:8000], 'language': str(row.get('original_language') or '')[:30],
                'year': date[:4] if isinstance(date, str) else '',
                'url': f'https://www.themoviedb.org/{kind}/{identifier}/watch?locale=TR',
                'providers': [], 'platformKeys': [], 'providerStatus': 'unknown', 'playable': False, 'duration': 0, 'artist': '', 'album': '', 'size': 0}

    def reload(self) -> None:
        self._fetch_batch(page=1, append=False)

    def load_more(self) -> None:
        if not self.connected or self.loading or not self.has_more or self.page >= 5:
            return
        self._fetch_batch(page=self.page + 1, append=True)

    def discover_platform(self, platform_key: str) -> None:
        """Fetch & tag TR flatrate titles specifically for one platform into the shared catalog."""
        if not self.connected or self.loading or self._query:
            return
        matching_ids = [
            p['id'] for p in self.providers
            if (plat := match_tmdb_provider(p['name'])) and plat['key'] == platform_key
        ]
        if not matching_ids:
            return
        self.loading = True
        self.status = f'{platform_key.upper()} kataloğu senkronize ediliyor…'
        rows: dict[str, dict] = {}
        pending = [2]
        failures: list[str] = []

        def on_kind(raw_rows, error: str, kind: str) -> None:
            if error:
                failures.append(error)
            else:
                for raw in raw_rows[:20]:
                    item = self.normalize(raw, kind) if isinstance(raw, dict) else None
                    if item:
                        item['platformKeys'] = [platform_key]
                        rows[item['id']] = item
            pending[0] -= 1
            if pending[0] != 0:
                return
            self.loading = False
            if failures and not rows:
                self.status = failures[0]
            else:
                merged = {row['id']: row for row in self.library._catalog_rows}
                for key_id, item in rows.items():
                    old = merged.get(key_id)
                    if old:
                        keys = list(dict.fromkeys(list(old.get('platformKeys') or []) + [platform_key]))
                        old['platformKeys'] = keys
                    else:
                        merged[key_id] = item
                self.library._catalog_rows = list(merged.values())
                self._cache_rows(merged.values())
                self.status = f'{len(merged)} uygun eser · Ortak Kütüphane'
            self._notify()

        for kind in ('movie', 'tv'):
            self._get('/discover/' + kind, {'language': 'tr-TR', 'watch_region': 'TR', 'with_watch_providers': '|'.join(map(str, matching_ids)),
                      'with_watch_monetization_types': 'flatrate', 'include_adult': 'false', 'page': 1}, self._results,
                      lambda data, error, kind=kind: on_kind(data, error, kind))
        self._notify()

    def _fetch_batch(self, page: int, append: bool) -> None:
        if not self.connected:
            return
        self.delay.stop()
        self._cancel()
        query = self._query
        if not self.selected:
            self.library._catalog_rows = []
            self.published_query = query
            self.has_more = False
            self.status = 'Katalog için en az bir platform seç.'
            self._notify()
            return
        self.loading = True
        self.status = 'Türkiye abonelik kataloğu aranıyor…' if query else 'Türkiye abonelik kataloğu alınıyor…'
        rows: dict[str, dict] = {}
        pending = [1 if query else 2]
        failures: list[str] = []
        selected_names = [p['name'] for p in self.providers if p['id'] in self.selected]
        single_keys = list(dict.fromkeys(
            plat['key'] for name in selected_names if (plat := match_tmdb_provider(name))
        ))

        def complete() -> None:
            self.loading = False
            if failures:
                self.status = failures[0]
            else:
                if append:
                    merged = {row['id']: row for row in self.library._catalog_rows}
                    merged.update(rows)
                    self.library._catalog_rows = list(merged.values())
                    self.page = page
                else:
                    self.library._catalog_rows = list(rows.values())
                    self.page = 1
                self.published_query = query
                self.has_more = bool(rows) and self.page < 5
                total = len(self.library._catalog_rows)
                self.status = f'{total} uygun eser · Türkiye · {self.page}. sayfa' if self.page > 1 else f'{total} uygun eser · Türkiye · ilk sayfa'
                self._cache_rows(rows.values())
            self._notify()

        def batch_received(raw_rows, error: str, kind=None) -> None:
            if error:
                failures.append(error)
            else:
                for raw in raw_rows[:20]:
                    item = self.normalize(raw, kind or raw.get('media_type')) if isinstance(raw,dict) else None
                    if item:
                        if not query and len(single_keys) == 1:
                            item['platformKeys'] = list(single_keys)
                        rows[item['id']] = item
            pending[0] -= 1
            if pending[0] != 0:
                return
            if failures or not query or not rows:
                complete()
                return
            queue = list(rows.values())
            rows.clear()
            active = [0]

            def pump() -> None:
                if failures or not self.connected:
                    queue.clear()
                while queue and active[0] < 4:
                    item = queue.pop(0)
                    active[0] += 1
                    def offered(offers, error, item=item) -> None:
                        active[0] -= 1
                        if error:
                            failures.append(error)
                        elif any(p['id'] in self.selected for p in offers):
                            keys = list(dict.fromkeys(
                                plat['key'] for p in offers if (plat := match_tmdb_provider(p['name']))
                            ))
                            item.update(providers=offers, platformKeys=keys, providerStatus='checked')
                            rows[item['id']] = item
                        pump()
                    self._offers(item, offered)
                if not queue and not active[0]:
                    complete()
            pump()

        if query:
            self._get('/search/multi', {'language':'tr-TR','query':query,'include_adult':'false','page':page}, self._results, batch_received)
        else:
            for kind in ('movie','tv'):
                self._get('/discover/'+kind, {'language':'tr-TR','watch_region':'TR','with_watch_providers':'|'.join(map(str,self.selected)),
                          'with_watch_monetization_types':'flatrate','include_adult':'false','page':page}, self._results,
                          lambda data,error,kind=kind:batch_received(data,error,kind))
        self._notify()

    @staticmethod
    def _offer_rows(data: dict) -> list[dict]:
        results = data.get('results')
        if not isinstance(results, dict):
            raise ValueError('Invalid provider result')
        region = results.get('TR', {})
        if not isinstance(region, dict):
            raise ValueError('Invalid region')
        rows = region.get('flatrate', [])
        if not isinstance(rows,list):
            raise ValueError('Invalid offers')
        unique = {}
        for row in rows:
            if not isinstance(row,dict) or type(row.get('provider_id')) is not int or row['provider_id'] <= 0 or not isinstance(row.get('provider_name'),str):
                raise ValueError('Invalid provider')
            unique[row['provider_id']] = {'id':row['provider_id'],'name':row['provider_name'][:200]}
        return list(unique.values())

    def _offers(self, item: dict, callback) -> None:
        self._get(f'/{item["mediaType"]}/{item["remoteId"]}/watch/providers', {}, self._offer_rows, callback)

    def details(self, identifier: str) -> None:
        item = self.library.entry(identifier)
        if not item or item.get('source')!='catalog' or not self.connected or item.get('providerStatus')=='checked':
            return
        def received(offers, error) -> None:
            if error:
                self.status = error
            else:
                keys = list(dict.fromkeys(
                    plat['key'] for p in offers if (plat := match_tmdb_provider(p['name']))
                ))
                item.update(providers=offers, platformKeys=keys, providerStatus='checked')
                self._cache_rows([item])
            self._notify()
        self._offers(item,received)

    def cached_entries(self) -> list[dict]:
        return list(self._cache.values())

    def _read_cache(self) -> None:
        try:
            if not self.cache_path.is_file() or self.cache_path.stat().st_size>self.MAX_BYTES:
                return
            payload=json.loads(self.cache_path.read_text())
            if not isinstance(payload,dict) or not isinstance(payload.get('rows'),list):
                return
            for row in payload['rows'][:500]:
                if not isinstance(row,dict) or not re.fullmatch(r'tmdb-(movie|tv)-[1-9][0-9]*',str(row.get('id',''))):
                    continue
                kind,identifier=row['id'].split('-')[1:]
                clean=self.normalize({'id':int(identifier),'title':row.get('name'),'name':row.get('name'),'overview':row.get('summary'),'original_language':row.get('language')},kind)
                if clean:
                    clean['year']=str(row.get('year',''))[:4]
                    if isinstance(row.get('platformKeys'), list):
                        clean['platformKeys']=[str(k) for k in row['platformKeys'] if isinstance(k, str)][:8]
                    if str(row.get('cover','')).startswith('https://image.tmdb.org/t/p/w342/'):
                        clean['cover']=row['cover']
                    clean['cached']=True
                    self._cache[clean['id']]=clean
        except (OSError,ValueError,TypeError):
            self._cache={}

    def _cache_rows(self, rows) -> None:
        for row in rows:
            self._cache.pop(row['id'],None)
            self._cache[row['id']]={k:v for k,v in row.items() if k!='favorite'}
        self._cache=dict(list(self._cache.items())[-500:])
        payload = json.dumps({'version':1,'rows':list(self._cache.values())},ensure_ascii=False).encode()
        while len(payload)>self.MAX_BYTES and self._cache:
            self._cache.pop(next(iter(self._cache)))
            payload=json.dumps({'version':1,'rows':list(self._cache.values())},ensure_ascii=False).encode()
        try:
            self.cache_path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            output=QSaveFile(str(self.cache_path))
            if output.open(QIODevice.WriteOnly):
                output.write(payload)
                if output.commit():self.cache_path.chmod(0o600)
        except OSError:
            self.status+=' · Katalog önbelleği kaydedilemedi.'

    def stop(self) -> None:
        self._closed=True
        self.delay.stop()
        self._cancel()
        self._token=''
