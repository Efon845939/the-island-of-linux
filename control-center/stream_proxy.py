"""Private loopback transport for native Qt playback; no pages or mutation API."""
import concurrent.futures
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import mimetypes
from pathlib import Path
import re
import secrets
import threading
from urllib.parse import urlsplit,parse_qs,unquote
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from PySide6.QtCore import QObject,Signal,Slot,QUrl

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

class MediaProxy(QObject):
    dispatch=Signal(object)
    def __init__(self,library):
        super().__init__(library);self.library=library;library._proxy=self;self.token=secrets.token_urlsafe(32)
        self.dispatch.connect(self._dispatch)
        owner=self
        class Handler(BaseHTTPRequestHandler):
            protocol_version='HTTP/1.1'
            def log_message(self,*args):pass
            def do_HEAD(self):self.do_GET(head=True)
            def finish_response(self,status,data=b'',kind='application/json',headers=None,head=False):
                self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(data)))
                self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' data:; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'")
                for key,value in (headers or {}).items():self.send_header(key,value)
                self.end_headers()
                if not head:self.wfile.write(data)
            def allowed(self):
                if self.headers.get('Host') not in [f'127.0.0.1:{owner.port}',f'localhost:{owner.port}']:return False
                origin=self.headers.get('Origin')
                if origin and origin not in [f'http://127.0.0.1:{owner.port}',f'http://localhost:{owner.port}']:return False
                ticket=parse_qs(urlsplit(self.path).query).get('ticket',[''])[0]
                return bool(ticket) and secrets.compare_digest(ticket,owner.token)
            def do_GET(self,head=False):
                if not self.allowed():self.finish_response(403,b'{}',head=head);return
                parsed=urlsplit(self.path);parts=parsed.path.strip('/').split('/')
                try:
                    if parts[0]=='stream' and len(parts)==2:
                        resource=owner.call('resource',{'id':parts[1],'type':parts[0],'track':parts[2] if len(parts)>2 else ''})
                        if not resource:self.finish_response(404,b'{}',head=head);return
                        if 'Range' in self.headers and not re.fullmatch(r'bytes=(\d*)-(\d*)',self.headers['Range']):
                            self.finish_response(416,b'{}',head=head);return
                        if resource.get('remote'):
                            request=Request(resource['remote'],headers={**resource['headers'],**({'Range':self.headers['Range']} if 'Range' in self.headers else {})},method='HEAD' if head else 'GET')
                            with build_opener(NoRedirect).open(request,timeout=15) as response:
                                self.send_response(response.status)
                                for key in ['Content-Type','Content-Length','Content-Range','Accept-Ranges']:
                                    value=response.headers.get(key)
                                    if value:self.send_header(key,value)
                                self.send_header('Cache-Control','no-store');self.end_headers()
                                if not head:
                                    while block:=response.read(128*1024):self.wfile.write(block)
                            return
                        path=Path(resource['path']);size=path.stat().st_size;start=0;end=size-1;status=200
                        if 'Range' in self.headers:
                            match=re.fullmatch(r'bytes=(\d*)-(\d*)',self.headers['Range'])
                            if not match or not any(match.groups()):self.finish_response(416,headers={'Content-Range':f'bytes */{size}'},head=head);return
                            a,b=match.groups()
                            if not a:start=max(0,size-int(b))
                            else:start=int(a);end=min(end,int(b)) if b else end
                            if start>=size or start>end:self.finish_response(416,headers={'Content-Range':f'bytes */{size}'},head=head);return
                            status=206
                        self.send_response(status);self.send_header('Content-Type',resource.get('mime') or mimetypes.guess_type(str(path))[0] or 'application/octet-stream');self.send_header('Content-Length',str(end-start+1));self.send_header('Accept-Ranges','bytes')
                        if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                        self.end_headers()
                        if not head:
                            with path.open('rb') as source:
                                source.seek(start);remaining=end-start+1
                                while remaining>0:
                                    block=source.read(min(128*1024,remaining))
                                    if not block:break
                                    self.wfile.write(block);remaining-=len(block)
                        return
                    self.finish_response(404,b'{}',head=head)
                except (BrokenPipeError,ConnectionResetError):pass
                except Exception:self.finish_response(502,b'{"error":"Medya okunamadi."}',head=head)
            def do_POST(self):self.finish_response(405,b'{}')
        self.handler=Handler;self.server=None;self.thread=None;self.port=0
    def start(self):
        if self.server is not None:return
        self.server=ThreadingHTTPServer(('127.0.0.1',0),self.handler)
        self.server.daemon_threads=True;self.port=self.server.server_port
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True,name='island-media-transport');self.thread.start()
    def stream_url(self,identifier):
        self.start()
        return f'http://127.0.0.1:{self.port}/stream/{identifier}?ticket={self.token}'
    def call(self,action,payload):
        future=concurrent.futures.Future();self.dispatch.emit((action,payload,future))
        try:return future.result(timeout=8)
        except TimeoutError:future.cancel();raise
    @Slot(object)
    def _dispatch(self,message):
        action,payload,future=message
        if future.cancelled():return
        try:future.set_result(self.handle(action,payload))
        except Exception as error:future.set_exception(error)
    def handle(self,action,p):
        lib=self.library
        if action=='resource':
            item=lib.entry(p['id'])
            if not item:return None
            if item['source']=='local':
                path=lib._local_path(QUrl(item['url']));return {'path':str(path)} if path else None
            if item['source']=='radio':return {'remote':item['url'],'headers':{}}
            if item['source']=='jellyfin' and lib._jellyfin and lib._jellyfin._token:
                url,headers=lib._jellyfin.stream(item);return {'remote':url,'headers':headers}
            return None
        raise ValueError('Unsupported transport request')
    def stop(self):
        if self.server:
            self.server.shutdown();self.server.server_close();self.server=None
