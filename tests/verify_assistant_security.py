# Assistant tool gating (security review wip-20261106/guvenlik-incelemesi.md: F8, F9, S1, card escapes, history 0600 call).
# The real AssistantBackend + OllamaView with the native stub, offscreen, in a private run folder. No real model:
# Ollama is a closed port or a small fake server in this process; nothing is sent to 127.0.0.1:11434.
#   QSG_RENDER_LOOP=basic QT_QPA_PLATFORM=offscreen PYTHONPATH=<pyside> python3 verify_assistant_security.py
import json, os, shutil, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen'); os.environ.setdefault('QT_QUICK_BACKEND', 'software'); os.environ.setdefault('QT_LOGGING_RULES', 'qml.debug=true')
tests = Path(__file__).resolve().parent
src = tests.parent/'com.arvin.dynamicisland/contents'
run = Path(tempfile.mkdtemp(prefix='island-security-'))
shutil.copytree(src/'ui', run/'ui', ignore=shutil.ignore_patterns('native')); shutil.copytree(src/'code', run/'code')
shutil.copytree(tests/'offscreen/native_stub', run/'ui/native'); shutil.copy(tests/'offscreen/ChatHarness.qml', run)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlEngine, QQmlComponent
from PySide6.QtQuick import QQuickWindow  # noqa: F401  (created windows wrap as QQuickWindow)
from PySide6.QtCore import QObject, QUrl, QEventLoop, QTimer, QMetaObject, Q_ARG, Q_RETURN_ARG, qInstallMessageHandler
msgs = []
qInstallMessageHandler(lambda k, c, m: msgs.append(m))
app = QGuiApplication([])
eng = QQmlEngine(); eng.addImportPath(str(tests/'offscreen/stubs')); eng.setOfflineStoragePath(str(run/'storage'))
fails = []
def check(ok, label):
    print(('PASS ' if ok else 'FAIL ') + label)
    if not ok: fails.append(label)
