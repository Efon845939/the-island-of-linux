import os,sys,shutil,subprocess,struct,zlib
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen'); os.environ.setdefault('QT_QUICK_BACKEND','software')
here=Path(__file__).parent; src=Path.home()/'Documents/Codex/2026-11-02/sen/outputs/dynamic-island/com.arvin.dynamicisland/contents'
run=here/'run'; shutil.rmtree(run,ignore_errors=True); run.mkdir()
shutil.copytree(src/'ui',run/'ui',ignore=shutil.ignore_patterns('native')); shutil.copytree(src/'code',run/'code')
shutil.copytree(here/'native_stub',run/'ui/native'); shutil.copy(here/'Harness.qml',run)
if (src/'images').is_dir(): shutil.copytree(src/'images',run/'images')
from PySide6.QtGui import QGuiApplication,QImage,QColor,QPainter,QLinearGradient
from PySide6.QtQml import QQmlEngine,QQmlComponent
from PySide6.QtQuick import QQuickItem
from PySide6.QtCore import QUrl,QEventLoop,QTimer,QMetaObject,Q_ARG,qInstallMessageHandler
msgs=[]
qInstallMessageHandler(lambda k,c,m:msgs.append(m))
app=QGuiApplication([])
img=QImage(640,660,QImage.Format_RGB32); p=QPainter(img); g=QLinearGradient(0,0,0,660); g.setColorAt(0,QColor('#8f8767')); g.setColorAt(.5,QColor('#c2b48a')); g.setColorAt(1,QColor('#4e5a3e')); p.fillRect(img.rect(),g); p.end(); img.save(str(run/'wall.png'))
eng=QQmlEngine(); eng.addImportPath(str(here/'stubs'))
# Chat history (LocalStorage) of the test backend goes into the run folder, never the user's own.
eng.setOfflineStoragePath(str(run/'storage'))
c=QQmlComponent(eng,QUrl.fromLocalFile(str(run/'Harness.qml'))); w=c.create()
if w is None: print('\n'.join(e.toString() for e in c.errors())); print('\n'.join(msgs)); sys.exit(1)
def wait(ms):
    l=QEventLoop(); QTimer.singleShot(ms,l.quit); l.exec()
def call(n,*a): QMetaObject.invokeMethod(w,n,*[Q_ARG('QVariant',x) for x in a])
def shot(name): w.grabWindow().save(str(here/'shots'/(name+'.png')))
def find(item,prop):
    if item.property(prop) is not None: return item
    for ch in item.childItems():
        r=find(ch,prop)
        if r: return r
scene=w.findChild(QQuickItem,'scene')
call('setOpen',True); wait(500)
tabs={-1:'home',1:'notif',2:'mixer',3:'weather',4:'calendar',5:'ai',6:'tools',8:'clip',9:'apps'}
for t,n in tabs.items():
    call('setTab',t); wait(350); shot(n)
call('setTab',-1); wait(300)
home=find(scene,'openMenu')
for nm in ('homeHeader','headerRight','headerLeft','tileRow'):
    it=scene.findChild(QQuickItem,nm); print('home',nm,it and (round(it.width(),1),round(it.height(),1)))
for m in ['wifi','bluetooth','power']:
    home.setProperty('hoveredTile',m)
    QMetaObject.invokeMethod(home,'readMenu',Q_ARG('QVariant',m)); home.setProperty('openMenu',m); wait(350); shot('menu_'+m)
home.setProperty('openMenu',''); wait(250)
call('setWired',False); wait(100); shot('home_wifi')
# ---- power: saver toggle, charging state, fans, profile symbols, closed-pill rings ----
from PySide6.QtCore import QObject
def obj(name):
    return scene.findChild(QQuickItem,name)
