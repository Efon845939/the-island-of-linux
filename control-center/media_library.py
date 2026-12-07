"""User-selected local media library. Scanning never executes or modifies media files."""
from __future__ import annotations
import json
import os
import threading
import time
import hashlib
import random
import re
from pathlib import Path
from urllib.parse import urlsplit
from PySide6.QtCore import QObject, Property, QSettings, QUrl, Signal, Slot, QFileSystemWatcher, QTimer
from PySide6.QtGui import QDesktopServices
from media_metadata import metadata, classification
from unified_platforms import (
    BY_KEY,
    PLATFORMS,
    build_launch_options,
    entry_matches_source_filter,
    infer_login_state,
    launch_url_for_title,
    load_unified_state,
    platform_for_id,
    platform_for_url,
    sanitize_platform_entry,
    save_unified_state,
)

AUDIO = frozenset({'.mp3','.flac','.ogg','.m4a','.wav','.opus','.aac','.aiff'})
VIDEO = frozenset({'.mp4','.mkv','.webm','.mov','.avi','.m4v','.ogv','.mpeg','.mpg'})

def scan_media(roots: list[str], cancel: threading.Event, limit: int = 5000) -> dict:
    items: list[dict] = []
    seen: set[str] = set()
    errors: list[str] = []
    truncated = False
    def on_error(error: OSError) -> None:
        if len(errors) < 5: errors.append(str(error.filename or 'Klasör okunamadı'))
    for folder in roots:
        if not Path(folder).is_dir():
            errors.append(folder); continue
        for directory, dirs, files in os.walk(folder, followlinks=False, onerror=on_error):
            if cancel.is_set(): return {'cancelled': True}
            dirs[:] = sorted(d for d in dirs if not d.startswith('.') and not Path(directory,d).is_symlink())
            for name in sorted(files):
                if cancel.is_set(): return {'cancelled': True}
                path = Path(directory,name)
                if name.startswith('.') or path.suffix.lower() not in AUDIO | VIDEO or path.is_symlink(): continue
                try:
                    canonical = str(path.resolve(strict=True))
                    if canonical in seen or not path.is_file(): continue
                    size = path.stat().st_size
                except OSError: continue
                seen.add(canonical)
                if len(items) >= limit:
                    truncated = True; break
                details=metadata(canonical,path.stat().st_mtime_ns,size) if len(items)<200 else {}
                items.append({**details,'id':hashlib.sha256(canonical.encode()).hexdigest()[:24], 'source':'local','category':'music' if path.suffix.lower() in AUDIO else classification(path),'name':details.get('title',path.stem),'fileName':name,'folder':str(path.parent),
                              'url':QUrl.fromLocalFile(canonical).toString(),
                              'kind':'Müzik' if path.suffix.lower() in AUDIO else 'Video', 'size':size})
            if truncated: break
        if truncated: break
    items.sort(key=lambda x: x['name'].casefold())
    return {'items':items,'unreadable':errors[:5],'truncated':truncated}