def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
def until(fn, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if fn(): return True
        wait(50)
    return fn()
def js(v): return v.toVariant() if hasattr(v, 'toVariant') else v
def invoke(obj, name, *args, ret=False):
    a = [Q_ARG('QVariant', x) for x in args]
    if ret: return js(QMetaObject.invokeMethod(obj, name, Q_RETURN_ARG('QVariant'), *a))
    QMetaObject.invokeMethod(obj, name, *a)

FAKE = {'proxy': True}
# Fake local servers: an Ollama /api/tags with cloud entries, and an OpenAI /v1/models that proxies hosted models.
class Fake(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    def log_message(self, *a): pass
    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        if self.path == '/api/tags':
            return self.reply(200, {'models': [{'name': 'qwen3.5:4b'}, {'name': 'gpt-oss:120b-cloud'}, {'name': 'kimi:cloud'},
                                               {'name': 'glm', 'remote_model': 'glm-4.6', 'remote_host': 'https://ollama.com'}, {'name': 'proxy', 'remote_model': 'x'}]})
        if self.path == '/v1/models':
            # LM Studio style publisher-prefixed ids are local; the owner tells a proxied hosted model apart.
            data = [{'id': 'local-q', 'owned_by': 'llamacpp'}, {'id': 'google/gemma-3-4b', 'owned_by': 'organization_owner'},
                    {'id': 'openai/gpt-oss-20b', 'owned_by': 'organization_owner'}, {'id': 'qwen/qwen3-4b', 'owned_by': 'organization_owner'}]
            if FAKE['proxy']: data.append({'id': 'openai/gpt-4o', 'owned_by': 'openai'})
            return self.reply(200, {'object': 'list', 'data': data})
        if self.path == '/props': return self.reply(200, {'modalities': {'vision': False}})
        if self.path == '/api/ps': return self.reply(200, {'models': []})
        self.reply(404, {'error': 'not found'})
    def do_POST(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self.reply(404, {'error': 'not here'})
fake = ThreadingHTTPServer(('127.0.0.1', 0), Fake); port = fake.server_address[1]
threading.Thread(target=fake.serve_forever, daemon=True).start()

c = QQmlComponent(eng, QUrl.fromLocalFile(str(run/'ChatHarness.qml')))
w = c.createWithInitialProperties({'baseUrl': 'http://127.0.0.1:9', 'startModel': ''})
if w is None: print('\n'.join(e.toString() for e in c.errors())); print('\n'.join(msgs)); sys.exit(1)
ab = w.findChild(QObject, 'backend'); view = w.findChild(QObject, 'chatView')
wait(300)
check(any(m == 'ACT chats harden ' or m.startswith('ACT chats harden') for m in msgs), 'start: the chat database is made private (harden call)')

# ---- F8: file intent needs a file word, a file name or a home path ----
no = ['okul wifi bağlanmıyor', 'Okuldaki ağa neden bağlanamıyorum?',
      'Onayladığım ağ işlemi uygulandı. Güncel yerel durumu yeniden oku ve sonucu kısaca açıkla. İşlemin tek başına okul bağlantısını çözdüğünü varsayma.',
      'qwen3.5 modeli nasıl?', 'Bu metni özetle: merhaba dünya', 'Matematik notum kaç olur?', 'Bunu değiştir', 'bir şey bul', 'e.g. örnek ver']
yes = ['Notlar klasöründeki dosyayı oku', 'liste.txt dosyasını düzenle', 'ödev.md içinde ne var?', '~/Notlar altına bak', 'DOSYAYI aç', 'Belgelerimi listele', 'notlarımı özetle', 'Masaüstüne yeni not ekle', 'sonuna yeni satır ekle', 'yeni bir python script oluştur']
check([t for t in no if invoke(ab, 'fileIntent', t, ret=True)] == [], 'no file intent: %r' % [t for t in no if invoke(ab, 'fileIntent', t, ret=True)])
check([t for t in yes if not invoke(ab, 'fileIntent', t, ret=True)] == [], 'file intent: %r' % [t for t in yes if not invoke(ab, 'fileIntent', t, ret=True)])

HOME_NOTLAR = str(Path.home() / 'Notlar')
# ---- S1 + F8 in send(): Ollama on a closed port, list not known yet ----
invoke(ab, 'newChat'); ab.setProperty('fileRoots', [HOME_NOTLAR])
ab.setProperty('model', 'qwen3.5:4b'); ab.setProperty('modelsKnown', False); ab.setProperty('models', [])
invoke(ab, 'send', 'liste.txt dosyasını oku')
check(not ab.property('turnFiles') and 'dosya araçları kapalı' in ab.property('note'), 'model list unknown: no file tools, said so (%r)' % ab.property('note'))
until(lambda: not ab.property('busy'), 5)
ab.setProperty('models', ['qwen3.5:4b']); ab.setProperty('modelsKnown', True)
invoke(ab, 'send', 'liste.txt dosyasını oku')
check(ab.property('turnFiles') and not ab.property('turnTools'), 'local Ollama model in its list: file tools on')
until(lambda: not ab.property('busy'), 5)
invoke(ab, 'send', 'Wi-Fi ayar dosyasını oku')
check(ab.property('turnTools') and not ab.property('turnFiles'), 'network turn (SSIDs, logs) never gets the file tools')
until(lambda: not ab.property('busy'), 5)
invoke(ab, 'sendAutomatic', 'liste.txt dosyasını oku')
check(not ab.property('turnFiles'), 'automatic turn never gets the file tools')
until(lambda: not ab.property('busy'), 5)
invoke(ab, 'send', 'okul wifi bağlanmıyor')
check(not ab.property('turnFiles') and ab.property('turnTools'), '"okul" opens no file tools')
until(lambda: not ab.property('busy'), 5)
for name in ['gpt-oss:120b-cloud', 'kimi:cloud', 'claude-sonnet-4', 'gemini-2.5-pro', 'gpt-4o', 'o3-mini']:
    ab.setProperty('models', ['qwen3.5:4b', name]); ab.setProperty('model', name)
    check(not invoke(ab, 'filesLocal', ret=True), 'remote model %s: file tools off' % name)
for name in ['qwen3.5:4b', 'gpt-oss:20b', 'llama3.2:latest', 'deepseek-r1:8b', 'mistral:7b', 'command-r:35b', 'gemma3:4b']:
    ab.setProperty('models', [name]); ab.setProperty('model', name)
    check(invoke(ab, 'filesLocal', ret=True), 'local model %s: file tools allowed' % name)
ab.setProperty('model', 'qwen3.5:4b'); ab.setProperty('models', ['qwen3.5:4b'])

# ---- F9: network tools only in network turns ----
ab.setProperty('turnFiles', True); ab.setProperty('turnTools', False); ab.setProperty('busy', True); ab.setProperty('working', [])
q0 = len([m for m in msgs if m.startswith('QUERY')])
ab.setProperty('calls', [{'function': {'name': 'collect_network_diagnostics', 'arguments': {}}}]); invoke(ab, 'processTool'); wait(100)
last = js(ab.property('working'))
check(len([m for m in msgs if m.startswith('QUERY')]) == q0 and last and 'tanımlı değil' in last[-1]['content'], 'files-only turn: collect_network_diagnostics refused')
ab.setProperty('working', []); ab.setProperty('busy', True)
ab.setProperty('calls', [{'function': {'name': 'propose_wifi_repair', 'arguments': {'action': 'wifi_on', 'reason': 'x'}}}]); invoke(ab, 'processTool'); wait(100)
check(not ab.property('pendingRepair'), 'files-only turn: propose_wifi_repair refused')
# ---- F10: old_text cap before the helper is started ----
ab.setProperty('working', []); ab.setProperty('busy', True)
ab.setProperty('calls', [{'function': {'name': 'propose_file_edit', 'arguments': {'path': 'a.txt', 'old_text': 'a' * 20001, 'new_text': 'b', 'reason': 'r'}}}])
invoke(ab, 'processTool'); wait(100)
last = js(ab.property('working'))
check(len([m for m in msgs if m.startswith('QUERY')]) == q0 and last and 'çok uzun' in last[-1]['content'], 'over-long old_text refused in QML')
ab.setProperty('busy', False); invoke(ab, 'cancel'); ab.setProperty('turnFiles', False)

# ---- Card escapes (OllamaView.shown) ----
cases = {'a‮b': 'a\\u202eb', 'r m': 'r\\u00a0m', 'x​y': 'x\\u200by', 'tag\U000e0041': 'tag\\u{e0041}', 'satır iki': 'satır\\u2028iki',
         'Türkçe ğüşıöç İ ❤️ 👍': 'Türkçe ğüşıöç İ ❤️ 👍', '+tam\tbuğday': '+tam\tbuğday'}
got = {k: invoke(view, 'shown', k, ret=True) for k in cases}
check(got == cases, 'card escapes: %r' % {k: v for k, v in got.items() if v != cases[k]})

w.close(); w.deleteLater(); wait(100)

# ---- S1: Ollama list drops cloud models; an OpenAI server that lists hosted models is a proxy ----
c2 = QQmlComponent(eng, QUrl.fromLocalFile(str(run/'ChatHarness.qml')))
w2 = c2.createWithInitialProperties({'baseUrl': 'http://127.0.0.1:%d' % port, 'startModel': '', 'testPorts': {'llamacpp': port, 'lmstudio': 9, 'jan': 9}})
ab2 = w2.findChild(QObject, 'backend')
check(until(lambda: bool(js(ab2.property('models'))), 5) and js(ab2.property('models')) == ['qwen3.5:4b'], 'Ollama: cloud and remote models left out (%r)' % js(ab2.property('models')))
invoke(ab2, 'detectServers')
st = lambda: js(ab2.property('serverState')).get('llamacpp', {})
check(until(lambda: st().get('identified'), 5) and st().get('cloud') is True, 'llama.cpp port listing openai/gpt-4o: marked as a cloud proxy %r' % st())
invoke(ab2, 'selectServer', 'llamacpp', 'local-q', False); wait(300)
ab2.setProperty('fileRoots', [HOME_NOTLAR])
check(ab2.property('model') == 'local-q' and not invoke(ab2, 'filesLocal', ret=True), 'proxy server: file tools off even for its local model')
FAKE['proxy'] = False; invoke(ab2, 'detectServers')
check(until(lambda: st().get('identified') and st().get('cloud') is False, 5), 'same server without the hosted model: not a proxy %r' % st())
for name in ['local-q', 'google/gemma-3-4b', 'openai/gpt-oss-20b', 'qwen/qwen3-4b']:
    invoke(ab2, 'selectServer', 'llamacpp', name, False); wait(200)
    check(ab2.property('model') == name and invoke(ab2, 'filesLocal', ret=True), 'identified local server, model %s: file tools allowed' % name)
s = js(ab2.property('serverState'))
s['llamacpp']['identified'] = False; ab2.setProperty('serverState', s)
check(not invoke(ab2, 'filesLocal', ret=True), 'unidentified OpenAI server (e.g. Jan): file tools off')
w2.close(); w2.deleteLater(); wait(100)
fake.shutdown()

bad = [m for m in msgs if not m.startswith(('ACT', 'QUERY', 'SETRADIO')) and 'status 0' not in m and 'Connection refused' not in m]
print('\n'.join(sorted(set(bad))[:40]) or 'NO QML MESSAGES')
shutil.rmtree(run, ignore_errors=True)
print('FAILED: ' + '; '.join(fails) if fails else 'ALL SECURITY CHECKS PASSED')
sys.exit(1 if fails or bad else 0)
