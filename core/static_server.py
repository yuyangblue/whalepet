# -*- coding: utf-8 -*-

"""鲸鱼娘 · 本地静态资源服务（v193 从 main.py 拆出，v246 支持学习平台 API / MCP）。

只监听 127.0.0.1。不用 file:// 是因为 WebView2 会拦模型文件读取；
必须用 ThreadingTCPServer，避免空闲 keep-alive 连接占死单线程服务。
v246：可挂一个 api_handler，把 /api/study/*、/api/chat/* 和 /mcp 交给本机 API，
其余路径照旧走静态文件——同一个端口，不多开服务。
"""
import hmac
import json
import threading
from urllib.parse import parse_qs, unquote, urlparse

from core.local_api import extract_token

MAX_API_BODY = 32 * 1024 * 1024

# R6：静态服务只供前端页面/资源使用，绝不把存档、数据库、密钥、导出包直接暴露出去。
_BLOCKED_DIRS = frozenset({
    'exports', 'diagnostics', 'backups', 'update', '__pycache__',
    '.git', '.codebuddy', '.security', '_internal',
})
_BLOCKED_FILES = frozenset({
    'data.json', 'plugins.json', 'approvals.json', 'files.json', 'state.json',
    'bg_state.json', 'bg_runs.json', 'pending_actions.json', 'usage.json',
    'chatkey.bin', 'plugins_secret.bin', 'domain.db', 'chat.db',
    'debug.log', 'debug.log.1', 'whalepet.spec', 'study_sidecar.spec',
})
_BLOCKED_EXTS = ('.py', '.pyc', '.db', '.bin', '.log', '.zip', '.exe', '.spec', '.md')


def static_allowed(path):
    """静态路径白名单判断：拒绝敏感文件、隐藏目录与导出目录。"""
    decoded = unquote(str(path or '/')).replace('\\', '/')
    parts = [p for p in decoded.split('/') if p]
    for part in parts:
        lower = part.lower()
        if part in ('.', '..') or lower.startswith('.') or lower in _BLOCKED_DIRS:
            return False
        if lower in _BLOCKED_FILES:
            return False
    if parts and parts[-1].lower().endswith(_BLOCKED_EXTS):
        return False
    return True


def start_local_server(base_dir, logger=None, preferred_port=18761, api_handler=None,
                       api_prefixes=("/api/study/",), readonly_token=None, api_token=None):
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

        def setup(self):
            super().setup()
            try:
                self.connection.settimeout(30)
            except Exception:
                pass

        def log_message(self, *args):
            pass

        def _cors(self):
            # R6：只允许本机 origin / Tauri 壳，不再 `*` 放开给任意网页。
            origin = str(self.headers.get('Origin') or '').strip()
            allowed = (
                origin.startswith('http://127.0.0.1:')
                or origin.startswith('http://localhost:')
                or origin in ('tauri://localhost', 'http://tauri.localhost',
                              'https://tauri.localhost', 'null')
                or not origin
            )
            if allowed and origin:
                self.send_header('Access-Control-Allow-Origin', origin)
                self.send_header('Vary', 'Origin')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Study-Token, Authorization')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')

        def _api(self, method):
            if api_handler is None:
                return False
            raw = self.path or '/'
            path = urlparse(raw).path
            prefixes = tuple(api_prefixes or ())
            if not (path == '/mcp' or any(path.startswith(prefix) for prefix in prefixes)):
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
            if n > MAX_API_BODY:
                payload = json.dumps({
                    'ok': False, 'code': 'E_TOO_LARGE',
                    'err': '请求体过大（上限 %d MB）' % (MAX_API_BODY // (1024 * 1024)),
                }, ensure_ascii=False).encode('utf-8')
                self.send_response(413)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(payload)))
                self._cors()
                self.end_headers()
                self.wfile.write(payload)
                return True
            body = self.rfile.read(n) if n > 0 else b''
            headers = dict(self.headers.items())
            query = dict(query)
            # R6：只读 token 只能 GET；合法时把凭据归一成主 token 交给各业务 Hub 校验。
            if readonly_token and extract_token(headers, query) == str(readonly_token):
                if method != 'GET':
                    payload = json.dumps({
                        'ok': False, 'code': 'E_READONLY_TOKEN',
                        'err': '只读 token 不能执行写操作',
                    }, ensure_ascii=False).encode('utf-8')
                    self.send_response(403)
                    self.send_header('Content-Type', 'application/json; charset=utf-8')
                    self.send_header('Content-Length', str(len(payload)))
                    self._cors()
                    self.end_headers()
                    self.wfile.write(payload)
                    return True
                if api_token:
                    found_header = False
                    for hk in list(headers):
                        if str(hk).lower() in ('x-study-token', 'authorization'):
                            if not found_header:
                                headers[hk] = str(api_token)
                                found_header = True
                            else:
                                del headers[hk]
                    if not found_header:
                        headers['X-Study-Token'] = str(api_token)
                    query.pop('token', None)
            try:
                status, ctype, data = api_handler(method, path, body, headers, query)
            except Exception as e:
                _log('api error: %r' % e)
                status = 500
                ctype = 'application/json; charset=utf-8'
                data = json.dumps({'ok': False, 'err': '内部错误，请稍后重试'},
                                  ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', ctype)
            self.send_header('Cache-Control', 'no-store')
            self._cors()
            if isinstance(data, (bytes, bytearray)):
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                if data:
                    self.wfile.write(data)
            else:
                # 流式响应（生成器/可迭代）：HTTP/1.0 close-delimited，逐块 flush。
                self.send_header('Connection', 'close')
                self.end_headers()
                try:
                    for chunk in data:
                        if isinstance(chunk, str):
                            chunk = chunk.encode('utf-8')
                        if chunk:
                            self.wfile.write(chunk)
                            self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
            return True

        def send_head(self):
            path = urlparse(self.path or '/').path
            if not static_allowed(path):
                self.send_error(403, 'Forbidden')
                return None
            return super().send_head()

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
