# -*- coding: utf-8 -*-
"""糯米 · 独立学习平台（v247，阶段 2）

一个独立的桌面窗口（可由桌宠按钮拉起、也可桌面快捷方式单独打开，
桌宠不在时也能独立运行）。与桌宠共用同一份 domain.db：

- 读：GET /api/study/state（6 大模块完整数据）
- 写：POST /api/study/apply（全部汇聚到 DomainService.apply，幂等/域版本/回执）

启动方式：
    python main.py --study          # 桌宠 exe 带 --study 参数进入本模式
    python study_platform.py        # 源码直接跑，便于调试
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path


def _res_dir():
    meipass = getattr(sys, "_MEIPASS", None)
    return Path(meipass) if meipass else Path(__file__).resolve().parent.parent


BASE = _res_dir()


def _app_dir() -> Path:
    """与 main.py 完全一致的存档目录约定，保证双进程共享同一份 domain.db。"""
    if getattr(sys, 'frozen', False):
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / 'portable.mode').exists():
            return exe_dir / 'data'
        return Path(os.environ.get('APPDATA') or Path.home()) / 'WhalePet'
    return Path(os.environ.get('APPDATA') or Path.home()) / 'WhalePet'


def read_shared_data(app_dir):
    """独立进程也读一下共享的 data.json，拿到 week1 / whuTerm 这些周次信息。"""
    try:
        p = Path(app_dir) / 'data.json'
        if p.exists():
            d = json.loads(p.read_text(encoding='utf-8'))
            return d if isinstance(d, dict) else {}
    except Exception:
        pass
    return {}


def create_study_hub(app_dir=None):
    """创建不依赖窗口的学习后端，供 pywebview 与 headless sidecar 共用。"""
    from domain import study_hub
    from domain.domain_store import DomainStore
    from domain.domain_service import DomainService

    app_dir = Path(app_dir).resolve() if app_dir else _app_dir()
    app_dir.mkdir(parents=True, exist_ok=True)
    store = DomainStore(app_dir / 'domain.db', data_path=app_dir / 'data.json')
    svc = DomainService(store, data_provider=lambda: read_shared_data(app_dir))
    hub = study_hub.StudyHub(svc, app_dir)
    return store, svc, hub


def main():
    import webview
    from core import static_server

    store, svc, hub = create_study_hub()
    port = static_server.start_local_server(BASE, api_handler=hub.handle, preferred_port=18761)
    hub.port = port
    # v250：入口必须把本机 token 带进 URL，否则 study.js 请求 /api/study/* 会被 401 拦下提示「需要本机 token」
    url = 'http://127.0.0.1:%d/study.html?token=%s&v=%d' % (port, hub.token, int(time.time()))

    win = webview.create_window('糯米 · 学习平台', url=url, width=1160, height=780,
                                min_size=(860, 620), resizable=True, frameless=False,
                                background_color='#f5f8ff', text_select=True)
    _dbg = lambda m: None
    threading.Thread(target=lambda: (time.sleep(0.6),
        webview.windows and _dbg('study platform ready')), daemon=True).start()
    webview.start(debug=False, gui='edgechromium', private_mode=False,
                  storage_path=str(app_dir / 'study_wv2'))


if __name__ == '__main__':
    main()