def power(name,*args):
    call('setPower',*args); QMetaObject.invokeMethod(home,'refreshPowerState'); QMetaObject.invokeMethod(home,'readMenu',Q_ARG('QVariant','power')); wait(250)
    home.setProperty('openMenu',''); wait(250); shot('home_'+name)
    home.setProperty('hoveredTile','power'); home.setProperty('openMenu','power'); wait(400); shot('menu_power_'+name)
    home.setProperty('hoveredTile',''); home.setProperty('openMenu',''); wait(250)
power('saver_plugged','power-saver','plugged',80,80,'quiet',0,0)
power('charging_balanced','balanced','charging',57,0,'balanced',2400,2150)
power('battery_performance','performance','battery',41,0,'performance',4300,3900)
pt=obj('powerTile')
print('tiles found',pt is not None,'battery label',pt and pt.property('text'))
# Toggle: performance -> power-saver -> balanced -> power-saver, through the tile's clicked signal.
seq=[]
for k in range(3):
    QMetaObject.invokeMethod(pt,'clicked'); wait(80); seq.append(home.property('activeProfile'))
print('toggle sequence',seq,'saver',home.property('saver'),'pending',repr(home.property('profileTarget')))
print('toggle acts',[m for m in msgs if m.startswith('ACT setProfile')][-3:])
# Plasma accepts the call but the profile does not change: after 1.5 s the helper runs powerprofilesctl.
prof=w.property('root').property('powerControls').property('profiles')
prof.setProperty('stuck',True); n=len(msgs)
QMetaObject.invokeMethod(pt,'clicked'); wait(300); early=[m for m in msgs[n:] if m.startswith('ACT')]
wait(1500); late=[m for m in msgs[n:] if m.startswith('ACT')]
print('stuck plasma: pending',repr(home.property('profileTarget')),'early',early,'late',late)
prof.setProperty('stuck',False); wait(7200); print('after give-up pending',repr(home.property('profileTarget')))
# No power-profiles-daemon in Plasma: the helper's profile drives the tile and a click acts through it.
prof.setProperty('isPowerProfileDaemonInstalled',False); QMetaObject.invokeMethod(home,'readMenu',Q_ARG('QVariant','power')); wait(200)
n=len(msgs); QMetaObject.invokeMethod(pt,'clicked'); wait(200)
print('helper path: active',home.property('activeProfile'),'acts',[m for m in msgs[n:] if m.startswith('ACT')])
prof.setProperty('isPowerProfileDaemonInstalled',True); wait(100)
# ---- closed pill: idle / rest / marker dots / indicator at font scales 100, 115 and 135 ----
from PySide6.QtGui import QImage as _QImage
pillroot=w.property('root')
def pill_item(): return w.findChild(QQuickItem,'pill')
def pill_body(): return [c for c in pill_item().childItems() if c.property('glassOpenness') is not None][0]
def pill_shot(name):
    wait(120); img=w.grabWindow(); b=pill_body(); cx=320; half=int(b.width()/2)+14
    crop=img.copy(cx-half,596,half*2,60).scaled(half*6,180,Qt.IgnoreAspectRatio,Qt.SmoothTransformation); crop.save(str(here/'shots'/(name+'.png')))
    return img
from PySide6.QtCore import Qt
def fit(name,resting):
    row=find(pill_item(),'spacing') if False else w.findChild(QQuickItem,'idleRow'); b=pill_body()
    need=row.width()+28; ok=need<=b.width()+0.5 and (not resting or abs(b.width()-need)<=1.5 or b.width()>=need)
    print('pill',name,'body',round(b.width(),1),'row+padding',round(need,1),'compactWidth',pillroot.property('compactWidth'),'FIT' if ok else 'DOES NOT FIT')
    return ok
