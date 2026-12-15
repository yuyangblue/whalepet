# -*- coding: utf-8 -*-
"""鲸鱼娘 · 本地静态资源服务（v193 从 main.py 拆出）。

只监听 127.0.0.1。不用 file:// 是因为 WebView2 会拦模型文件读取；
必须用 ThreadingTCPServer，避免空闲 keep-alive 连接占死单线程服务。
"""
import threading


def start_local_server(base_dir, logger=None, preferred_port=18761):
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

        def do_GET(self):
            _log('GET %s' % self.path)
            super().do_GET()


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
