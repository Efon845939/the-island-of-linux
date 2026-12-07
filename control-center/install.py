#!/usr/bin/python3
"""Register the native application for this user, preserving any previous launcher."""
from datetime import datetime
import os
from pathlib import Path
import shutil
import tempfile

base=Path(__file__).resolve().parent
app=str(base/'app.py')
for source,replacement in [('\\','\\\\'),('"','\\"'),('`','\\`'),('$','\\$'),('%','%%')]:
    app=app.replace(source,replacement)
folder=Path.home()/'.local/share/applications'
folder.mkdir(parents=True,exist_ok=True)
for name in ('org.efon.ControlCenter.desktop','org.efon.MediaCenter.desktop'):
    content=(base/name).read_text().replace('@APP@',app)
    target=folder/name
    if target.exists():
        backup=base.parent/('launcher-backup-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+name)
        shutil.copy2(target,backup);print('Backup:',backup)
    fd,temporary=tempfile.mkstemp(dir=folder,prefix='.island-center-')
    try:
        with os.fdopen(fd,'w') as output:output.write(content)
        os.chmod(temporary,0o644)
        os.replace(temporary,target)
    finally:
        if os.path.exists(temporary):os.unlink(temporary)
    print('Registered:',target)
