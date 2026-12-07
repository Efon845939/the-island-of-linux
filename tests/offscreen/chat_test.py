# Assistant chat and chat history test: the real AssistantBackend, ChatHistory and OllamaView, offscreen.
#   QSG_RENDER_LOOP=basic QT_QPA_PLATFORM=offscreen PYTHONPATH=<pyside> python3 chat_test.py [--live]
# Offline (default): the backend talks to a closed port, so no model is loaded. --live also sends one
# question to the real Ollama on 127.0.0.1:11434 from a cold model and leaves the chat page meanwhile.
import os, sys, shutil, time, tempfile
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen'); os.environ.setdefault('QT_QUICK_BACKEND', 'software')
here = Path(__file__).parent
src = Path.home()/'Documents/Codex/2026-11-02/sen/outputs/dynamic-island/com.arvin.dynamicisland/contents'
run = here/('run_chat_mig' if '--migration' in sys.argv else 'run_chat'); shutil.rmtree(run, ignore_errors=True); run.mkdir()
shutil.copytree(src/'ui', run/'ui', ignore=shutil.ignore_patterns('native')); shutil.copytree(src/'code', run/'code')
shutil.copytree(here/'native_stub', run/'ui/native'); shutil.copy(here/'ChatHarness.qml', run)
(here/'shots').mkdir(exist_ok=True)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtQuick import QQuickWindow  # imported first, so created windows wrap as QQuickWindow (grabWindow)
from PySide6.QtCore import QObject, QUrl, QEventLoop, QTimer, QMetaObject, Q_ARG, Q_RETURN_ARG, qInstallMessageHandler
msgs = []
qInstallMessageHandler(lambda k, c, m: msgs.append(m))
app = QGuiApplication([])
live = '--live' in sys.argv
store_dir = tempfile.mkdtemp(prefix='chat-store-')
eng = QQmlEngine(); eng.addImportPath(str(here/'stubs')); eng.setOfflineStoragePath(store_dir)
fails = []
def check(ok, label):
    print(('PASS ' if ok else 'FAIL ') + label)
    if not ok: fails.append(label)
def wait(ms):
    l = QEventLoop(); QTimer.singleShot(ms, l.quit); l.exec()