# ---- home header at both island widths and three font scales: nothing overlaps, the panel does not grow ----
call('setIdlePill'); call('setTab',-1); call('setOpen',True); wait(300)
hdr=lambda n:scene.findChild(QQuickItem,n)
for width_mode,wname in ((0,'480'),(1,'540')):
    for scale in (100,115,135):
        call('setPrefs',{'sizeMode':width_mode,'outlineEnabled':False,'fontScale':scale}); wait(350)
        H,L,R,T=hdr('homeHeader'),hdr('headerLeft'),hdr('headerRight'),hdr('tileRow')
        gap=R.x()-(L.x()+L.property('implicitWidth')); okh=R.height()<=L.height()+0.5 and H.width()<=scene.property('expandedWidth')-56+0.5
        print('home',wname,scale,'header',round(H.width()),'x',round(H.height()),'left implicit w',round(L.property('implicitWidth'),1),'right x',round(R.x(),1),'gap',round(gap,1),'right h',round(R.height(),1),'tile',T.height(),'expanded',scene.property('expandedWidth'),'OVERLAP' if gap<0 else 'ok','TALLER' if not okh else '')
        assert gap>=0 and okh
        shot('home_%s_%d'%(wname,scale))
call('setPrefs',{'sizeMode':0,'outlineEnabled':False}); wait(300)
call('setPower','power-saver','plugged',80,80,'quiet',0,0); call('setIdlePill')
for scale in (100,115,135):
    call('setPrefs',{'sizeMode':0,'outlineEnabled':False,'fontScale':scale}); pillroot.setProperty('unreadCount',0); call('setDots',False,False); call('setRest',False); wait(250)
    pill_shot('pill_idle_%d'%scale); assert fit('idle%d'%scale,False)
    pillroot.setProperty('unreadCount',2); wait(150); pill_shot('pill_idle_unread_%d'%scale); assert fit('idle+unread%d'%scale,False)
    call('setDots',True,True); wait(150); pill_shot('pill_idle_dots_%d'%scale); assert fit('idle+all dots%d'%scale,False)
    call('setRest',True); wait(200); pill_shot('pill_rest_dots_%d'%scale); assert fit('rest+all dots%d'%scale,True)
    call('setDots',False,False); wait(150); pill_shot('pill_rest_unread_%d'%scale); assert fit('rest+unread%d'%scale,True)
    pillroot.setProperty('unreadCount',0); wait(150); pill_shot('pill_rest_%d'%scale); assert fit('rest%d'%scale,True)
    restw=pill_body().width(); call('setRest',False); wait(150); print('scale',scale,'rest width',restw,'idle width',pill_body().width())
    assert restw < pill_body().width()
call('setPrefs',{'sizeMode':0,'outlineEnabled':False}); pillroot.setProperty('unreadCount',2); call('setDots',True,False); call('setRest',False); wait(200)
dot=lambda n:[o for o in w.findChildren(QQuickItem) if o.objectName()==n and o.isVisible()]
print('dot colours camera',[o.property('color').name() for o in dot('cameraDot')],'mic',[o.property('color').name() for o in dot('microphoneDot')])
assert [o.property('color').name() for o in dot('cameraDot')]==['#30d158'] and not dot('microphoneDot')
call('setDots',False,True); wait(150); assert [o.property('color').name() for o in dot('microphoneDot')]==['#ff9f0a'] and not dot('cameraDot')
# Only black, white, grey and the two marker colours may appear in the closed pill's body (rounded ends excluded).
def odd_colours():
    img=w.grabWindow(); b=pill_body(); x0=320-int(b.width()/2)+26; x1=320+int(b.width()/2)-26; bad=0
    for y in range(612,648):
        for x in range(x0,x1):
            c=img.pixelColor(x,y); mx=max(c.red(),c.green(),c.blue()); mn=min(c.red(),c.green(),c.blue())
            if mx-mn>40:
                h=c.hueF()*360
                if not (abs(h-139)<22 or abs(h-37)<18): bad+=1
    return bad
