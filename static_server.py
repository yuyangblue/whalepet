# -*- coding: utf-8 -*-

"""鲸鱼娘 · 本地静态资源服务（v193 从 main.py 拆出，v246 支持学习平台 API / MCP）。

只监听 127.0.0.1。不用 file:// 是因为 WebView2 会拦模型文件读取；
必须用 ThreadingTCPServer，避免空闲 keep-alive 连接占死单线程服务。
v246：可挂一个 api_handler，把 /api/study/* 和 /mcp 交给学习平台对外接口，
其余路径照旧走静态文件——同一个端口，不多开服务。
"""
import json
import threading
from urllib.parse import parse_qs, urlparse


def start_local_server(base_dir, logger=None, preferred_port=18761, api_handler=None):
    '''在本进程内起一个只监听 127.0.0.1 的静态服务。

    不用 file:// 是因为 WebView2 会拦掉模型文件（.moc3 / .json）的读取，
    而且不报错、只一直等待——表现就是角色永远不出现。

    必须用 ThreadingTCPServer + HTTP/1.1：
    单线程 TCPServer 会被 WebView2 预开的空闲 keep-alive 连接占死，
    后面所有请求（包括模型 .moc3）全部排队，表现同样是
    「面板正常、角色永远不出、也不报错」。已实测踩坑。
    '''

    def _log(msg):
        if logger:
            try:
                logger(msg)
            except Exception:
                pass

    import functools
    import http.server
    import socketserver
    class Quiet(http.server.SimpleHTTPRequestHandler):
        protocol_version = 'HTTP/1.0'
        def log_message(self, *args):
            pass

        def _cors(self):
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Study-Token, Authorization')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')

        def _api(self, method):
            if api_handler is None:
                return False
            raw = self.path or '/'
            path = urlparse(raw).path
            if not (path.startswith('/api/study/') or path == '/mcp'):
                return False
            if method == 'OPTIONS':
                self.send_response(204)
                self._cors()
                self.send_header('Content-Length', '0')
                self.end_headers()
                return True
            query = {k: (v[0] if v else '') for k, v in parse_qs(urlparse(raw).query).items()}
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                n = 0
            body = self.rfile.read(n) if n > 0 else b''
            try:
                status, ctype, data = api_handler(method, path, body,
                                                  dict(self.headers.items()), query)
            except Exception as e:
                status = 500
                ctype = 'application/json; charset=utf-8'
                data = json.dumps({'ok': False, 'err': str(e)[:120]}, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self._cors()
            self.end_headers()
            if data:
                self.wfile.write(data)
            return True

        def do_GET(self):
            # 查询串可能带学习接口 token，日志只保留路径。
            _log('GET %s' % urlparse(self.path or '/').path)
            if self._api('GET'):
                return
            super().do_GET()

        def do_POST(self):
            if self._api('POST'):
                return
            self.send_error(404)

        def do_OPTIONS(self):
            if self._api('OPTIONS'):
                return
            self.send_response(204)
            self._cors()
            self.send_header('Content-Length', '0')
            self.end_headers()

    handler = functools.partial(Quiet, directory=str(base_dir))
    port = preferred_port
    httpd = None
    for candidate in (port,) + tuple(range(port + 1, port + 20)):
        try:
            httpd = socketserver.ThreadingTCPServer(('127.0.0.1', candidate), handler)
            port = candidate
            break
        except OSError:
            continue
    if httpd is None:
        httpd = socketserver.ThreadingTCPServer(('127.0.0.1', 0), handler)
        port = httpd.server_address[1]
    httpd.allow_reuse_address = True
    httpd.daemon_threads = True
    _log('http fixed port=%d' % port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return port