def until(fn, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if fn(): return True
        wait(50)
    return fn()
def js(v):
    return v.toVariant() if hasattr(v, 'toVariant') else v
def invoke(obj, name, *args, ret=False):
    a = [Q_ARG('QVariant', x) for x in args]
    if ret: return js(QMetaObject.invokeMethod(obj, name, Q_RETURN_ARG('QVariant'), *a))
    QMetaObject.invokeMethod(obj, name, *a)

if '--migration' in sys.argv:
    # Old database (made by the baseline ChatHistory, no server column) opened by the new one: migrated in place.
    baseline_hist = here.parents[1]/'wip-20261106/baseline-localai/com.arvin.dynamicisland/contents/ui/ChatHistory.qml'
    if baseline_hist.exists():
        old_dir = tempfile.mkdtemp(prefix='chat-old-')
        (run/'old').mkdir(); shutil.copy(baseline_hist, run/'old'/'ChatHistory.qml')
        for folder, tag in ((run/'old', 'old'), (run/'ui', 'new')):
            e2 = QQmlEngine(); e2.setOfflineStoragePath(old_dir)
            c0 = QQmlComponent(e2); c0.setData(b'import QtQuick\nimport "' + folder.name.encode() + b'"\nChatHistory {}', QUrl.fromLocalFile(str(run/('m_' + tag + '.qml'))))
            h0 = c0.create()
            if tag == 'old':
                invoke(h0, 'save', 'o1', 'Eski sohbet', 'qwen3.5:4b', [{'role': 'user', 'content': 'eski'}, {'role': 'assistant', 'content': 'yanıt'}])
            else:
                rows0 = invoke(h0, 'list', ret=True)
                check(len(rows0) == 1 and rows0[0].get('server') == 'ollama', 'old database migrates: old chat listed as Ollama %r' % rows0)
                invoke(h0, 'saveOn', 'o2', 'Yeni sohbet', 'mock-chat', [{'role': 'user', 'content': 'yeni'}], 'llamacpp')
                invoke(h0, 'save', 'o3', 'Dört bağımsız değişken', 'qwen3.5:4b', [{'role': 'user', 'content': 'dört'}])
                servers0 = {r['id']: r['server'] for r in invoke(h0, 'list', ret=True)}
                check(servers0 == {'o1': 'ollama', 'o2': 'llamacpp', 'o3': 'ollama'}, 'server column saved, 4-argument save still works %r' % servers0)
            h0.deleteLater(); wait(50); del e2
        shutil.rmtree(old_dir, ignore_errors=True)
    else:
        check(False, 'baseline ChatHistory.qml for the migration test is missing')
    shutil.rmtree(store_dir, ignore_errors=True)
    sys.exit(1 if fails else 0)

# ---- 1. ChatHistory alone: cap, text only, delete, current ----
hc = QQmlComponent(eng); hc.setData(b'import QtQuick\nimport "ui"\nChatHistory {}', QUrl.fromLocalFile(str(run/'h.qml')))
h = hc.create(); check(h is not None, 'ChatHistory loads ' + str([e.toString() for e in hc.errors()][:2]))
for i in range(51):
    invoke(h, 'save', 'k%02d' % i, 'Sohbet %d' % i, 'qwen3.5:4b', [
        {'role': 'user', 'content': 'soru %d' % i, 'images': ['iVBORw0KGgo='], 'hadImage': True},
        {'role': 'assistant', 'content': '', 'tool_calls': [{'function': {'name': 'read_file'}}]},
        {'role': 'tool', 'content': '{"text":"gizli dosya içeriği"}'},
        {'role': 'assistant', 'content': 'yanıt %d' % i}])
    wait(2)
rows = invoke(h, 'list', ret=True)
check(len(rows) == 50, 'at most 50 chats kept (got %d)' % len(rows))
check(rows[0]['id'] == 'k50' and all(r['id'] != 'k00' for r in rows), 'newest first, oldest dropped')
loaded = invoke(h, 'load', 'k10', ret=True)
check([m['role'] for m in loaded] == ['user', 'assistant'], 'only user/assistant text stored: %s' % [m['role'] for m in loaded])
check(all('images' not in m and 'tool_calls' not in m for m in loaded) and loaded[0].get('hadImage') is True, 'no image data, no tool data, image flag kept')
invoke(h, 'remove', 'k10'); check(invoke(h, 'load', 'k10', ret=True) is None, 'remove deletes a chat')
for i in range(51):
    if i != 10: invoke(h, 'remove', 'k%02d' % i)
check(len(invoke(h, 'list', ret=True)) == 0, 'store emptied for the next part')

# Old database migration runs in its own process: LocalStorage keeps one connection per database name,
# so a second storage folder in this process would silently reuse the first one.
import subprocess
mig = subprocess.run([sys.executable, __file__, '--migration'], capture_output=True, text=True, timeout=120)
for line in mig.stdout.splitlines():
    if line.startswith(('PASS', 'FAIL')): check(line.startswith('PASS'), line[5:])
check(mig.returncode == 0 and 'PASS' in mig.stdout, 'migration subprocess ran (rc %d) %s' % (mig.returncode, mig.stderr[-300:]))

# Seed chats the way the backend saves them: one older, one current.
now = time.time() * 1000
invoke(h, 'save', 'c1', 'Okul Wi-Fi ağına neden bağlanamıyorum?', 'qwen3.5:4b', [
    {'role': 'user', 'content': 'Okul Wi-Fi ağına neden bağlanamıyorum?'}, {'role': 'assistant', 'content': 'Teşhis aracıyla bakalım.'}])
wait(5)
invoke(h, 'save', 'c2', 'Kimya ödevi için mol hesabı nasıl yapılır, adım adım anlatır mısın?', 'llama3.2:latest', [
    {'role': 'user', 'content': 'Kimya ödevi için mol hesabı nasıl yapılır, adım adım anlatır mısın?'},
    {'role': 'assistant', 'content': 'Mol sayısı = kütle / mol kütlesi. Örneğin 18 g su 18 g/mol ile 1 mol eder.'}])
invoke(h, 'setCurrent', 'c2')
h.deleteLater(); wait(50)

# ---- 2. Real backend + view, offline (closed port) ----
c = QQmlComponent(eng, QUrl.fromLocalFile(str(run/'ChatHarness.qml')))
w = c.createWithInitialProperties({'baseUrl': 'http://127.0.0.1:9', 'startModel': ''})
if w is None: print('\n'.join(e.toString() for e in c.errors())); print('\n'.join(msgs)); sys.exit(1)
ab = w.findChild(QObject, 'backend')
def view(): return w.findChild(QObject, 'chatView')
def shot(name): w.grabWindow().save(str(here/'shots'/(name + '.png')))
wait(400)
check(ab.property('chatId') == 'c2', 'last chat restored on start (chatId %r)' % ab.property('chatId'))
check(len(js(ab.property('messages'))) == 2, 'restored chat has its 2 messages')
check(len(js(ab.property('chats'))) == 2, 'history lists 2 chats')
shot('ai_restored')
view().setProperty('historyOpen', True); wait(250); shot('ai_history')
# Delete needs two presses: the first only arms the row.
n = len(js(ab.property('chats')))
view().setProperty('armedChat', 'c1'); wait(200); shot('ai_history_armed')
check(len(js(ab.property('chats'))) == n, 'first press deletes nothing')
invoke(ab, 'deleteChat', 'c1'); view().setProperty('armedChat', ''); wait(200)
check([r['id'] for r in js(ab.property('chats'))] == ['c2'], 'second press deletes the chat')
# Open from history, then a new chat.
invoke(ab, 'newChat'); wait(100)
check(ab.property('chatId') == '' and len(js(ab.property('messages'))) == 0, 'Yeni sohbet empties the thread')
invoke(ab, 'openChat', 'c2'); wait(100)
check(ab.property('chatId') == 'c2' and len(js(ab.property('messages'))) == 2, 'openChat brings the saved chat back')
view().setProperty('historyOpen', False); wait(100)
# Sending with no model while the list is unknown: the default model is used, never "".
ab.setProperty('model', ''); ab.setProperty('modelsKnown', False)
invoke(ab, 'send', 'Merhaba, bu bir deneme.'); wait(50)
check(ab.property('model') == 'qwen3.5:9b', 'empty model falls back to qwen3.5:9b (got %r)' % ab.property('model'))
check(until(lambda: not ab.property('busy'), 5), 'request to a closed port ends')
err = ab.property('error')
check("Ollama'ya bağlanılamadı" in err, 'readable Turkish error: %r' % err)
ab.setProperty('listError', ''); invoke(ab, 'refresh'); until(lambda: bool(ab.property('listError')), 3)
check(bool(ab.property('listError')) and ab.property('error') == err, 'a model-list refresh keeps the chat error on screen')
check([r['count'] for r in js(ab.property('chats')) if r['id'] == 'c2'] == [3], 'failed turn: the question is still saved as text')
wait(150); shot('ai_error')
# Loading state as the backend shows it during a cold load.
ab.setProperty('error', ''); ab.setProperty('busy', True); ab.setProperty('waitingFirst', True); ab.setProperty('loadingModel', True)
ab.setProperty('waitStarted', time.time() * 1000 - 7000); ab.setProperty('status', invoke(ab, 'waitText', ret=True))
wait(200); shot('ai_loading')
check(ab.property('status').startswith('Model yükleniyor…'), 'loading status: %r' % ab.property('status'))
ab.setProperty('busy', False); ab.setProperty('waitingFirst', False); ab.setProperty('loadingModel', False); ab.setProperty('status', '')
# Error texts for Ollama replies.
check(invoke(ab, 'explain', 400, '{"error":"model is required"}', ret=True).startswith('Model seçilmedi'), 'explain 400 model is required')
check('bulunamadı' in invoke(ab, 'explain', 404, '{"error":"model \\"x\\" not found, try pulling it first"}', ret=True), 'explain 404 not found')
# Leaving the chat page and destroying the view must not touch the backend.
ab.setProperty('busy', True); gen = ab.property('generation')
w.setProperty('viewShown', False); w.findChild(QObject, 'mockRoot').setProperty('activeTab', -1); wait(200)
check(ab.property('busy') and ab.property('generation') == gen, 'unloading OllamaView / leaving tab 5 does not cancel')
ab.setProperty('busy', False); w.findChild(QObject, 'mockRoot').setProperty('activeTab', 5); w.setProperty('viewShown', True); wait(200)
# Deleting the open chat while a reply streams: cancel() saves the partial reply, which must not bring it back.
open_id = ab.property('chatId')
ab.setProperty('busy', True); ab.setProperty('response', 'Yarım kalan yanıt'); invoke(ab, 'deleteChat', open_id); wait(100)
check(bool(open_id) and open_id not in [r['id'] for r in js(ab.property('chats'))] and not ab.property('busy') and ab.property('chatId') == '',
      'deleting the open chat during a reply keeps it deleted (%r)' % open_id)

# ---- 2b. OpenAI-compatible path against a local mock server (test ports only) ----
import subprocess, json, urllib.request
logs = Path(tempfile.mkdtemp(prefix='mock-openai-'))
JAN_KEY = 'test-jan-key-7f3a91'
def start_mock(name, *extra):
    proc = subprocess.Popen([sys.executable, '-I', str(here/'mock_openai.py'), '--log', str(logs/(name + '.jsonl'))] + list(extra), stdout=subprocess.PIPE, text=True)
    return proc, int(proc.stdout.readline().split()[1])
mock_l, port_l = start_mock('llama', '--identity', 'llamacpp')
mock_j, port_j = start_mock('jan', '--key', JAN_KEY)
mock_h, port_h = start_mock('hang', '--hang')
def mode(port, m):
    urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d/_mode' % port, data=json.dumps({'mode': m}).encode(), headers={'Content-Type': 'application/json'}), timeout=5).read()
def reqs(name):
    f = logs/(name + '.jsonl')
    return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []
def chats_of(name): return [r for r in reqs(name) if r['path'] == '/v1/chat/completions']
def server(ab_, sid):
    return next(s for s in js(ab_.property('servers')) if s['id'] == sid)
def ask(ab_, text, seconds=15):
    invoke(ab_, 'send', text); return until(lambda: not ab_.property('busy'), seconds)
try:
    c3 = QQmlComponent(eng, QUrl.fromLocalFile(str(run/'ChatHarness.qml')))
    w3 = c3.createWithInitialProperties({'baseUrl': 'http://127.0.0.1:9', 'startModel': 'qwen3.5:4b', 'startServer': 'llamacpp',
                                         'testPorts': {'llamacpp': port_l, 'lmstudio': port_h, 'jan': port_j}, 'savedModels': {'llamacpp': 'mock-chat'}})
    ab3 = w3.findChild(QObject, 'backend'); invoke(ab3, 'newChat')
    picked = []
    QObject.connect(ab3, '2serverPicked(QString,QString)', lambda s_, m_: picked.append((s_, m_)))
    check(until(lambda: server(ab3, 'llamacpp').get('identified') and ab3.property('model') == 'mock-chat', 5), 'mock llama.cpp detected and identified, its model chosen (%r)' % ab3.property('model'))
    check(server(ab3, 'llamacpp').get('models') == ['mock-chat', 'mock-chat-2'], 'embedding models are left out of the list')
    check(until(lambda: not ab3.property('detecting'), 3.5) and server(ab3, 'lmstudio').get('checked') and not server(ab3, 'lmstudio').get('up'), 'LM Studio port that never answers: probe aborted, not detected')
    check(server(ab3, 'jan').get('up') and server(ab3, 'jan').get('needsKey'), 'Jan without key: running, key needed')
    check(not server(ab3, 'ollama').get('up'), 'Ollama on a closed port: not detected')
    # Picker with the real backend: one server found, the others not.
    sb3 = w3.findChild(QObject, 'serverBox'); pj = eng.newQObject(sb3).property('popup')
    pj.property('open').callWithInstance(pj); wait(400); w3.grabWindow().save(str(here/'shots'/'ai_servers_mock.png'))
    pj.property('close').callWithInstance(pj); wait(200)
    # Streaming text, with the generic loading status until the first byte.
    mode(port_l, 'slow'); invoke(ab3, 'send', 'Merhaba'); seen = set()
    for k in range(12): wait(100); seen.add(ab3.property('status'))
    check(any(str(x).startswith('Model yükleniyor') for x in seen), 'OpenAI: "Model yükleniyor…" until the first byte %r' % seen)
    check(until(lambda: not ab3.property('busy'), 10) and ab3.property('response') == 'Geç geldim' and not ab3.property('error'), 'OpenAI SSE stream: %r %r' % (ab3.property('response'), ab3.property('error')))
    first = chats_of('llama')[-1]
    check(first['body'].get('stream') is True and first['body']['messages'][0]['role'] == 'system' and 'tools' not in first['body'], 'request: stream true, system first, no tools for small talk')
    check(not any('authorization' in r['headers'] for r in reqs('llama')), 'no Authorization header to llama.cpp')
    mode(port_l, 'text'); n = len(chats_of('llama'))
    check(ask(ab3, 'Bir daha') and ab3.property('response') == 'Merhaba', 'SSE with \\r\\n, comment line and a line split mid-JSON: %r' % ab3.property('response'))
    # Tool call in pieces: id, name and arguments joined across chunks; the result goes back with tool_call_id.
    mode(port_l, 'tools'); n = len(chats_of('llama'))
    check(ask(ab3, 'Wi-Fi bağlantım neden kopuyor?') and ab3.property('response') == 'Wi-Fi bağlı görünüyor.', 'tool call round trip: %r %r' % (ab3.property('response'), ab3.property('error')))
    two = chats_of('llama')[n:]
    check(len(two) == 2 and 'tools' in two[0]['body'], 'tool turn: two requests, tools offered')
    if len(two) == 2:
        sent = two[1]['body']['messages']
        calls = [m for m in sent if m.get('tool_calls')]
        tool_msgs = [m for m in sent if m['role'] == 'tool']
        ok = calls and calls[0]['tool_calls'][0] == {'id': 'call_abc', 'type': 'function', 'function': {'name': 'collect_network_diagnostics', 'arguments': '{}'}}
        check(bool(ok), 'assistant tool_calls echoed in OpenAI form with string arguments: %r' % (calls and calls[0]['tool_calls']))
        check(len(tool_msgs) == 1 and tool_msgs[0].get('tool_call_id') == 'call_abc' and 'tool_name' not in tool_msgs[0], 'tool reply: role tool + tool_call_id %r' % tool_msgs)
    check(ab3.property('toolCount') == 1, 'one tool ran')
    # Server rejects tools (llama-server without --jinja): one retry without tools, said in Turkish, remembered.
    mode(port_l, 'reject_tools'); n = len(chats_of('llama'))
    check(ask(ab3, 'İnternet bağlantımı kontrol et') and ab3.property('response') == 'Araçsız yanıt.', 'tools rejected: answered without tools %r' % ab3.property('error'))
    r2 = chats_of('llama')[n:]
    check(len(r2) == 2 and 'tools' in r2[0]['body'] and 'tools' not in r2[1]['body'], 'tools rejected: exactly one retry, second without tools')
    check('araç' in ab3.property('note') and 'kapalı' in ab3.property('note'), 'note: %r' % ab3.property('note'))
    n = len(chats_of('llama'))
    check(ask(ab3, 'Wi-Fi ağıma bak') and len(chats_of('llama')[n:]) == 1 and 'tools' not in chats_of('llama')[-1]['body'], 'tools stay off for this server/model in the session')
    # Server ignores stream:true.
    mode(port_l, 'nostream')
    check(ask(ab3, 'Kısa yanıt ver') and ab3.property('response') == 'Tek parça yanıt.', 'non-stream JSON fallback: %r' % ab3.property('response'))
    # Model not loaded.
    mode(port_l, 'notloaded'); ask(ab3, 'Merhaba')
    check('yüklü değil' in ab3.property('error'), 'model not loaded error: %r' % ab3.property('error'))
    wait(150); w3.grabWindow().save(str(here/'shots'/'ai_openai_error.png'))
    # Vision: /props says no vision, so no screenshot is taken.
    invoke(ab3, 'captureScreen'); check('görsel' in ab3.property('note') and not ab3.property('capturing'), 'no-vision model: screenshot refused %r' % ab3.property('note'))
    # A model that claims vision but the server rejects images: one retry without the image.
    st = js(ab3.property('serverState')); st['llamacpp']['vision'] = {'mock-chat': True}; ab3.setProperty('serverState', st)
    ab3.setProperty('attachment', {'path': '', 'image': 'iVBORw0KGgo=', 'width': 10, 'height': 10})
    mode(port_l, 'vision_reject'); n = len(chats_of('llama'))
    check(ask(ab3, 'Ekranda ne var?') and ab3.property('response') == 'Görüntüsüz yanıt.', 'image rejected: answered without it')
    r3 = chats_of('llama')[n:]
    img = r3 and [p for p in r3[0]['body']['messages'][-1]['content']] if r3 and isinstance(r3[0]['body']['messages'][-1]['content'], list) else []
    check(len(r3) == 2 and any(p.get('type') == 'image_url' and p['image_url']['url'].startswith('data:image/png;base64,') for p in img) and 'image_url' not in json.dumps(r3[1]['body']),
          'image sent as image_url data URL, then dropped on rejection')
    check('görüntü' in ab3.property('note') and not ab3.property('modelSeesImages'), 'note + vision now off: %r' % ab3.property('note'))
    mode(port_l, 'text'); ask(ab3, 'Son soru'); llama_chat = ab3.property('chatId')
    # A chat made with the second model, then back to the remembered one; reopening must keep model 2
    # even after later probes (they used to force the remembered model back).
    invoke(ab3, 'newChat'); invoke(ab3, 'pickModelByUser', 'mock-chat-2'); ask(ab3, 'İkinci modelle'); second_chat = ab3.property('chatId')
    invoke(ab3, 'newChat'); invoke(ab3, 'pickModelByUser', 'mock-chat'); wait(100)
    invoke(ab3, 'openChat', second_chat); wait(200); invoke(ab3, 'detectServers'); wait(600)
    check(ab3.property('model') == 'mock-chat-2', 'reopened chat keeps its model after a new probe (%r)' % ab3.property('model'))
    invoke(ab3, 'newChat'); invoke(ab3, 'pickModelByUser', 'mock-chat'); wait(100)
    # Jan: key missing -> readable error; never any key in requests to other servers.
    invoke(ab3, 'selectServer', 'jan', '', True); wait(300)
    check(ab3.property('serverId') == 'jan' and picked and picked[-1][0] == 'jan', 'picker choice raises serverPicked %r' % picked)
    invoke(ab3, 'newChat'); ask(ab3, 'Merhaba Jan')
    check('API anahtar' in ab3.property('error'), 'Jan without key: %r' % ab3.property('error'))
    check(not any('authorization' in r['headers'] for r in reqs('jan')), 'no key sent while none is set')
    w3.setProperty('janKey', 'wrong-key'); wait(400)
    check(server(ab3, 'jan').get('needsKey'), 'wrong key: still needs key')
    w3.setProperty('janKey', JAN_KEY)
    check(until(lambda: not server(ab3, 'jan').get('needsKey') and ab3.property('model') == 'mock-chat', 5), 'right key: Jan models listed')
    mode(port_j, 'text')
    check(ask(ab3, 'Merhaba Jan') and ab3.property('response') == 'Merhaba' and not ab3.property('error'), 'Jan reply with key %r' % ab3.property('error'))
    janr = [r for r in reqs('jan') if r['headers'].get('authorization')]
    check(janr and all(r['headers']['authorization'] in ('Bearer ' + JAN_KEY, 'Bearer wrong-key') for r in janr), 'Bearer header only to Jan')
    every = (logs/'llama.jsonl').read_text() + ''.join(json.dumps(r['body']) for r in reqs('jan'))
    check(JAN_KEY not in every and not any(JAN_KEY in m or 'wrong-key' in m for m in msgs), 'Jan key never in a request body, never to llama.cpp, never logged')
    # History records server + model; reopening a llama.cpp chat switches back.
    rows3 = {r['id']: r for r in js(ab3.property('chats'))}
    check(rows3.get(llama_chat, {}).get('server') == 'llamacpp' and rows3.get(ab3.property('chatId'), {}).get('server') == 'jan', 'history rows record the server')
    invoke(ab3, 'openChat', llama_chat); wait(400)
    check(ab3.property('serverId') == 'llamacpp' and ab3.property('model') == 'mock-chat', 'reopening a chat uses its server and model (%r %r)' % (ab3.property('serverId'), ab3.property('model')))
    w3.findChild(QObject, 'chatView').setProperty('historyOpen', True); wait(250); w3.grabWindow().save(str(here/'shots'/'ai_history_servers.png'))
    w3.findChild(QObject, 'chatView').setProperty('historyOpen', False)
    # Error texts.
    ab3.setProperty('serverId', 'lmstudio')
    check('çalışmıyor veya kapandı' in invoke(ab3, 'explainOpenAI', 0, '', ret=True), 'explain: server closed')
    check('yükleniyor' in invoke(ab3, 'explainOpenAI', 503, '{"error":{"code":503,"message":"Loading model"}}', ret=True), 'explain: 503 loading')
    check('bağlam' in invoke(ab3, 'explainOpenAI', 400, '{"error":{"message":"the request exceeds the available context size"}}', ret=True), 'explain: context')
    ab3.setProperty('serverId', 'llamacpp')
    # Security: only 127.0.0.1, fixed ports; test ports cannot change the host.
    ab3.setProperty('testPorts', {'llamacpp': 'evil.example:80'})
    check(invoke(ab3, 'serverUrl', 'llamacpp', ret=True) == 'http://127.0.0.1:8080', 'a bad test port falls back to the fixed port')
    ab3.setProperty('testPorts', {})
    check([invoke(ab3, 'serverUrl', i, ret=True) for i in ('llamacpp', 'lmstudio', 'jan')] == ['http://127.0.0.1:8080', 'http://127.0.0.1:1234', 'http://127.0.0.1:1337'], 'production URLs: 127.0.0.1 on 8080, 1234, 1337')
    ab3.setProperty('testPorts', {'llamacpp': port_l, 'lmstudio': 9, 'jan': port_j})
    w3.close(); w3.deleteLater(); wait(100)
finally:
    mock_l.terminate(); mock_j.terminate(); mock_h.terminate()

# ---- 3. Live Ollama (optional) ----
if live:
    import urllib.request, json
    def post(path, body):
        r = urllib.request.Request('http://127.0.0.1:11434' + path, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
        return urllib.request.urlopen(r, timeout=60).read()
    post('/api/generate', {'model': 'qwen3.5:4b', 'keep_alive': 0}); wait(1500)
    c2 = QQmlComponent(eng, QUrl.fromLocalFile(str(run/'ChatHarness.qml')))
    w2 = c2.createWithInitialProperties({'baseUrl': 'http://127.0.0.1:11434', 'startModel': ''})
    ab2 = w2.findChild(QObject, 'backend'); invoke(ab2, 'newChat')
    started = time.strftime('%H:%M:%S')
    invoke(ab2, 'send', 'Yalnızca TAMAM yaz.')       # sent before the model list arrives
    seen = set()
    for k in range(40):
        wait(100); seen.add(ab2.property('status'))
        if k == 10: w2.setProperty('viewShown', False); w2.findChild(QObject, 'mockRoot').setProperty('activeTab', -1)   # island page left
    check(any(s.startswith('Model yükleniyor') for s in seen), 'live: "Model yükleniyor…" shown during the cold load')
    check(until(lambda: not ab2.property('busy'), 120), 'live: reply finished')
    print('live reply', repr(ab2.property('response')), 'error', repr(ab2.property('error')), 'since', started)
    check(bool(ab2.property('response').strip()) and not ab2.property('error'), 'live: non-empty reply, no error')
    # OpenAI path end to end against Ollama's real /v1 (the llama.cpp entry pointed at 11434 in this test only).
    c4 = QQmlComponent(eng, QUrl.fromLocalFile(str(run/'ChatHarness.qml')))
    w4 = c4.createWithInitialProperties({'baseUrl': 'http://127.0.0.1:9', 'startModel': '', 'startServer': 'llamacpp',
                                         'testPorts': {'llamacpp': 11434, 'lmstudio': 9, 'jan': 9}})
    ab4 = w4.findChild(QObject, 'backend'); invoke(ab4, 'newChat')
    check(until(lambda: 'llama3.2:latest' in (server(ab4, 'llamacpp').get('models') or []), 8), 'live /v1: models listed %r' % server(ab4, 'llamacpp').get('models'))
    invoke(ab4, 'selectServer', 'llamacpp', 'llama3.2:latest', False); wait(300)
    t0 = time.time(); invoke(ab4, 'send', 'Yalnızca TAMAM yaz.')
    check(until(lambda: not ab4.property('busy'), 180), 'live /v1 llama3.2: finished')
    print('live /v1 llama3.2 reply', repr(ab4.property('response')), 'error', repr(ab4.property('error')), 'note', repr(ab4.property('note')), round(time.time() - t0, 1), 's')
    check(bool(ab4.property('response').strip()) and not ab4.property('error'), 'live /v1 llama3.2: reply, no error')
    t0 = time.time(); invoke(ab4, 'send', 'Wi-Fi bağlantımın durumunu yerel teşhis aracıyla kontrol et.')
    check(until(lambda: not ab4.property('busy'), 240), 'live /v1 tools: finished')
    print('live /v1 tools: toolCount', ab4.property('toolCount'), 'reply', repr(ab4.property('response')[:160]), 'error', repr(ab4.property('error')), 'note', repr(ab4.property('note')), round(time.time() - t0, 1), 's')
    check(not ab4.property('error') and bool(ab4.property('response').strip()), 'live /v1 tools: reply, no error')
    invoke(ab4, 'newChat'); invoke(ab4, 'selectServer', 'llamacpp', 'qwen3.5:4b', False); wait(300)
    t0 = time.time(); invoke(ab4, 'send', 'Yalnızca TAMAM yaz.')
    check(until(lambda: not ab4.property('busy'), 240), 'live /v1 qwen3.5: finished')
    print('live /v1 qwen3.5 reply', repr(ab4.property('response')), 'error', repr(ab4.property('error')), 'note', repr(ab4.property('note')), round(time.time() - t0, 1), 's')
    check(bool(ab4.property('response').strip()) and not ab4.property('error') and 'uzunluk' not in ab4.property('note'), 'live /v1 qwen3.5: thinking off, reply')
    post('/api/generate', {'model': 'qwen3.5:4b', 'keep_alive': 0}); post('/api/generate', {'model': 'llama3.2:latest', 'keep_alive': 0})

bad = [m for m in msgs if not m.startswith(('ACT', 'QUERY', 'SETRADIO')) and 'status 0' not in m and 'Connection refused' not in m]
print('\n'.join(sorted(set(bad))[:40]) or 'NO QML MESSAGES')
shutil.rmtree(store_dir, ignore_errors=True)
print('FAILED: ' + '; '.join(fails) if fails else 'ALL CHAT CHECKS PASSED')
sys.exit(1 if fails or bad else 0)
