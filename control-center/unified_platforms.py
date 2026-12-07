"""Shared streaming platform registry and 0600 unified library store."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import quote_plus, urlsplit

PLATFORMS: tuple[dict, ...] = (
    {
        'id': 'platform-netflix',
        'key': 'netflix',
        'name': 'Netflix',
        'accent': '#e50914',
        'homeUrl': 'https://www.netflix.com/browse',
        'searchTemplate': 'https://www.netflix.com/search?q={query}',
        'hosts': ('netflix.com', 'www.netflix.com'),
        'tmdbTokens': ('netflix',),
        'loggedInPaths': ('/browse', '/title/', '/watch/', '/search', '/latest'),
        'loggedOutPaths': ('/login', '/signup', '/tr/login', '/en/login'),
    },
    {
        'id': 'platform-disney',
        'key': 'disney',
        'name': 'Disney+',
        'accent': '#1c64f2',
        'homeUrl': 'https://www.disneyplus.com/home',
        'searchTemplate': 'https://www.disneyplus.com/search',
        'hosts': ('disneyplus.com', 'www.disneyplus.com'),
        'tmdbTokens': ('disney',),
        'loggedInPaths': ('/home', '/browse', '/video/', '/series/', '/movies/', '/play/', '/search'),
        'loggedOutPaths': ('/login', '/identity/'),
    },
    {
        'id': 'platform-prime',
        'key': 'prime',
        'name': 'Prime Video',
        'accent': '#00a8e1',
        'homeUrl': 'https://www.primevideo.com/',
        'searchTemplate': 'https://www.primevideo.com/search/ref=atv_nb_sr?phrase={query}',
        'hosts': ('primevideo.com', 'www.primevideo.com', 'amazon.com', 'www.amazon.com', 'amazon.com.tr', 'www.amazon.com.tr'),
        'tmdbTokens': ('amazon prime', 'prime video'),
        'loggedInPaths': ('/storefront', '/detail/', '/watch/', '/search/', '/region/', '/gp/video/'),
        'loggedOutPaths': ('/ap/signin', '/ap/register'),
    },
    {
        'id': 'source-tabii',
        'key': 'tabii',
        'name': 'tabii',
        'accent': '#00d48a',
        'homeUrl': 'https://www.tabii.com/tr',
        'searchTemplate': 'https://www.tabii.com/tr/search?q={query}',
        'hosts': ('tabii.com', 'www.tabii.com'),
        'tmdbTokens': ('tabii',),
        'loggedInPaths': ('/tr/watch/', '/tr/title/', '/tr/browse', '/tr/my-list', '/watch/'),
        'loggedOutPaths': ('/login', '/auth', '/giris'),
    },
    {
        'id': 'platform-tvplus',
        'key': 'tvplus',
        'name': 'TV+',
        'accent': '#f5b400',
        'homeUrl': 'https://www.tvplus.com.tr/',
        'searchTemplate': 'https://www.tvplus.com.tr/arama?q={query}',
        'hosts': ('tvplus.com.tr', 'www.tvplus.com.tr'),
        'tmdbTokens': ('tv+', 'turkcell tv'),
        'loggedInPaths': ('/film/', '/dizi/', '/canli-tv', '/watch', '/arama'),
        'loggedOutPaths': ('/giris', '/login'),
    },
    {
        'id': 'platform-ssport',
        'key': 'ssport',
        'name': 'S Sport Plus',
        'accent': '#f97316',
        'homeUrl': 'https://www.ssportplus.com/',
        'searchTemplate': 'https://www.ssportplus.com/',
        'hosts': ('ssportplus.com', 'www.ssportplus.com', 'app.ssportplus.com'),
        'tmdbTokens': ('s sport',),
        'loggedInPaths': ('/yayin', '/canli', '/icerik', '/match', '/video'),
        'loggedOutPaths': ('/login', '/giris', '/uyelik'),
    },
)

BY_ID: dict[str, dict] = {row['id']: row for row in PLATFORMS}
BY_KEY: dict[str, dict] = {row['key']: row for row in PLATFORMS}

_TITLE_SUFFIXES = (
    ' - Netflix',
    ' | Netflix',
    ' — Netflix',
    ' | Disney+',
    ' - Disney+',
    ' - Prime Video',
    ' | Prime Video',
    ' - Amazon Prime Video',
    ' | tabii',
    ' - tabii',
    ' | TV+',
    ' - TV+',
    ' | S Sport Plus',
    ' - S Sport Plus',
)


def platform_for_id(identifier: str) -> dict | None:
    return BY_ID.get(str(identifier or '').strip()) or BY_KEY.get(str(identifier or '').strip())


def platform_for_url(url: str) -> dict | None:
    try:
        host = (urlsplit(str(url or '')).hostname or '').casefold()
    except ValueError:
        return None
    if not host:
        return None
    for row in PLATFORMS:
        if any(host == candidate or host.endswith('.' + candidate) for candidate in row['hosts']):
            return row
    return None


def infer_login_state(platform_id: str, url: str) -> bool | None:
    row = platform_for_id(platform_id) or platform_for_url(url)
    if not row:
        return None
    try:
        path = (urlsplit(str(url or '')).path or '/').casefold()
    except ValueError:
        return None
    if any(token in path for token in row['loggedOutPaths']):
        return False
    if any(token in path for token in row['loggedInPaths']):
        return True
    return None


def launch_url_for_title(platform_id: str, title: str) -> str:
    row = platform_for_id(platform_id)
    if not row:
        return ''
    query = quote_plus(str(title or '').strip()[:120])
    template = row['searchTemplate']
    if '{query}' in template:
        return template.format(query=query) if query else row['homeUrl']
    return template


def match_tmdb_provider(provider_name: str) -> dict | None:
    folded = str(provider_name or '').casefold().strip()
    if not folded:
        return None
    for row in PLATFORMS:
        if any(tok in folded for tok in row['tmdbTokens']):
            return row
    return None


def clean_platform_title(raw_title: str, platform_name: str = '') -> str:
    text = re.sub(r'\s+', ' ', str(raw_title or '')).strip()
    for suffix in _TITLE_SUFFIXES:
        if text.casefold().endswith(suffix.casefold()):
            text = text[: -len(suffix)].strip()
            break
    if platform_name and text.casefold().endswith((' - ' + platform_name).casefold()):
        text = text[: -(len(platform_name) + 3)].strip()
    for prefix in ('Watch ', 'İzle: ', 'Izle: '):
        if text.startswith(prefix) and len(text) > len(prefix) + 2:
            text = text[len(prefix) :].strip()
    return text[:180]


def sanitize_http_url(url: str) -> str:
    value = str(url or '').strip()
    try:
        parts = urlsplit(value)
    except ValueError:
        return ''
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        return ''
    if parts.username or parts.password:
        return ''
    if parts.scheme == 'http' and parts.hostname not in ('127.0.0.1', 'localhost', '::1'):
        return ''
    return value[:800]


def normalize_url_key(url: str) -> str:
    parts = urlsplit(url)
    path = parts.path.rstrip('/') or '/'
    return f'{parts.scheme}://{parts.netloc.casefold()}{path}'


def infer_category(url: str, title: str, kind_hint: str = '') -> str:
    low_url = str(url or '').casefold()
    low_kind = str(kind_hint or '').casefold()
    if any(tok in low_url for tok in ('/series', '/dizi', '/show', '/episode', '/season')) or 'dizi' in low_kind or 'series' in low_kind:
        return 'series'
    if any(tok in low_url for tok in ('/canli', '/sport', '/yayin', '/match')):
        return 'movies'
    if any(tok in low_url for tok in ('/doc', '/belgesel')):
        return 'documentary'
    if re.search(r'(?i)\b(?:S\d{1,2}E\d{1,2}|Sezon|Season|Bölüm)\b', title or ''):
        return 'series'
    return 'movies'


def sanitize_platform_entry(platform_id: str, raw: dict) -> dict | None:
    if not isinstance(raw, dict):
        return None
    url = sanitize_http_url(raw.get('url', ''))
    if not url:
        return None
    plat = platform_for_id(platform_id) or platform_for_url(url)
    if not plat:
        return None
    raw_title = str(raw.get('name') or raw.get('title') or '').strip()
    title = clean_platform_title(raw_title, plat['name'])
    if len(title) < 2 or title.casefold() in {'netflix', 'disney+', 'prime video', 'tabii', 'tv+', 's sport plus', 'home', 'browse', 'ana sayfa', 'giriş yap', 'login'}:
        return None
    cover = sanitize_http_url(raw.get('cover', ''))
    category = infer_category(url, title, str(raw.get('category', '')))
    stable_key = normalize_url_key(url)
    digest = hashlib.sha256(stable_key.encode('utf-8')).hexdigest()[:12]
    return {
        'id': 'plat-' + plat['key'] + '-' + digest,
        'urlKey': stable_key,
        'source': 'platform_item',
        'platformId': plat['id'],
        'platformKey': plat['key'],
        'platformName': plat['name'],
        'platformAccent': plat['accent'],
        'category': category,
        'kind': 'Dizi' if category == 'series' else 'Film',
        'name': title,
        'artist': plat['name'],
        'album': '',
        'genre': plat['name'],
        'summary': str(raw.get('summary') or f"{plat['name']} hesabından ortak kütüphaneye eklendi.")[:400],
        'language': '',
        'cover': cover,
        'url': url,
        'duration': 0,
        'size': 0,
        'playable': False,
    }


def _atomic_write_0600(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.unified-')
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(payload)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_unified_state(path: Path) -> tuple[list[str], list[dict]]:
    if not path.is_file() or path.is_symlink():
        return [], []
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            return [], []
    except (OSError, ValueError, TypeError):
        return [], []
    connected = [str(pid) for pid in (data.get('connected') or []) if platform_for_id(str(pid))]
    items: list[dict] = []
    seen_urls: set[str] = set()
    for raw in (data.get('items') or [])[:500]:
        if not isinstance(raw, dict):
            continue
        item = sanitize_platform_entry(str(raw.get('platformId') or ''), raw)
        if item and item['urlKey'] not in seen_urls:
            seen_urls.add(item['urlKey'])
            items.append(item)
    return list(dict.fromkeys(connected)), items


def save_unified_state(path: Path, connected: list[str], items: list[dict]) -> None:
    clean_connected = list(dict.fromkeys(str(pid) for pid in connected if platform_for_id(str(pid))))
    clean_items = []
    for item in items[:500]:
        if isinstance(item, dict) and item.get('url'):
            clean_items.append(
                {
                    'platformId': item.get('platformId', ''),
                    'name': item.get('name', ''),
                    'url': item.get('url', ''),
                    'cover': item.get('cover', ''),
                    'category': item.get('category', 'movies'),
                    'summary': item.get('summary', ''),
                }
            )
    payload = json.dumps({'version': 1, 'connected': clean_connected, 'items': clean_items}, ensure_ascii=False).encode('utf-8')
    _atomic_write_0600(path, payload)


def catalog_platform_keys(item: dict) -> list[str]:
    """Extract normalized platform keys present on a TMDB catalog entry."""
    keys: list[str] = []
    for p in item.get('providers') or []:
        matched = match_tmdb_provider(p.get('name', '')) if isinstance(p, dict) else None
        if matched and matched['key'] not in keys:
            keys.append(matched['key'])
    for k in item.get('platformKeys') or []:
        if k in BY_KEY and k not in keys:
            keys.append(k)
    return keys


def build_launch_options(item: dict, connected_ids: list[str]) -> list[dict]:
    """Return direct WebEngine launch actions for platform_item and catalog entries."""
    source = item.get('source', '')
    if source == 'platform_item':
        plat = platform_for_id(item.get('platformId', ''))
        if not plat:
            return []
        return [
            {
                'platformId': plat['id'],
                'key': plat['key'],
                'name': plat['name'],
                'label': f"{plat['name']} içinde aç",
                'accent': plat['accent'],
                'url': item.get('url', plat['homeUrl']),
                'connected': plat['id'] in connected_ids,
            }
        ]
    if source != 'catalog':
        return []
    keys = catalog_platform_keys(item)
    if not keys and item.get('providerStatus') != 'checked':
        # Before per-item providers are resolved, offer connected platforms as quick search targets.
        keys = [plat['key'] for pid in connected_ids if (plat := platform_for_id(pid))]
    options: list[dict] = []
    for key in keys[:4]:
        plat = BY_KEY.get(key)
        if not plat:
            continue
        options.append(
            {
                'platformId': plat['id'],
                'key': plat['key'],
                'name': plat['name'],
                'label': f"{plat['name']}'te ara",
                'accent': plat['accent'],
                'url': launch_url_for_title(plat['id'], item.get('name', '')),
                'connected': plat['id'] in connected_ids,
            }
        )
    options.sort(key=lambda opt: (not opt['connected'], opt['name']))
    return options


def entry_matches_source_filter(item: dict, source_filter: str) -> bool:
    """Filter unified library entries consistently across local, Jellyfin, platform, and TMDB items."""
    key = str(source_filter or '').strip()
    if not key:
        return True
    source = item.get('source', '')
    if key == 'subscriptions':
        return source in ('platform_item', 'catalog')
    if key in ('local', 'jellyfin'):
        return source == key
    if key in BY_KEY:
        if source == 'platform_item':
            return item.get('platformKey') == key
        if source == 'catalog':
            return key in catalog_platform_keys(item)
    return True

