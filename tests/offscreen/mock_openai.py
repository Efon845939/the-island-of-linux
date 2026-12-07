# Small OpenAI-compatible mock server for chat_test.py. Test only: binds 127.0.0.1 on a free port,
# prints "PORT <n>", logs every request (path, headers, body) as JSON lines to --log.
#   python3 mock_openai.py --log FILE [--identity llamacpp] [--key KEY]
# POST /_mode {"mode": ...} picks the reply: text, slow, tools, reject_tools, nostream, notloaded, vision_reject.
import json, sys, time, argparse, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ap = argparse.ArgumentParser()
ap.add_argument('--log', required=True)
ap.add_argument('--identity', default='')
ap.add_argument('--key', default='')
ap.add_argument('--hang', action='store_true')   # accepts the connection, never answers in time
opt = ap.parse_args()
state = {'mode': 'text'}
lock = threading.Lock()

def chunk(delta=None, finish=None):
    return {'id': 'chatcmpl-mock', 'object': 'chat.completion.chunk', 'model': 'mock-chat',
            'choices': [{'index': 0, 'delta': delta or {}, 'finish_reason': finish}]}

class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    def log_message(self, *a): pass
    def record(self, body):
        with lock, open(opt.log, 'a') as f:
            f.write(json.dumps({'path': self.path, 'headers': {k.lower(): v for k, v in self.headers.items()}, 'body': body}) + '\n')
    def send_json(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data))); self.end_headers()
        self.wfile.write(data)
    def authorized(self):
        return not opt.key or self.headers.get('Authorization', '') == 'Bearer ' + opt.key
    def sse(self, parts, delay=0.05, first_delay=0.0):
        self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.send_header('Cache-Control', 'no-cache'); self.end_headers()
        if first_delay: time.sleep(first_delay)
        for p in parts:
            self.wfile.write(p.encode()); self.wfile.flush(); time.sleep(delay)
    def text_stream(self, text, first_delay=0.0):
        a = 'data: ' + json.dumps(chunk({'role': 'assistant', 'content': ''})) + '\n\n'
        mid = len(text) // 2
        b = 'data: ' + json.dumps(chunk({'content': text[:mid]})) + '\r\n\r\n'
        line = 'data: ' + json.dumps(chunk({'content': text[mid:]})) + '\n\n'
        # The last content line arrives in two pieces, cut in the middle of the JSON.
        c1, c2 = line[:25], line[25:]
        d = ': keep-alive comment\n\n' + 'data: ' + json.dumps(chunk({}, 'stop')) + '\n\n' + 'data: [DONE]\n\n'
        self.sse([a, b, c1, c2, d], first_delay=first_delay)
    def do_GET(self):
        self.record(None)
        if self.path == '/v1/models':
            if opt.hang: time.sleep(6); return
            if not self.authorized(): return self.send_json(401, {'error': {'message': 'Unauthorized', 'type': 'invalid_request_error'}})
            return self.send_json(200, {'object': 'list', 'data': [{'id': 'mock-chat', 'object': 'model'}, {'id': 'mock-chat-2', 'object': 'model'}, {'id': 'mock-embed-small', 'object': 'model'}]})
        if self.path == '/props' and opt.identity == 'llamacpp':
            return self.send_json(200, {'default_generation_settings': {'n_ctx': 4096}, 'modalities': {'vision': False}})
        self.send_json(404, {'error': {'message': 'Not found'}})
    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode()
        try: body = json.loads(raw)
        except Exception: body = raw
        if self.path == '/_mode':
            state['mode'] = body.get('mode', 'text'); return self.send_json(200, {'ok': True})
        self.record(body)
        if self.path != '/v1/chat/completions': return self.send_json(404, {'error': {'message': 'Not found'}})
        if not self.authorized(): return self.send_json(401, {'error': {'message': 'Unauthorized', 'type': 'invalid_request_error'}})
        mode = state['mode']; msgs = body.get('messages', [])
        if mode == 'text': return self.text_stream('Merhaba')
        if mode == 'slow': return self.text_stream('Geç geldim', first_delay=1.6)
        if mode == 'tools':
            if any(m.get('role') == 'tool' for m in msgs): return self.text_stream('Wi-Fi bağlı görünüyor.')
            parts = [
                'data: ' + json.dumps(chunk({'role': 'assistant', 'content': None, 'tool_calls': [{'index': 0, 'id': 'call_abc', 'type': 'function', 'function': {'name': 'collect_network_', 'arguments': ''}}]})) + '\n\n',
                'data: ' + json.dumps(chunk({'tool_calls': [{'index': 0, 'function': {'name': 'diagnostics', 'arguments': '{'}}]})) + '\n\n',
                'data: ' + json.dumps(chunk({'tool_calls': [{'index': 0, 'function': {'arguments': '}'}}]})) + '\n\n',
                'data: ' + json.dumps(chunk({}, 'tool_calls')) + '\n\n', 'data: [DONE]\n\n']
            return self.sse(parts)
        if mode == 'reject_tools':
            if 'tools' in body: return self.send_json(500, {'error': {'code': 500, 'message': 'tools param requires --jinja flag', 'type': 'server_error'}})
            return self.text_stream('Araçsız yanıt.')
        if mode == 'nostream':
            return self.send_json(200, {'id': 'x', 'object': 'chat.completion', 'model': 'mock-chat',
                                        'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'Tek parça yanıt.'}, 'finish_reason': 'stop'}]})
        if mode == 'notloaded':
            return self.send_json(400, {'error': {'message': 'No models loaded. Please load a model in the developer page or use the `lms load` command.'}})
        if mode == 'vision_reject':
            if 'image_url' in raw: return self.send_json(400, {'error': {'message': 'image input is not supported - hint: if this is unexpected, you may need to provide the mmproj'}})
            return self.text_stream('Görüntüsüz yanıt.')
        self.send_json(500, {'error': {'message': 'unknown mode'}})

srv = ThreadingHTTPServer(('127.0.0.1', 0), H)
print('PORT', srv.server_address[1], flush=True)
srv.serve_forever()
