"""Previewed, non-overwriting moves with a reversible transaction journal."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
from urllib.parse import urlsplit,unquote

def clean(text):return re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',str(text)).strip(' .')[:110] or 'İsimsiz'
def build_plan(entries,roots):
    plans=[];by_size={};digests={}
    for entry in entries:
        path=Path(unquote(urlsplit(entry['url']).path))
        if path.is_symlink() or not path.is_file() or 'Island Library' in path.parts:continue
        candidates=[Path(root) for root in roots if path.is_relative_to(Path(root))]
        if not candidates:continue
        root=max(candidates,key=lambda x:len(str(x)));category=entry.get('category','movies')
        folder=root/'Island Library'/clean(category)
        if category=='music':folder=folder/clean(entry.get('artist') or 'Sanatçı bilinmiyor')/clean(entry.get('album') or 'Albüm bilinmiyor')
        target=folder/(clean(entry['name'])+path.suffix.lower());stat=path.stat()
        operations=[{'old':str(path),'new':str(target),'copy':False}]
        for side in path.parent.glob(path.stem+'.*'):
            if side==path or side.is_symlink() or side.suffix.lower() not in ['.srt','.vtt','.ass','.nfo','.jpg','.png']:continue
            if side.is_file():operations.append({'old':str(side),'new':str(target.with_name(target.stem+side.name[len(path.stem):])),'copy':False})
        cover=entry.get('cover','')
        if cover.startswith('file:'):
            cp=Path(unquote(urlsplit(cover).path))
            if cp.is_file() and not cp.is_symlink() and any(cp.is_relative_to(Path(r)) for r in roots) and not any(x['old']==str(cp) for x in operations):
                operations.append({'old':str(cp),'new':str(target.with_suffix(cp.suffix)),'copy':True})
        plans.append({'id':entry['id'],'name':entry['name'],'old':str(path),'new':str(target),'size':stat.st_size,'mtime':stat.st_mtime_ns,'operations':operations,'duplicate':''})
        by_size.setdefault(stat.st_size,[]).append(plans[-1])
    for size,group in by_size.items():
        if len(group)<2 or size>512*1024*1024:continue
        for item in group[:100]:
            digest=hashlib.sha256()
            with open(item['old'],'rb') as source:
                while block:=source.read(1024*1024):digest.update(block)
            key=digest.hexdigest()
            if key in digests:item['duplicate']=digests[key]
            else:digests[key]=item['old']
    return plans[:500]

def apply_plan(plan,journal):
    operations=[];targets=set()
    for item in plan:
        source=Path(item['old'])
        if not source.is_file() or source.is_symlink() or (source.stat().st_size,source.stat().st_mtime_ns)!=(item['size'],item['mtime']):raise ValueError('Önizlemeden sonra dosya değişti; yeniden önizle.')
        for operation in item['operations']:
            old,new=Path(operation['old']),Path(operation['new'])
            if not old.is_file() or old.is_symlink() or new.exists() or str(new) in targets:raise ValueError('Dosya çakışması var; hiçbir dosya taşınmadı.')
            targets.add(str(new));operations.append(operation)
    # Persist the full rollback intent BEFORE the first mutation; recoverable after interruption.
    state={'created':time.time(),'operations':[],'complete':False}
    def persist():
        temporary=journal.with_suffix('.tmp');temporary.write_text(json.dumps(state));os.chmod(temporary,0o600);os.replace(temporary,journal)
    journal.parent.mkdir(parents=True,exist_ok=True);persist()
    try:
        for op in operations:
            new=Path(op['new']);new.parent.mkdir(parents=True,exist_ok=True)
            # Hard-link creation is exclusive and cannot overwrite a racing destination.
            original=Path(op['old']).stat()
            state['pending']=dict(op,size=original.st_size,mtime=original.st_mtime_ns,inode=original.st_ino,device=original.st_dev);persist()
            if op['copy']:
                descriptor=os.open(new,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(descriptor,'wb') as destination:
                    created=os.fstat(destination.fileno());state['pending']['inode']=created.st_ino;state['pending']['device']=created.st_dev;persist()
                    with open(op['old'],'rb') as source:shutil.copyfileobj(source,destination)
                    destination.flush();os.fsync(destination.fileno())
                shutil.copystat(op['old'],new,follow_symlinks=False)
            else:
                os.link(op['old'],new,follow_symlinks=False);os.unlink(op['old'])
            state['operations'].append(dict(op,size=new.stat().st_size,mtime=new.stat().st_mtime_ns));state['pending']=None;persist()
        state['complete']=True;persist()
    except Exception:
        undo_plan(journal);raise
    return len(plan)

def undo_plan(journal):
    state=json.loads(journal.read_text())
    pending=state.get('pending')
    if pending:
        target=Path(pending['new'])
        if target.exists() and target.stat().st_ino==pending['inode'] and target.stat().st_dev==pending['device']:
            if not Path(pending['old']).exists() and not pending['copy']:os.link(target,pending['old'])
            target.unlink()
        state['pending']=None
    for op in reversed(state['operations']):
        old,new=Path(op['old']),Path(op['new'])
        if not new.is_file() or new.is_symlink() or (new.stat().st_size,new.stat().st_mtime_ns)!=(op['size'],op['mtime']):raise ValueError('Düzenlenen dosya değişmiş; üzerine yazılmadı.')
        if not op['copy'] and old.exists():raise ValueError('Eski konum dolu; üzerine yazılmadı.')
    for op in reversed(state['operations']):
        if not op['copy']:os.link(op['new'],op['old'],follow_symlinks=False)
        os.unlink(op['new'])
    state['operations']=[];state['complete']=False;journal.write_text(json.dumps(state))
