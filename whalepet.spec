# -*- mode: python ; coding: utf-8 -*-
"""鲸鱼娘桌宠 · PyInstaller 打包配置

产物：dist/鲸鱼娘/鲸鱼娘.exe（onedir 模式，启动快、资源不会解压到临时目录）

为什么要 onedir 而不是 onefile：
- onefile 每次启动都要把 5MB 素材解压到 %TEMP%，冷启动要 3~5 秒
- onedir 直接读磁盘，秒开

assets/ 必须整个带进 _internal/assets，因为页面用相对路径
（assets/model/c_0120.model3.json）去取模型。
"""
import os
import sys
from pathlib import Path

BASE = Path(os.path.abspath(SPECPATH))

block_cipher = None


def _runtime_dlls():
    """收集 conda 版 Python 放在 Library\\bin 的运行时 DLL。

    v280 修复：构建机上用的是 conda 环境（D:\anaconda\envs\...）的 Python 3.13，
    未激活环境时 PyInstaller 扫不到 Library\\bin，ffi.dll / libbz2.dll /
    libexpat.dll / liblzma.dll 没进包，启动 import ctypes 就报
    「DLL load failed while importing _ctypes: 找不到指定的模块」。
    官方 python.org 发行版这些 DLL 一般会被自动收集，这里找不到就跳过。
    """
    roots = [
        Path(sys.base_prefix) / "Library" / "bin",
        Path(sys.prefix) / "Library" / "bin",
        Path(sys.base_prefix) / "DLLs",
        Path(sys.base_prefix),
    ]
    out = []
    for name in ("ffi.dll", "libbz2.dll", "libexpat.dll", "liblzma.dll",
                 "libffi-8.dll", "libffi-7.dll"):
        for root in roots:
            p = root / name
            if p.exists():
                out.append((str(p), "."))
                break
    return out


a = Analysis(
    [str(BASE / "main.py")],
    pathex=[str(BASE)],
    binaries=_runtime_dlls(),
    datas=[
        # 整个前端 + 模型 + 第三方库，保持目录结构
        (str(BASE / "assets"), "assets"),
        (str(BASE / "index.html"), "."),
        (str(BASE / "style.css"), "."),
        (str(BASE / "pure.js"), "."),
        (str(BASE / "app.js"), "."),
        # v237：静态数据表从 app.js 抽出，需随包加载
        (str(BASE / "data.js"), "."),
        # v247：独立学习平台入口与前端（--study 参数启动独立窗口，共享 domain.db）
        (str(BASE / "study_platform.py"), "."),
        (str(BASE / "study.html"), "."),
        (str(BASE / "theme.css"), "."),
        (str(BASE / "study.css"), "."),
        (str(BASE / "study.js"), "."),
        (str(BASE / "study"), "study"),
        (str(BASE / "study_skill.md"), "."),
        # v169：Vue 消息流构建产物，独立目录随包离线加载
        (str(BASE / "webui"), "webui"),
        # 内置能力包（v128）：QQ / 微信消息桥，运行时按用户勾选加载
        (str(BASE / "plugins"), "plugins"),
        (str(BASE / "AUTHORS.md"), "."),
        (str(BASE / "NOTICE.md"), "."),
    ],
    hiddenimports=[
        "webview.platforms.edgechromium",
        "webview.platforms.winforms",
        "schedule_import",
        "chat_store",
        "action_center",
        "domain_store",
        "domain_service",
        "attach_store",
        "doc_read",
        # v193：从 main.py 拆出的四个子系统（顶层 import 已能静态分析，这里按本仓约定显式列全）
        "updater",
        "static_server",
        "study_hub",
        "study_platform",
        "whu_bridge",
        "jwgl_import",
        "diagnostics",
        "export_all",
        "pypdf",
        "plugins",
        "whu_import",
        "pystray._win32",
        "PIL._tkinter_finder",
        # v241：AI 每日签到插件运行时动态加载 Crypto / websocket
        "Crypto.Cipher.AES",
        "Crypto.Util.Padding",
        "websocket",
        # Windows 宿主与标准库依赖，按本仓约定显式列全
        "ctypes", "ctypes.wintypes", "datetime", "functools", "hashlib",
        "html", "html.parser", "http.server", "json", "pathlib", "re",
        "shutil", "socketserver", "subprocess", "tempfile", "threading",
        "time", "urllib.error", "urllib.parse", "urllib.request",
        "winreg", "winsound", "zipfile", "marshal",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "unittest", "pydoc_data", "test",
        "numpy", "scipy", "pandas", "matplotlib",
        # v207：字体子集化只在构建期使用，运行时读静态 woff2，无需这些库
        "fontTools", "brotli", "lxml",
        # PIL 只用来读托盘图标（PNG/ICO），这些图像插件用不上：
        # _avif 一个就 7.7MB。Pillow 导入插件失败会自动跳过，不影响功能。
        "PIL._avif", "PIL._webp", "PIL._imagingcms", "PIL._imagingtk",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# 兜底剔除：excludes 管模块图，这里再按产物名过滤一遍，
# 防止 hook 直接当二进制/数据收进来（Python.Runtime.xml 是 185KB 的 API 文档）。
def _slim(entries):
    out = []
    for e in entries:
        dest = e[0].replace("/", os.sep).lower()
        if dest.startswith(("pil" + os.sep + "_avif", "pil" + os.sep + "_webp",
                            "pil" + os.sep + "_imagingcms", "pil" + os.sep + "_imagingtk")):
            continue
        if dest.endswith("python.runtime.xml"):
            continue
        out.append(e)
    return out

a.binaries = _slim(a.binaries)
a.datas = _slim(a.datas)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="鲸鱼娘",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # 无黑框
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(BASE / "assets" / "model" / "icon.png"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="鲸鱼娘",
)