call('setDots',True,True); wait(150); pill_shot('pill_idle_dots')
# The weather glyph is tinted on purpose (time of day / rain / snow); the palette check covers everything else.
_wi=pillroot.property('weatherIcon'); pillroot.setProperty('weatherIcon',''); wait(150)
print('pill colour check: off-palette pixels',odd_colours()); assert odd_colours()==0
pillroot.setProperty('weatherIcon',_wi); wait(100)
pillroot.setProperty('screenRecording',True); wait(400); pill_shot('pill_recording')
rd=pill_item().findChild(QQuickItem,'recordingDot'); print('recording dot visible',rd is not None and rd.isVisible())
assert rd is not None and rd.isVisible()
pillroot.setProperty('screenRecording',False); wait(400)
call('setDots',False,False); pillroot.setProperty('unreadCount',0)
# Indicator shown inside the pill (no separate bar); the pill widens for it and goes back afterwards.
call('setIndicator',True); pillroot.setProperty('indicatorValue',62); wait(250); pill_shot('pill_indicator'); print('pill indicator width',pill_body().width())
assert pill_body().width()>300
call('setIndicator',False); wait(250); print('pill back to',pill_body().width()); assert pill_body().width()<250
print('pill compactWidth',w.property('root').property('compactWidth'))
# back to the defaults the later shots expect
call('setPower','power-saver','charging',57,0,'quiet',0,0); QMetaObject.invokeMethod(home,'refreshPowerState'); w.property('root').setProperty('hasAlert',True); wait(200)
call('setOpen',False); wait(300)
call('setAlert',True,False); call('setOpen',True); wait(400); shot('alert')
call('setAlert',True,True); wait(400); shot('alert_big')
bad=[m for m in msgs if not m.startswith('ACT') and not m.startswith('SETRADIO')]
print('\n'.join(sorted(set(bad))[:60]) or 'NO QML MESSAGES')
# real tile hover path, tab switching timeline, settings page
call('setAlert',False,False); wait(50); call('setOpen',True); wait(450); call('setTab',-1); wait(300)
home=find(scene,'openMenu')
print('home height',home.height(),'menuExtra',home.property('menuExtra'))
QMetaObject.invokeMethod(home,'tileHover',Q_ARG('QVariant','power'),Q_ARG('QVariant',True)); wait(600); shot('hover_power')
print('open',home.property('openMenu'),'extra',home.property('menuExtra'),'scene h',scene.property('contentHeight'))
QMetaObject.invokeMethod(home,'tileHover',Q_ARG('QVariant','power'),Q_ARG('QVariant',False)); wait(700); shot('hover_closed')
print('open',repr(home.property('openMenu')),'extra',home.property('menuExtra'),'scene h',scene.property('contentHeight'))
widths=set();heights=set()
for t in [1,2,4,6,8,-1,9,5]:
    call('setTab',t); wait(120); widths.add(scene.property('reserveWidth')); heights.add(scene.property('reserveHeight'))
print('reserve sizes during tab switches',widths,heights)
from PySide6.QtQuick import QQuickView
sv=QQuickView(eng,None); sv.setResizeMode(QQuickView.SizeRootObjectToView); sv.resize(650,1250); sv.setSource(QUrl.fromLocalFile(str(run/'ui/configLayout.qml'))); sv.show(); wait(600)
print('settings status',sv.status(),[e.toString() for e in sv.errors()][:5])
sv.grabWindow().save(str(here/'shots'/'settings.png'))
# animated tab switching: phase and content opacity must not dip
mock=None
w.setProperty('animate',True); wait(50)
surf=[c for c in scene.childItems() if c.property('glassOpenness') is not None][0]
content=[c for c in surf.childItems() if c.property('visible') and c.width()==scene.property('expandedWidth')]
samples=[]
for t in [6,1,4,-1,9,2]:
    call('setTab',t)
    for k in range(40):
        wait(16); samples.append((round(scene.property('phase'),3),round(surf.opacity(),3),round(surf.height(),1),round(surf.y(),1)))
