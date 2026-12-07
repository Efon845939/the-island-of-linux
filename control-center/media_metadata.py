"""Local metadata and sidecar reader; no online lookup or media file modifications."""
from functools import lru_cache
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import gi
gi.require_version('Gst','1.0');gi.require_version('GstPbutils','1.0')
from gi.repository import Gst, GstPbutils
Gst.init(None)

def classification(path: Path) -> str:
    text=str(path.parent).casefold()
    if any(x in text for x in ('podcast','podkast')):return 'podcast'
    if any(x in text for x in ('documentar','belgesel')):return 'documentary'
    if any(x in text for x in ('lesson','course','ders','eğitim','egitim')):return 'education'
    return 'series' if re.search(r'(?i)\bS\d{1,2}E\d{1,3}\b',path.stem) else 'movies'

@lru_cache(maxsize=6000)
def metadata(path_text: str, mtime: int, size: int) -> dict:
    path=Path(path_text)
    result={'artist':'','album':'','genre':'','duration':0,'summary':'','language':'','cover':''}
    nfo=path.with_suffix('.nfo')
    if nfo.is_file() and not nfo.is_symlink() and nfo.stat().st_size<1000000:
        try:
            root=ET.fromstring(nfo.read_bytes())
            for field,tag in [('title','title'),('summary','plot'),('genre','genre'),('artist','artist'),('album','album'),('language','language')]:
                text=root.findtext(tag,'').strip()
                if text:result[field]=text[:4000]
        except (ET.ParseError,OSError):pass
    try:
        info=GstPbutils.Discoverer.new(Gst.SECOND*2).discover_uri(path.as_uri())
        duration=info.get_duration()
        if duration!=Gst.CLOCK_TIME_NONE:result['duration']=round(duration/Gst.MSECOND)
        tags=info.get_tags()
        if tags:
            for field,tag in [('title',Gst.TAG_TITLE),('artist',Gst.TAG_ARTIST),('album',Gst.TAG_ALBUM),('genre',Gst.TAG_GENRE),('language',Gst.TAG_LANGUAGE_CODE)]:
                ok,value=tags.get_string(tag)
                if ok and value:result[field]=value[:1000]
    except Exception:pass
    for cover in [path.with_suffix('.jpg'),path.with_suffix('.png'),path.parent/'cover.jpg',path.parent/'folder.jpg',path.parent/'poster.jpg']:
        if cover.is_file() and not cover.is_symlink() and cover.stat().st_size<6000000:
            result['cover']=cover.as_uri();break
    language=result.get('language','')
    result['language']={'en':'İngilizce','eng':'İngilizce','tr':'Türkçe','tur':'Türkçe','de':'Almanca','fr':'Fransızca','und':'','zxx':''}.get(language,language)
    return result