class MediaLibrary(QObject):
    serviceRequested = Signal(QUrl, str)
    changed = Signal()
    controlRequested = Signal(str,float)
    organizationReady = Signal(object)
    raiseRequested = Signal()
    subtitleChanged = Signal()
    playRequested = Signal(QUrl, str, int)
    scanFinished = Signal(int, object)
    def __init__(self, settings: QSettings | None = None, autoscan: bool = True) -> None:
        super().__init__()
        self._isolated = settings is not None
        self.settings = settings if settings is not None else QSettings('Efon','IslandControlCenter')
        roots = self.settings.value('media/roots', [])
        self._roots: list[str] = [str(x) for x in roots] if isinstance(roots,list) else [roots] if isinstance(roots,str) and roots else []
        self._url = str(self.settings.value('media/jellyfinUrl','http://localhost:8096'))
        try: self._positions: dict = json.loads(str(self.settings.value('media/positions','{}')))
        except (ValueError,TypeError): self._positions = {}
        if not isinstance(self._positions,dict): self._positions = {}
        self._items: list[dict] = []; self._query = ''; self._status = ''; self._busy = False
        self._source_ids = {}
        self.init_features()
        self._generation = 0; self._cancel = threading.Event()
        self.scanFinished.connect(self._deliver)
        self._watcher=QFileSystemWatcher(self)
        self._scan_delay=QTimer(self);self._scan_delay.setSingleShot(True);self._scan_delay.setInterval(800)
        self._scan_delay.timeout.connect(self.rescan)
        self._watcher.directoryChanged.connect(lambda _path:self._scan_delay.start())
        self._periodic=QTimer(self);self._periodic.setInterval(120000)
        self._periodic.timeout.connect(lambda:self.rescan() if self._roots and not self._busy else None);self._periodic.start()
        if autoscan: self.rescan()
    @Property('QVariantList', notify=changed)
    def items(self) -> list[dict]:
        return self.filtered_entries()
    @Property('QStringList', notify=changed)
    def roots(self) -> list[str]: return self._roots
    @Property(bool, notify=changed)
    def busy(self) -> bool: return self._busy
    @Property(str, notify=changed)
    def status(self) -> str: return self._status
    @Property(str, notify=changed)
    def jellyfinUrl(self) -> str: return self._url
    @Property(str, notify=changed)
    def query(self) -> str: return self._query
    @query.setter
    def query(self, value: str) -> None:
        if self._query != value:
            self._query = value
            if self._catalog and self._category in ('all','catalog','movies','series'):self._catalog.search(value)
            self.changed.emit()
    @Slot(QUrl)
    def addFolder(self, url: QUrl) -> None:
        if not url.isLocalFile(): return
        path = Path(url.toLocalFile()).resolve()
        if not path.is_dir(): self._status='Klasör artık erişilebilir değil.'; self.changed.emit(); return
        if str(path) not in self._roots:
            self._roots.append(str(path)); self.settings.setValue('media/roots',self._roots)
        self.rescan()
    @Slot(str)
    def removeFolder(self, path: str) -> None:
        self._roots = [p for p in self._roots if p != path]
        self.settings.setValue('media/roots',self._roots); self.rescan()
    @Slot()
    def rescan(self) -> None:
        self._cancel.set(); self._cancel = threading.Event(); self._generation += 1
        generation, cancel, roots = self._generation,self._cancel,list(self._roots)
        self._busy=True;self._status='Klasörler okunuyor…';self.changed.emit()
        def worker() -> None:
            result=scan_media(roots,cancel)
            if not cancel.is_set(): self.scanFinished.emit(generation,result)
        threading.Thread(target=worker,daemon=True,name='island-media-index').start()
    @Slot(int, object)
    def _deliver(self, generation: int, result: dict) -> None:
        if generation != self._generation or result.get('cancelled'): return
        self._items=result['items'];self._busy=False
        directories=set(self._roots)
        directories.update(str(Path(QUrl(item['url']).toLocalFile()).parent) for item in self._items)
        desired=set(sorted(p for p in directories if Path(p).is_dir())[:512]);current=set(self._watcher.directories())
        if current-desired:self._watcher.removePaths(list(current-desired))
        if desired-current:self._watcher.addPaths(list(desired-current))
        self._status=f"{len(self._items)} dosya" if self._roots else 'Video ve müzik klasörünü ekleyerek başla.'
        if result['truncated']: self._status+=' · İlk 5000 dosya gösteriliyor.'
        if result['unreadable']: self._status+=' · Bazı klasörler okunamadı.'
        self.changed.emit()
    def _local_path(self, url: QUrl) -> Path | None:
        if not url.isLocalFile(): return None
        try: path=Path(url.toLocalFile()).resolve(strict=True)
        except OSError: return None
        if path.suffix.lower() not in AUDIO | VIDEO or not path.is_file(): return None
        return path if any(path.is_relative_to(Path(root)) for root in self._roots) else None
    @Slot(QUrl)
    def play(self, url: QUrl) -> None:
        path=self._local_path(url)
        if path is None: self._status='Dosya bulunamadı veya kütüphaneden kaldırıldı.';self.changed.emit();return
        saved=self._positions.get(str(path),{})
        position=max(0,int(saved.get('position',0))) if isinstance(saved,dict) else 0
        self.playRequested.emit(QUrl.fromLocalFile(str(path)),path.stem,position)
    @Slot(QUrl, float, float)
    def remember(self, url: QUrl, position: float, duration: float) -> None:
        path=self._local_path(url)
        remote_id=self._source_ids.get(url.toString(),'')
        item=self.entry(remote_id) if remote_id else None
        if item and item['source']=='local':
            path=self._local_path(QUrl(item['url']));remote_id=''
        if (path is None and not remote_id) or position < 0: return
        # Unknown duration/failed playback must not overwrite a real saved position with zero.
        if duration <= 0: return
        pos = 0 if position >= duration-1500 else int(position)
        self._positions[remote_id if remote_id else str(path)]={'position':pos,'updated':time.time()}
        self._positions=dict(sorted(self._positions.items(),key=lambda x:x[1].get('updated',0),reverse=True)[:500])
        self.settings.setValue('media/positions',json.dumps(self._positions)); self.settings.sync()
    @Slot(str, result=bool)
    def setJellyfinUrl(self, text: str) -> bool:
        value=text.strip()
        try: parts=urlsplit(value); port=parts.port
        except ValueError: parts=None
        if parts is None or parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
            self._status='Sunucu adresini http:// veya https:// ile gir; parola ve anahtar ekleme.';self.changed.emit();return False
        self._url=value.rstrip('/');self.settings.setValue('media/jellyfinUrl',self._url);self.changed.emit();return True
    @Slot()
    def openJellyfin(self) -> None:
        if self.setJellyfinUrl(self._url):
            if not QDesktopServices.openUrl(QUrl(self._url)):
                self._status='Tarayıcı açılamadı.';self.changed.emit()
    def stop(self) -> None:
        if self._catalog:self._catalog.stop()
        self._scan_delay.stop();self._periodic.stop()
        paths=self._watcher.directories()
        if paths:self._watcher.removePaths(paths)
        self._cancel.set(); self.settings.sync()
        state_path=Path(self.settings.fileName())
        if state_path.exists():state_path.chmod(0o600)

    def init_features(self) -> None:
        try:state=json.loads(str(self.settings.value('media/collections','{}')))
        except (ValueError,TypeError):state={}
        self._collections=state if isinstance(state,dict) else {}
        for key,default in [('favorites',[]),('history',[]),('playlists',{}),('categories',{})]:
            if not isinstance(self._collections.get(key),type(default)):self._collections[key]=default
        self._category='all';self._shuffle=False;self._queue=[];self._current='';self._native_current=''
        self._providers=json.loads(Path(__file__).with_name('sources.json').read_text())
        self._remote=[];self._jellyfin=None;self._proxy=None;self._catalog=None;self._catalog_rows=[]
        self._mpris=None;self._subtitle_cues=[];self._subtitle='';self._playback={}
        self._organization=[];self._organization_status='';self._organization_busy=False
        self._journal=Path.home()/'.local/share/efon-control-center/organization-last.json'
        if self._isolated and self.settings.fileName():
            self._unified_path=Path(self.settings.fileName()).with_name('unified-library.json')
        else:
            self._unified_path=Path.home()/'.local/share/efon-control-center/unified-library.json'
        self._unified_connected,self._unified_items=load_unified_state(self._unified_path)
        self._source_filter=''
        self._platform_discovered:set[str]=set()
        self.organizationReady.connect(self._organization_ready)
    def save_features(self) -> None:
        self.settings.setValue('media/collections',json.dumps(self._collections));self.settings.sync();self.changed.emit()
    def _save_unified(self) -> None:
        save_unified_state(self._unified_path,self._unified_connected,self._unified_items)
    def all_entries(self) -> list[dict]:
        cached=self._catalog.cached_entries() if self._catalog else []
        return list({row['id']:row for row in self._items+self._remote+self._unified_items+self._providers+cached+self._catalog_rows}.values())
    def entry(self, identifier: str) -> dict | None:
        return next((item for item in self.all_entries() if item['id']==identifier),None)
    @Property(str, notify=changed)
    def category(self):return self._category
    @category.setter
    def category(self,value):
        self._category=str(value)
        if self._catalog and self._category in ('all','catalog','movies','series') and self._catalog._query!=self._query:self._catalog.search(self._query)
        if self._category=='jellyfin' and self._jellyfin and not self._jellyfin._token:
            self._jellyfin.probe()
        self.changed.emit()
    @Property(bool, notify=changed)
    def shuffle(self):return self._shuffle
    @shuffle.setter
    def shuffle(self,value):self._shuffle=bool(value);self.changed.emit()
    @Property('QStringList', notify=changed)
    def playlistNames(self):return sorted(self._collections['playlists'])
    @Property('QVariantMap', notify=changed)
    def current(self):return self.entry(self._current) or {}
    def filtered_entries(self) -> list[dict]:
        favorites=self._collections['favorites'];category=self._category
        rows=self.all_entries()
        if category=='all':rows=[x for x in rows if x['source'] in ['local','jellyfin','platform_item','catalog'] and entry_matches_source_filter(x,self._source_filter)]
        elif category=='catalog':rows=[x for x in rows if x['source']=='catalog']
        elif category=='favorites':rows=[x for x in rows if x['id'] in favorites]
        elif category=='history':
            recent={x['id']:x['at'] for x in self._collections['history'] if isinstance(x,dict) and 'id' in x}
            rows=sorted([x for x in rows if x['id'] in recent],key=lambda x:recent[x['id']],reverse=True)
        elif category.startswith('playlist:'):rows=[self.entry(k) for k in self._collections['playlists'].get(category[9:],[])];rows=[x for x in rows if x]
        elif category=='discovery':rows=[x for x in rows if x['source']=='discovery']
        elif category=='jellyfin':rows=self._remote
        else:rows=[x for x in rows if self._collections['categories'].get(x['id'],x.get('category'))==category]
        query=self._query.casefold().strip()
        active_ids={row['id'] for row in self._catalog_rows}
        result=[]
        for item in rows:
            catalogue=item.get('source')=='catalog'
            remote_search=catalogue and self._catalog and self._catalog.connected and category in ('all','catalog','movies','series')
            if remote_search and (item['id'] not in active_ids or self._catalog.published_query!=self._query.strip()[:200]):continue
            searchable=' '.join(str(item.get(k,'')) for k in ['name','kind','artist','album','genre','language','summary','year','platformName']).casefold()
            if remote_search or query in searchable:
                result.append(dict(item,favorite=item['id'] in favorites,launchOptions=build_launch_options(item,self._unified_connected)))
        return result
    @Slot(str)
    def toggleFavorite(self,identifier):
        if not self.entry(identifier):return
        favorites=self._collections['favorites']
        if identifier in favorites:favorites.remove(identifier)
        else:favorites.append(identifier)
        self.save_features()
    @Slot(str)
    def createPlaylist(self,name):
        name=str(name).strip()[:70]
        if name and name not in self._collections['playlists']:
            self._collections['playlists'][name]=[];self.save_features()
    @Slot(str,str)
    def addToPlaylist(self,name,identifier):
        items=self._collections['playlists'].get(name)
        if items is not None and self.entry(identifier) and identifier not in items:items.append(identifier);self.save_features()
    @Slot(str,str)
    def removeFromPlaylist(self,name,identifier):
        items=self._collections['playlists'].get(name,[])
        if identifier in items:items.remove(identifier);self.save_features()
    @Slot(str,str)
    def setCategory(self,identifier,category):
        if self.entry(identifier) and category in ['movies','series','music','podcast','documentary','education']:
            self._collections['categories'][identifier]=category;self.save_features()
    @Slot(str)
    def playId(self,identifier):
        item=self.entry(identifier)
        if not item:return
        if item['source'] in ['discovery','platform','catalog']:self.serviceRequested.emit(QUrl(item['url']),item['name']);return
        if item['source']=='platform_item':
            history=self._collections['history'];history[:]=[x for x in history if x.get('id')!=identifier]
            history.insert(0,{'id':identifier,'at':time.time()});del history[200:];self.save_features()
            self.serviceRequested.emit(QUrl(item['url']),item.get('platformName') or item['name']);return
        self._queue=[x['id'] for x in self.filtered_entries() if x.get('playable',True) and x['source'] not in ['discovery','platform','platform_item']]
        self._current=identifier;self._native_current=identifier
        history=self._collections['history'];history[:]=[x for x in history if x.get('id')!=identifier]
        history.insert(0,{'id':identifier,'at':time.time()});del history[200:];self.save_features()
        if item['source']=='jellyfin':
            if self._jellyfin:self._jellyfin.play(item)
        elif item['source']=='radio':
            if self._proxy:
                url=self._proxy.stream_url(identifier);self._source_ids[url]=identifier;self.playRequested.emit(QUrl(url),item['name'],0)
        else:self.play(QUrl(item['url']))
    @Slot(int)
    def advance(self,direction):
        available=[x for x in self._queue if self.entry(x)]
        if not available:return
        if self._shuffle and len(available)>1:identifier=random.choice([x for x in available if x!=self._current])
        else:
            index=available.index(self._current) if self._current in available else -1
            index+=1 if direction>0 else -1
            if index<0 or index>=len(available):self.controlRequested.emit('stop',0);return
            identifier=available[index]
        queue=list(available);self.playId(identifier);self._queue=queue
    @Slot()
    def openWeb(self):
        self.raiseRequested.emit()  # Compatibility with old callers; never opens a browser UI.

    @Property(str,notify=changed)
    def catalogStatus(self):return self._catalog.status if self._catalog else 'TMDB bağlantısı henüz kurulmadı.'
    @Property(bool,notify=changed)
    def catalogBusy(self):return bool(self._catalog and self._catalog.busy)
    @Property(bool,notify=changed)
    def catalogConnected(self):return bool(self._catalog and self._catalog.connected)
    @Property(bool,notify=changed)
    def catalogHasMore(self):return bool(self._catalog and self._catalog.has_more)
    @Property(bool,notify=changed)
    def catalogRemembered(self):return bool(self._catalog and self._catalog.remembered)
    @Property('QVariantList',notify=changed)
    def catalogProviders(self):return [dict(row,selected=row['id'] in self._catalog.selected) for row in self._catalog.providers] if self._catalog else []
    @Slot(str)
    @Slot(str,bool)
    def connectCatalog(self,token,remember=False):
        if self._catalog:self._catalog.connect(token,remember=bool(remember))
    @Slot()
    def disconnectCatalog(self):
        if self._catalog:self._catalog.disconnect()
    @Slot(int,bool)
    def selectCatalogProvider(self,identifier,enabled):
        if self._catalog:self._catalog.select(identifier,enabled)
    @Slot()
    def refreshCatalog(self):
        if self._catalog:self._catalog.reload()
    @Slot()
    def loadMoreCatalog(self):
        if self._catalog:self._catalog.load_more()

    @Property(str,notify=changed)
    def sourceFilter(self):return self._source_filter
    @sourceFilter.setter
    def sourceFilter(self,value):
        value=str(value or '').strip()
        if self._source_filter==value:return
        self._source_filter=value
        if self._catalog and self._catalog.connected and not self._catalog._query and value in BY_KEY and value not in self._platform_discovered:
            self._platform_discovered.add(value)
            self._catalog.discover_platform(value)
        self.changed.emit()

    @Property('QVariantList',notify=changed)
    def platformAccounts(self):
        counts:dict[str,int]={}
        for item in self._unified_items:
            pid=item.get('platformId','')
            counts[pid]=counts.get(pid,0)+1
        return [
            {
                'id':p['id'],
                'key':p['key'],
                'name':p['name'],
                'accent':p['accent'],
                'url':p['homeUrl'],
                'connected':p['id'] in self._unified_connected,
                'savedCount':counts.get(p['id'],0),
            }
            for p in PLATFORMS
        ]

    @Property(int,notify=changed)
    def connectedPlatformCount(self):return len(self._unified_connected)

    @Slot(str,result=bool)
    def isPlatformConnected(self,platform_id):
        plat=platform_for_id(platform_id)
        return bool(plat and plat['id'] in self._unified_connected)

    @Slot(str,result=str)
    def platformIdForUrl(self,url):
        plat=platform_for_url(url)
        return plat['id'] if plat else ''

    @Slot(str,bool)
    def setPlatformConnected(self,platform_id,connected):
        plat=platform_for_id(platform_id)
        if not plat:return
        pid=plat['id']
        changed=False
        if connected and pid not in self._unified_connected:
            self._unified_connected.append(pid);changed=True
        elif not connected and pid in self._unified_connected:
            self._unified_connected=[x for x in self._unified_connected if x!=pid];changed=True
        if changed:
            self._save_unified()
            if self._catalog:self._catalog.sync_connected_platforms()
            self.changed.emit()

    @Slot(str,str)
    def observePlatformUrl(self,platform_id,url):
        plat=platform_for_id(platform_id) or platform_for_url(url)
        if not plat:return
        inferred=infer_login_state(plat['id'],url)
        if inferred is not None:
            self.setPlatformConnected(plat['id'],inferred)

    def _upsert_platform_items(self,platform_id,raw_rows) -> int:
        plat=platform_for_id(platform_id)
        if not plat:return 0
        by_url={row.get('urlKey',''):row for row in self._unified_items}
        added_or_updated=0
        for raw in raw_rows[:80]:
            item=sanitize_platform_entry(plat['id'],raw)
            if not item:continue
            existing=by_url.get(item['urlKey'])
            if existing:
                changed_fields=False
                if item['cover'] and not existing.get('cover'):
                    existing['cover']=item['cover'];changed_fields=True
                if len(item['name'])>len(existing.get('name','')) and item['name']!=existing.get('name'):
                    existing['name']=item['name'];changed_fields=True
                if changed_fields:added_or_updated+=1
            else:
                self._unified_items.insert(0,item)
                by_url[item['urlKey']]=item
                added_or_updated+=1
        del self._unified_items[500:]
        if plat['id'] not in self._unified_connected:
            self._unified_connected.append(plat['id'])
            if self._catalog:self._catalog.sync_connected_platforms()
        self._save_unified()
        self.changed.emit()
        return added_or_updated

    @Slot(str,str,str,result=bool)
    @Slot(str,str,str,str,result=bool)
    def addPlatformEntry(self,platform_id,url,title,cover=''):
        plat=platform_for_id(platform_id) or platform_for_url(url)
        pid=plat['id'] if plat else platform_id
        return self._upsert_platform_items(pid,[{'url':url,'name':title,'cover':cover}])>0

    @Slot(str,'QVariantList',result=int)
    def importPlatformEntries(self,platform_id,rows):
        if not isinstance(rows,list):return 0
        return self._upsert_platform_items(platform_id,rows)

    @Slot(str,result=bool)
    def removePlatformEntry(self,identifier):
        before=len(self._unified_items)
        self._unified_items=[x for x in self._unified_items if x.get('id')!=identifier]
        if len(self._unified_items)<before:
            self._save_unified();self.changed.emit();return True
        return False

    @Slot(str)
    @Slot(str,str)
    def launchOnPlatform(self,platform_id,title=''):
        plat=platform_for_id(platform_id)
        if not plat:return
        url=launch_url_for_title(plat['id'],title) if title else plat['homeUrl']
        self.serviceRequested.emit(QUrl(url),plat['name'])

    @Property(str, notify=changed)
    def jellyfinStatus(self):return self._jellyfin.status if self._jellyfin else 'Bağlı değil'
    @Property(bool, notify=changed)
    def jellyfinBusy(self):return bool(self._jellyfin and self._jellyfin.busy)
    @Property(bool, notify=changed)
    def jellyfinConnected(self):return bool(self._jellyfin and self._jellyfin._token)
    @Property(str, notify=changed)
    def jellyfinServerState(self):return self._jellyfin.server_state if self._jellyfin else 'unknown'
    @Property(str, notify=changed)
    def jellyfinUsername(self):return self._jellyfin._username if self._jellyfin else ''
    @Property(str, notify=changed)
    def jellyfinMediaDir(self):return str(self._jellyfin.media_dir) if self._jellyfin else ''
    @Slot()
    def probeJellyfin(self):
        if self._jellyfin:self._jellyfin.probe()
    @Slot(str,str,str)
    def quickSetupJellyfin(self,url,username,password):
        if self._jellyfin:self._jellyfin.quick_setup(url,username,password)
    @Slot()
    def scanJellyfinLibrary(self):
        if self._jellyfin:self._jellyfin.scan_library()
    @Slot()
    def startLocalJellyfinService(self):
        if self._jellyfin:self._jellyfin.start_local_service()
    @Slot()
    def openJellyfinMediaFolder(self):
        if self._jellyfin:self._jellyfin.open_media_dir()
    @Slot(str,str,str)
    def loginJellyfin(self,url,username,password):
        if self._jellyfin:self._jellyfin.login(url,username,password)
    @Slot()
    def logoutJellyfin(self):
        if self._jellyfin:self._jellyfin.logout()
    @Slot()
    def refreshJellyfin(self):
        if self._jellyfin:self._jellyfin.refresh()
    @Slot(str)
    def fetchCover(self,identifier):
        if self._jellyfin:self._jellyfin.cover(identifier)
        if self._catalog:self._catalog.details(identifier)

    @Property('QVariantList', notify=changed)
    def organization(self):return self._organization
    @Property(str, notify=changed)
    def organizationStatus(self):return self._organization_status
    @Property(bool, notify=changed)
    def organizationBusy(self):return self._organization_busy
    @Slot()
    def previewOrganization(self):
        if self._organization_busy:return
        self._organization_busy=True;self._organization_status='Dosyalar ve aynı içerikler inceleniyor…';self.changed.emit()
        rows=[dict(x,category=self._collections['categories'].get(x['id'],x['category'])) for x in self._items];roots=list(self._roots)
        def work():
            try:
                from organizer import build_plan
                result={'plan':build_plan(rows,roots)}
            except Exception:result={'error':'Önizleme oluşturulamadı.'}
            try:self.organizationReady.emit(result)
            except RuntimeError:pass
        threading.Thread(target=work,daemon=True).start()
    @Slot(object)
    def _organization_ready(self,result):
        self._organization=result.get('plan',[]);self._organization_busy=False
        self._organization_status=result.get('error',str(len(self._organization))+' dosya önerisi · henüz taşınmadı.');self.changed.emit()
    @Slot()
    def applyOrganization(self):
        if not self._organization or self._organization_busy:return
        try:
            from organizer import apply_plan
            if self._journal.exists():
                old=json.loads(self._journal.read_text())
                if old.get('operations'):raise ValueError('Önce son düzenlemeyi geri al; geri alma kaydı korunuyor.')
            count=apply_plan(self._organization,self._journal)
            self._remap_files([(x['old'],x['new']) for x in self._organization])
            self._organization_status=str(count)+' dosya düzenlendi. Son işlemi geri alabilirsin.';self._organization=[];self.rescan()
        except Exception as error:self._organization_status=str(error)
        self.changed.emit()
    @Slot()
    def undoOrganization(self):
        try:
            from organizer import undo_plan
            changes=json.loads(self._journal.read_text()).get('operations',[])
            undo_plan(self._journal);self._remap_files([(x['new'],x['old']) for x in changes if not x['copy']]);self._organization_status='Düzenleme geri alındı.';self.rescan()
        except Exception as error:self._organization_status=str(error)
        self.changed.emit()

    @Property(str, notify=subtitleChanged)
    def subtitleText(self):return self._subtitle
    @Slot(QUrl)
    def loadSubtitle(self,url):
        if not url.isLocalFile():return
        path=Path(url.toLocalFile())
        if path.suffix.lower() not in ['.srt','.vtt'] or not path.is_file() or path.stat().st_size>2000000:return
        text=path.read_text(encoding='utf-8-sig',errors='replace');cues=[]
        pattern=r'(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{3})[^\n]*\n(.*?)(?=\n\s*\n|\Z)'
        for match in re.finditer(pattern,text,re.S):
            v=match.groups();start=(int(v[0])*3600+int(v[1])*60+int(v[2]))*1000+int(v[3]);end=(int(v[4])*3600+int(v[5])*60+int(v[6]))*1000+int(v[7])
            cues.append((start,end,re.sub('<[^>]*>','',v[8]).strip()))
        self._subtitle_cues=sorted(cues);self._subtitle='';self.changed.emit()
    @Slot(float,float,str,float)
    def reportPlayback(self,position,duration,state,volume):
        text=next((text for start,end,text in self._subtitle_cues if start<=position<=end),'')
        if text!=self._subtitle:self._subtitle=text;self.subtitleChanged.emit()
        self._playback={'position':position,'duration':duration,'state':state,'volume':volume}
        if self._mpris:self._mpris.update(position,duration,state,volume)

    @Property('QVariantList', notify=changed)
    def platforms(self):return [x for x in self._providers if x['source']=='platform']
    @Slot(str)
    def openPlatform(self,identifier):
        item=self.entry(identifier)
        if item and item['source'] in ('platform','discovery'):self.serviceRequested.emit(QUrl(item['url']),item['name'])
        elif (plat:=platform_for_id(identifier)):self.serviceRequested.emit(QUrl(plat['homeUrl']),plat['name'])

    def _remap_files(self,pairs):
        mapping={hashlib.sha256(old.encode()).hexdigest()[:24]:hashlib.sha256(new.encode()).hexdigest()[:24] for old,new in pairs}
        self._collections['favorites']=[mapping.get(x,x) for x in self._collections['favorites']]
        for name,items in self._collections['playlists'].items():self._collections['playlists'][name]=[mapping.get(x,x) for x in items]
        for row in self._collections['history']:row['id']=mapping.get(row['id'],row['id'])
        self._collections['categories']={mapping.get(k,k):v for k,v in self._collections['categories'].items()}
        for old,new in pairs:
            if old in self._positions:self._positions[new]=self._positions.pop(old)
        self.settings.setValue('media/positions',json.dumps(self._positions));self.save_features()

    @Slot()
    def clearSubtitle(self):
        self._subtitle_cues=[];self._subtitle='';self.subtitleChanged.emit()