# page opacity trace: new page fades in after the old one fades out
trace=[]
def findPage(it):
    for c in it.childItems():
        if c.property('sourceComponent') is not None and c.property('item') is not None and c.height()>100: return c
        r=findPage(c)
        if r: return r
pg=findPage(surf)
call('setTab',6)
for k in range(30):
    wait(16); trace.append(round(pg.opacity(),2))
print('page opacity trace',trace)
call('setTab',-1); wait(10); call('setTab',4); wait(10); call('setTab',-1); wait(500); print('A-B-A end opacity',pg.opacity(),'y item',pg.property('item') is not None)
print('min phase',min(s[0] for s in samples),'min surface opacity',min(s[1] for s in samples),'heights',sorted(set(s[2] for s in samples))[:4],'...',sorted(set(s[2] for s in samples))[-3:],'n distinct',len(set(s[2] for s in samples)),'y',set(s[3] for s in samples))
w.setProperty('animate',False); w.setProperty('playing',True); call('setAlert',False,False); call('setTab',-1); wait(400); root=w.property('root'); root.setProperty('hasAlert',False); wait(200); shot('home_media')
call('setTab',5); wait(400); shot('ai')
# Server picker open: Ollama and LM Studio found, llama.cpp not running (greyed), Jan wants its key.
def findName(item,name):
    if item.objectName()==name: return item
    for ch in item.childItems():
        r=findName(ch,name)
        if r: return r
sb=findName(scene,'serverBox'); print('server picker',sb is not None,'width',sb and sb.width())
if sb:
    # The popup is a QQuickPopup (no Python converter): open it through the JS engine.
    jsb=eng.newQObject(sb); popjs=jsb.property('popup')
    popjs.property('open').callWithInstance(popjs); wait(600); print('popup visible',popjs.property('visible').toBool()); shot('ai_servers')
    popjs.property('close').callWithInstance(popjs); wait(300)
