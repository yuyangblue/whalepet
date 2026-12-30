# -*- coding: utf-8 -*-
"""sidecar HTTP 请求体上限测试：超出返回 413、正常小请求 200。"""
import json
import socket

from core.static_server import MAX_API_BODY, start_local_server

def _start(tmp_path, port_hint):
    def handler(method, path, body, headers, query):
        return (200, 'application/json; charset=utf-8',
                json.dumps({'ok': True, 'len': len(body)}).encode('utf-8'))

    return start_local_server(tmp_path, api_handler=handler,
                              api_prefixes=('/api/study/',), preferred_port=port_hint)


def _send(port, content_length, body=b''):
    sock = socket.create_connection(('127.0.0.1', port), timeout=5)
    head = ('POST /api/study/x HTTP/1.0\r\nHost: 127.0.0.1\r\n'
            'Content-Length: %d\r\n\r\n' % content_length).encode('ascii')
    sock.sendall(head + body)
    data = sock.recv(400)
    sock.close()
    return data.split(b'\r\n', 1)[0]


def test_body_limit_returns_413(tmp_path):
    port = _start(tmp_path, 19099)
    status_line = _send(port, MAX_API_BODY + 1)
    assert b'413' in status_line


def test_small_body_ok(tmp_path):
    port = _start(tmp_path, 19130)
    body = b'{"x":1}'
    status_line = _send(port, len(body), body)
    assert b'200' in status_line


def _raw(port, request):
    sock = socket.create_connection(('127.0.0.1', port), timeout=5)
    sock.sendall(request)
    data = b''
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
    except socket.timeout:
        pass
    sock.close()
    return data


def test_readonly_token_get_allowed_post_forbidden_and_cors_scoped(tmp_path):
    seen = []

    def handler(method, path, body, headers, query):
        seen.append((method, headers.get('X-Study-Token')))
        return (200, 'application/json; charset=utf-8', b'{"ok":true}')

    port = start_local_server(tmp_path, api_handler=handler,
                              api_prefixes=('/api/study/',), preferred_port=19142,
                              readonly_token='ro-token', api_token='full-token')
    ok = _raw(port, (b'GET /api/study/ping HTTP/1.0\r\nHost: 127.0.0.1\r\n'
                     b'X-Study-Token: ro-token\r\nOrigin: http://evil.example\r\n\r\n'))
    assert b'200' in ok.split(b'\r\n', 1)[0]
    assert b'Access-Control-Allow-Origin: *' not in ok
    assert seen[-1] == ('GET', 'full-token')

    tauri = _raw(port, (b'GET /api/study/ping HTTP/1.0\r\nHost: 127.0.0.1\r\n'
                        b'X-Study-Token: full-token\r\nOrigin: http://tauri.localhost\r\n\r\n'))
    assert b'Access-Control-Allow-Origin: http://tauri.localhost' in tauri
    assert b'Access-Control-Allow-Origin: *' not in tauri

    denied = _raw(port, (b'POST /api/study/apply HTTP/1.0\r\nHost: 127.0.0.1\r\n'
                         b'X-Study-Token: ro-token\r\nContent-Length: 2\r\n\r\n{}'))
    assert b'403' in denied.split(b'\r\n', 1)[0]
    assert b'E_READONLY_TOKEN' in denied
