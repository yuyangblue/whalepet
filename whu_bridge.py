# -*- coding: utf-8 -*-
"""鲸鱼娘 · 武大课表本地接收桥（v193 从 main.py 拆出）。

只给本机浏览器扩展/油猴脚本 POST 课表 JSON：Origin 白名单、体积上限、
字段白名单清洗，收到后通知前端经 js_api 取走。不联网、不写盘。
"""
import json
import re
import threading
import time


WHU_BRIDGE_PORT = 17861
WHU_ALLOW_HOSTS = ('jwgl.whu.edu.cn', '127.0.0.1', 'localhost')
_WHU_INBOX = {}
_WHU_BRIDGE_PORT = 0

def _whu_sanitize(data):
    '''白名单式清洗：只留课表字段，别的一概丢掉。'''

    if not isinstance(data, dict):
        return
    def s(v, n=80):
        return str(v if v is not None else '')[:n].strip()

    term = data.get('term') if isinstance(data.get('term'), dict) else {}
    items = data.get('items') if isinstance(data.get('items'), list) else []
    out = []
    for it in items[:500]:
        if not isinstance(it, dict):
            continue
        try:
            day = int(it.get('day') or 0)
        except Exception:
            day = 0
        out.append({'name': s(it.get('name'), 60), 'day': day, 'periodText': s(it.get('periodText'), 20), 'weekText': s(it.get('weekText'), 60), 'place': s(it.get('place'), 80), 'teacher': s(it.get('teacher'), 30), 'adjust': bool(it.get('adjust')), 'noTime': bool(it.get('noTime')), 'raw': s(it.get('raw'), 80)})
        continue
    return {'v': 1, 'source': 'whu-jwgl', 'term': {'label': s(term.get('label'), 40), 'year': s(term.get('year'), 12), 'half': s(term.get('half'), 4)}, 'items': out, 'at': time.strftime('%Y-%m-%dT%H:%M:%S')}

def start_whu_bridge(app_api, pref=WHU_BRIDGE_PORT, logger=None):
    '''起一条只给本地浏览器用的接收口。返回实际端口（失败返回 0）。'''
    def _dbg(m):
        if logger:
            try:
                logger(m)
            except Exception:
                pass

    global _WHU_BRIDGE_PORT
    import http.server
    import socketserver
    def _notify():
        """让前端自己来取（不在 HTTP 线程里拼 JS 字符串，避免转义问题）。"""
        win = getattr(app_api, '_window', None)
        if win is None:
            return
        for _ in range(6):
            try:
                win.evaluate_js("window.__whuIncoming&&window.__whuIncoming();1")
                return
            except Exception:
                time.sleep(0.4)

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *a):
            pass

        def _origin_ok(self):
            o = (self.headers.get('Origin') or '').strip()
            if not o or o == 'null':
                return True
            host = re.sub('^https?://', '', o).split('/')[0].split(':')[0].lower()
            return host in WHU_ALLOW_HOSTS

        def _cors(self):
            o = (self.headers.get('Origin') or '').strip()
            if o and o != 'null':
                self.send_header('Access-Control-Allow-Origin', o)
                self.send_header('Vary', 'Origin')
            else:
                self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'content-type')
            self.send_header('Access-Control-Allow-Private-Network', 'true')
            self.send_header('Access-Control-Max-Age', '600')

        def _json(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self._cors()
            self.end_headers()
            try:
                self.wfile.write(body)
                return
            except Exception:
                return

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header('Content-Length', '0')
            self._cors()
            self.end_headers()

        def do_GET(self):
            if self.path.split('?')[0] in ('/whu/ping', '/ping'):
                self._json(200, {'ok': True, 'app': '鲸鱼娘', 'bridge': 'whu', 'ver': 99, 'inbox': bool(_WHU_INBOX)})
                return
            self._json(404, {'ok': False, 'err': 'not found'})

        def do_POST(self):
            if self.path.split('?')[0] not in ('/whu/schedule', '/schedule'):
                return self._json(404, {'ok': False, 'err': 'not found'})
            if not self._origin_ok():
                _dbg(f'[whu] reject origin {self.headers.get('Origin')!s}')
                return self._json(403, {'ok': False, 'err': 'origin not allowed'})
            try:
                n = int(self.headers.get('Content-Length') or 0)
            except Exception:
                n = 0
            if n <= 0 or n > 2000000:
                return self._json(413, {'ok': False, 'err': 'bad length'})
            try:
                raw = self.rfile.read(n)
                data = json.loads(raw.decode('utf-8'))
            except Exception as e:
                _dbg(f'[whu] bad json {e!r}')
                return self._json(400, {'ok': False, 'err': 'bad json'})
            clean = _whu_sanitize(data)
            if not clean or not clean.get('items'):
                return self._json(400, {'ok': False, 'err': 'no items'})
            _WHU_INBOX.clear()
            _WHU_INBOX.update(clean)
            _dbg('[whu] inbox items=%d term=%s' % (len(clean['items']), clean['term'].get('label')))
            self._json(200, {'ok': True, 'n': len(clean['items'])})
            threading.Thread(target=_notify, daemon=True).start()


    handler = H
    httpd = None
    port = pref
    for cand in (pref,) + tuple(range(pref + 1, pref + 30)):
        try:
            httpd = socketserver.ThreadingTCPServer(('127.0.0.1', cand), handler)
            port = cand
            break
        except OSError:
            continue
    if httpd is None:
        _dbg('[whu] bridge bind failed')
        return 0
    httpd.allow_reuse_address = True
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    _WHU_BRIDGE_PORT = port
    _dbg('[whu] bridge on 127.0.0.1:%d' % port)
    return port


def port():
    """实际绑定端口；没起来时为 0。"""
    return _WHU_BRIDGE_PORT


def running():
    return bool(_WHU_BRIDGE_PORT)


def notify(app_api, tries=8):
    """让前端自己来取 inbox（只在 UI 线程里拼一句固定 JS，避免转义问题）。"""
    win = getattr(app_api, "_window", None)
    if win is None:
        return
    for _ in range(tries):
        try:
            win.evaluate_js("window.__whuIncoming&&window.__whuIncoming();1")
            return
        except Exception:
            time.sleep(0.4)