chat=find(scene,'cleanArmed'); chat.setProperty('cleanArmed',True); wait(150); shot('ai_armed')
chat.setProperty('cleanArmed',False)
# Chat history list from the Harness chatFixture (4 chats, c2 current); one delete press only arms the row.
chat.setProperty('historyOpen',True); wait(250); shot('ai_history_fixture')
chat.setProperty('armedChat','c3'); wait(200); shot('ai_history_fixture_armed')
print('history armed, delete calls',len([m for m in msgs if m.startswith('ACT deleteChat')]))
chat.setProperty('armedChat',''); chat.setProperty('historyOpen',False); wait(150)
call('setEdit',{'path':'/home/user/Notlar/liste.txt','exists':True,'sha256':'abc','oldText':'ekmek','newText':'tam buğday ekmeği','reason':'Listeyi güncelle dedin.','diff':['@@ -1,3 +1,3 @@',' süt','-ekmek','+tam buğday ekmeği',' yumurta']}); wait(400); shot('ai_edit')
call('setEdit',None); wait(100)
call('setTab',-1); wait(350); call('setPrefs',{'sizeMode':0,'outlineEnabled':False,'glassCoverage':45,'openHeightExtra':80}); wait(500); shot('glass_half')
call('setPrefs',{'sizeMode':0,'outlineEnabled':False}); call('setTab',5); wait(350)
# real backend logic with the stub helper
# baseUrl is a closed port: this test must never send /api/chat to the real Ollama (it used to POST an
# empty model, 400, then start a cold load that the script's exit aborted, 499, in the Ollama journal).
bc=QQmlComponent(eng,QUrl.fromLocalFile(str(run/'ui/AssistantBackend.qml'))); ab=bc.createWithInitialProperties({'baseUrl':'http://127.0.0.1:9','testPorts':{'llamacpp':9,'lmstudio':9,'jan':9}})
print('backend',ab is not None,[e.toString() for e in bc.errors()][:3])
ab.setProperty('fileRoots',['/home/user/Notlar']); ab.setProperty('turnFiles',True); ab.setProperty('busy',True)
print('filesOpen',ab.property('filesOpen'),'maxTools',ab.property('maxTools'))
ab.setProperty('calls',[{'function':{'name':'propose_file_edit','arguments':{'path':'liste.txt','old_text':'ekmek','new_text':'tam buğday ekmeği','reason':'r'}}}])
QMetaObject.invokeMethod(ab,'processTool'); wait(200)
pe=ab.property('pendingEdit'); print('pendingEdit',pe and (pe.get('path') if hasattr(pe,'get') else pe.toVariant().get('path')))
ab.setProperty('busy',False); ab.setProperty('error','')
QMetaObject.invokeMethod(ab,'approveEdit'); wait(100)
print('after approve pendingEdit',ab.property('pendingEdit'),'[act logged]',[m[:150] for m in msgs if m.startswith('ACT') and 'fileApply' in m][:1])
# file tools refused when not a file turn
ab.setProperty('turnFiles',False); ab.setProperty('busy',True); ab.setProperty('pendingEdit',None); ab.setProperty('working',[]); n=len([m for m in msgs if m.startswith('QUERY')])
ab.setProperty('calls',[{'function':{'name':'read_file','arguments':{'path':'x'}}}]); QMetaObject.invokeMethod(ab,'processTool'); wait(100)
print('queries when closed',len([m for m in msgs if m.startswith('QUERY')])-n)
ab.setProperty('busy',False); QMetaObject.invokeMethod(ab,'cancel')
sv2=QQuickView(eng,None); sv2.setResizeMode(QQuickView.SizeRootObjectToView); sv2.resize(650,620); sv2.setColor(QColor('#202024')); sv2.setSource(QUrl.fromLocalFile(str(run/'ui/configAssistant.qml'))); sv2.show(); wait(500)
print('assistant settings',sv2.status(),[e.toString() for e in sv2.errors()][:3])
rootobj=sv2.rootObject(); rootobj.setProperty('cfg_assistantFolders','/home/user/Notlar\n/home/user/Ders'); wait(300); sv2.grabWindow().save(str(here/'shots'/'settings_ai.png'))
# ---- app search opened from the keyboard (Meta -> main.qml openLauncher): typed keys are never lost ----
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent, QObject as _QObject
mk=w.property('root')
def key(k,text=''):
    for t in (QEvent.KeyPress,QEvent.KeyRelease): QGuiApplication.sendEvent(w,QKeyEvent(t,k,Qt.NoModifier,text))
def typeText(txt):
    for ch in txt: key(Qt.Key(ord(ch.upper())) if ch.isascii() and ch.isalpha() else Qt.Key_unknown,ch)
def acts(n): return [m for m in msgs[n:] if m.startswith('ACT apps launch')]
w.requestActivate(); wait(150)
lv=lambda: scene.findChild(QQuickItem,'appLauncherView')
def field():
    v=lv(); return v and [c for c in v.findChildren(QQuickItem) if c.property('placeholderText')=='Uygulama ara…'][0]
# 1. island open on another page (assistant, has its own text field), Meta pressed, keys typed during the page fade
w.setProperty('animate',True); call('setTab',5); wait(400)
mk.setProperty('launcherSeed',''); call('setTab',9); typeText('fi'); seedDuringFade=mk.property('launcherSeed'); wait(450); typeText('r'); wait(100)
print('launcher fade: seed while fading',repr(seedDuringFade),'query',repr(lv().property('query')),'field focus',field().hasActiveFocus(),'first',[x['title'] for x in lv().property('filtered').toVariant()][:3] if hasattr(lv().property('filtered'),'toVariant') else [x['title'] for x in lv().property('filtered')][:3])
assert lv().property('query')=='fir' and field().hasActiveFocus() and mk.property('launcherSeed')==''
shot('launcher_first_match')
lv().setProperty('query',''); wait(80)
for k in (Qt.Key_Right,Qt.Key_Down,Qt.Key_Left,Qt.Key_Up): key(k,''); wait(40)
print('arrow keys do not move the selection:',lv().property('selected')); assert lv().property('selected')==0
lv().setProperty('selected',0); wait(40); print('field focus before Tab',field().hasActiveFocus()); key(Qt.Key_Tab,''); wait(60); print('after 1 Tab',lv().property('selected')); key(Qt.Key_Tab,''); wait(60)
print('launcher selected after 2x Tab:',lv().property('selected')); assert lv().property('selected')==2
key(Qt.Key_Backtab,''); wait(60); assert lv().property('selected')==1
for _ in range(4): key(Qt.Key_Tab,''); wait(40)
assert lv().property('selected')==0, lv().property('selected')
lv().setProperty('query','fir'); wait(120); assert lv().property('selected')==0
shot('apps_typed')
n=len(msgs); key(Qt.Key_Return,'\r'); wait(100); print('launcher enter',acts(n)); assert acts(n)==['ACT apps launch firefox.desktop']
c0=mk.property('closeCount'); key(Qt.Key_Escape,'\x1b'); wait(50); print('launcher escape close calls',mk.property('closeCount')-c0); assert mk.property('closeCount')==c0+1
lv().setProperty('launching','')
# 2. island closed, Meta opens it: content still disabled, the scene keeps the keys until the surface has opened
call('setOpen',False); wait(500)
mk.setProperty('launcherFocusRequest',mk.property('launcherFocusRequest')+1); QMetaObject.invokeMethod(scene,'forceActiveFocus')
typeText('do'); q_closed=lv().property('query'); call('setOpen',True); wait(450); typeText('l'); wait(100)
print('launcher from closed: query while opening',repr(q_closed),'query',repr(lv().property('query')),'field focus',field().hasActiveFocus())
assert q_closed=='do' and lv().property('query')=='dol' and field().hasActiveFocus()
n=len(msgs); key(Qt.Key_Return,'\r'); wait(100); print('launcher enter',acts(n)); assert acts(n)==['ACT apps launch org.kde.dolphin.desktop']
lv().setProperty('launching','')
# 3. Enter while the list is still being read: launched once the list arrives
ap=lv().findChild(_QObject,'launcherApps'); ap.setProperty('busy',True)
mk.setProperty('launcherFocusRequest',mk.property('launcherFocusRequest')+1); wait(50)
print('focus request clears query',repr(lv().property('query')))
assert lv().property('query')==''
n=len(msgs); typeText('kon'); key(Qt.Key_Return,'\r'); wait(80); early=acts(n)
ap.setProperty('busy',False); QMetaObject.invokeMethod(ap,'changed'); wait(80); late=acts(n)
print('enter while busy: early',early,'late',late); assert early==[] and late==['ACT apps launch org.kde.konsole.desktop']
lv().setProperty('launching','')
# 4. typing while a tile is selected goes back to the search field; Backspace edits it
fld=field(); key(Qt.Key_Down); wait(50); stays=fld.hasActiveFocus(); typeText('s'); key(Qt.Key_Backspace,'\b'); key(Qt.Key_Backspace,'\b'); wait(50)
print('arrow keys keep the search field focused:',stays,'query',repr(lv().property('query')),'field focus',fld.hasActiveFocus())
assert stays and lv().property('query')=='ko' and fld.hasActiveFocus()
w.setProperty('animate',False); call('setTab',-1); wait(300)
bad=[m for m in msgs if not m.startswith('ACT') and not m.startswith('SETRADIO') and not m.startswith('QUERY') and not 'status 0' in m and not 'Connection refused' in m]
print('\n'.join(sorted(set(bad))[:60]) or 'NO QML MESSAGES AT END')
