'''鲸鱼娘桌宠 · 主程序（源码重建版）

窗口层：pywebview（Windows 走系统 Edge WebView2）+ 透明无边框 + 置顶
托盘：pystray
素材：CC BY-NC-SA 4.0，仅限非商业自用，署名见 AUTHORS.md

v143：修小窗底栏重叠（输入气泡不再压住「今天」，窄窗自动换行）、今天/本周卡片可正常滚轮
翻页且不再触发角色缩放（缩放在打开面板后才生效）；独立聊天窗写回时合并 chatOld，
两个窗口交替发言也不再丢归档，清空后旧消息不会被合并复活；
v142：独立窗模型设置真正落盘（两个窗口同步接口地址/模型），专注结束交给主人选
「完成 / 再来一轮 / 稍后继续」不再自动勾待办；小窗加「本周」七天视图和「移到明天」；
聊天原文不再只留 60 条（旧记录留在本地，可搜可导出 Markdown）；周报能翻往期、
导出 Obsidian、备份与恢复课表/待办/专注；加「安静 / 普通 / 主动」陪伴档与免打扰时段；
v141：待办清得及时——今天勾掉的留一天（点错能取消），过夜/旧日期的自动归档成「完成数」
（周报照样算得出来），待办页给一个「清除已完成」；今天卡片加打卡区，
打卡任务列出连续天数，点一条就先打卡再开专注，也能顺手加一个打卡；
v140：学习搭子第一版——小窗「今天」列出下节课/最近截止/今天要做，点待办直接开始专注，
做完在小窗写一句回顾；周报按轮列出做了哪件事、花了多久、记了什么；
稳定性：定时任务重试沿用同一把钥匙（不再跨分钟重复计数），退出改成只走一次（关窗/托盘不再重复 destroy），
打包收成一个 build_release.py；
v139：修审查报告的五个问题——上下文压缩不再删原文（只留摘要和指针）、
定时任务跑失败不再记成成功（失败退钥匙、3 分钟后重试、卡片写原因）、
ICS 导入认 UTC 时区并把单次事件钉在当天、坏日期只跳那一条、
更新清单两条镜像真回退；
v138：放大聊天窗底部加状态栏——心情四维现读、思考模式、上下文自动压缩（旧对话压成摘要）；
「推荐说点什么」不再常驻，隔 3 小时没聊才摆出来；
v137：桌宠「更多」抽屉收成 4 行（周报/休息提醒/开机自启/更新），记忆、任务、文件、插件改从放大聊天窗的「更多设置」进；
v136：性格可调——称呼/语气/撒娇/自定义设定存进 data.json，面板可改，也能在对话里让她自己调；
v135：气泡滚轮被拿去缩放角色，长回复翻不下去——气泡自己吃掉滚轮并调高上限；
v134：小窗收起态把底栏从角色身上挪开（fitPet 扣掉底栏高度），角色整体上移；
v133：从 v130 打包产物里的字节码逐函数反汇编、按语义重写回真源码
（242 个 code object 与原始 pyc 逐指令一致，仅版本号与 __firstlineno__ 不同），
不再走 marshal 加载内核的启动器。改后端逻辑直接改这个文件。
'''

import base64
import ctypes
import ctypes.wintypes
import datetime
import functools
import hashlib
import html.parser
import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
import webview
try:
    import schedule_import
except Exception:
    schedule_import = None
try:
    import whu_import
except Exception:
    whu_import = None
try:
    import sticker_hub
except Exception:
    sticker_hub = None
try:
    from plugins import PluginHost
except Exception:
    PluginHost = None
from action_center import ActionCenter
from agent_tool_router import AgentToolRouter, PLUGIN_CONFIRM, UI_CONFIRM
import approval_policy
from proc_manager import ProcManager
import tool_catalog as tcatalog
try:
    from domain_service import DomainService, PY_KINDS as DOMAIN_PY_KINDS
except Exception:      # 老包没有这个模块时仍能起来，只是学习写入退回网页侧
    DomainService = None
    DOMAIN_PY_KINDS = ()
try:
    from domain_store import DomainStore, SPECS as DOMAIN_SPECS
except Exception:
    DomainStore = None
    DOMAIN_SPECS = {}
try:
    import attach_store
except Exception:      # 附件收件箱；缺了只影响拖文件，不影响别的
    attach_store = None
try:
    import doc_read
except Exception:      # 文档取字；缺了 file_read 仍能读纯文本
    doc_read = None
try:
    import diagnostics
except Exception:      # 诊断包模块；缺了不影响主程序，只禁用该入口
    diagnostics = None

# v193：更新器 / 静态服务 / WHU 接收桥 / 教务导入拆为独立模块（路径与日志在调用处注入）。
import updater
import static_server
import study_hub
import whu_bridge
import jwgl_import
from updater import (_install_dir, _ver_key, _url_mirrors,
                     _read_pkg_version, _pkg_root)
from whu_bridge import WHU_BRIDGE_PORT, _WHU_INBOX, start_whu_bridge
from jwgl_import import start_jwgl_import

def _res_dir() -> Path:
    """资源根目录。

    打包后（PyInstaller onedir）数据在 _internal 下，即 sys._MEIPASS；
    源码运行时就是 main.py 所在目录。
    """
    meipass = getattr(sys, "_MEIPASS", None)
    return Path(meipass) if meipass else Path(__file__).resolve().parent

BASE = _res_dir()
INDEX = BASE / 'index.html'
ICON = BASE / 'assets' / 'model' / 'icon.png'

def _app_dir() -> Path:
    """配置 / 存档目录。

    默认：%APPDATA%/WhalePet（按 Windows 用户隔离，装 Program Files 也能写）。
    便携版：exe 同目录放一个空的 `portable.mode` 文件，数据就改存 exe 旁边的
    `data/`——整个文件夹拷到别的电脑，待办、打卡、皮肤、窗口位置都跟着走。
    第一次切便携模式会把旧的用户目录数据复制过来，不会丢档。
    """
    if getattr(sys, 'frozen', False):
        exe_dir = Path(sys.executable).resolve().parent
        if (exe_dir / 'portable.mode').exists():
            d = exe_dir / 'data'
            try:
                d.mkdir(parents=True, exist_ok=True)
                if sys.platform == 'win32':
                    old_root = os.environ.get('APPDATA') or os.path.expanduser('~')
                else:
                    old_root = os.environ.get('XDG_CONFIG_HOME') or os.path.expanduser('~/.config')
                old = Path(old_root) / 'WhalePet'
                for name in ('data.json', 'state.json'):
                    src, dst = old / name, d / name
                    if src.exists() and not dst.exists():
                        try:
                            dst.write_bytes(src.read_bytes())
                        except Exception:
                            pass
            except Exception:
                pass
            return d
    if sys.platform == "win32":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        root = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    d = Path(root) / "WhalePet"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return d

STATE = _app_dir() / 'state.json'
MEM_FILE = _app_dir() / 'memory.md'
MEM_WRITE_LOCK = threading.Lock()
GOAL_FILE = _app_dir() / 'goals.json'
FILE_CFG = _app_dir() / 'files.json'
APPROVAL_CFG = _app_dir() / 'approvals.json'
USAGE_FILE = _app_dir() / 'usage.json'
USAGE_WRITE_LOCK = threading.Lock()
PENDING = {}
APPROVE_TTL = 900

# v237：计价表与用量落盘已抽到 pricing.py / usage_store.py，这里只留可变绑定和薄转发。
from pricing import (USAGE_PRICE, DEEPSEEK_PRICE, DEEPSEEK_ALIAS,
                     deepseek_peak as _pricing_peak,
                     deepseek_price as _pricing_ds_price,
                     usage_price as _pricing_usage_price)
from usage_store import UsageStore, merge_stream_usage as _store_merge_stream_usage

USAGE_KEEP_DAYS = 30
_USAGE_STORE = UsageStore(USAGE_FILE, USAGE_WRITE_LOCK, USAGE_KEEP_DAYS,
                          USAGE_PRICE, DEEPSEEK_PRICE, DEEPSEEK_ALIAS)


class _PageTextParser(html.parser.HTMLParser):
    """把网页正文抽成纯文本：丢掉脚本、样式、导航和表单，保留段落换行。"""

    SKIP = {'script', 'style', 'noscript', 'svg', 'nav', 'footer', 'header', 'form', 'aside'}
    BLOCK = {'p', 'div', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'section', 'article'}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.in_title = False
        self.title = ''
        self.meta = ''
        self.parts = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in self.SKIP:
            self.skip += 1
            return
        if tag == 'title':
            self.in_title = True
        if tag == 'meta':
            a = dict(attrs)
            if (a.get('name') or '').lower() == 'description' and a.get('content'):
                self.meta = str(a.get('content'))[:500]
        if tag in self.BLOCK:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in self.SKIP and self.skip:
            self.skip -= 1
            return
        if tag == 'title':
            self.in_title = False
        if tag in self.BLOCK:
            self.parts.append('\n')

    def handle_data(self, data):
        if self.skip:
            return
        if self.in_title:
            self.title += data
        else:
            self.parts.append(data)

    def text(self):
        raw = ''.join(self.parts).replace('\xa0', ' ')
        lines = [' '.join(x.split()) for x in raw.splitlines()]
        return '\n'.join([x for x in lines if x])


def _fetch_url_text(url, max_chars=6000, timeout=15):
    """抓一个 http(s) 链接的正文。只接受网页/纯文本，不碰 file:// 和本地路径。"""

    import urllib.parse
    import urllib.request
    u = str(url or '').strip()
    if not re.match(r'^https?://', u, re.I):
        raise ValueError('只支持 http/https 链接')
    req = urllib.request.Request(u, headers={
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36 WhalePet/' + APP_VERSION,
        'Accept': 'text/html,application/xhtml+xml,text/plain,application/json;q=0.9,*/*;q=0.5',
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.6',
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ctype = ''
        try:
            ctype = (r.headers.get_content_type() or '').lower()
        except Exception:
            ctype = str(r.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        raw = r.read(1500000)
        enc = 'utf-8'
        try:
            enc = r.headers.get_content_charset() or 'utf-8'
        except Exception:
            pass
    if ctype.startswith('image/') or ctype.startswith('audio/') or ctype.startswith('video/'):
        raise ValueError('这个链接是媒体文件，不是网页正文')
    text = raw.decode(enc, 'replace')
    title = ''
    if ctype in ('text/html', 'application/xhtml+xml') or '<html' in text[:2000].lower():
        p = _PageTextParser()
        try:
            p.feed(text)
        except Exception:
            pass
        body = p.text()
        title = ' '.join(p.title.split())[:160]
        if not body and p.meta:
            body = p.meta
    else:
        body = text.strip()
    body = re.sub(r'\n{3,}', '\n\n', body).strip()
    if len(body) < 40:
        raise ValueError('页面没有可读正文（可能需要登录或是脚本渲染）')
    return {'url': u, 'title': title, 'text': body[:max_chars], 'chars': len(body), 'type': ctype or 'text'}


TOOL_RESULT_LIMIT = 12000


def _chat_retry_delay(attempt, retry_after=None):
    '''指数退避 + 少量抖动；429 带 Retry-After 时尊重服务端但封顶 15 秒。'''
    import random
    try:
        ra = float(str(retry_after).strip()) if retry_after not in (None, '') else None
    except Exception:
        ra = None
    if ra is not None and ra >= 0:
        return min(15.0, ra)
    return min(8.0, (1.0 * (2 ** max(0, int(attempt)))) + random.uniform(0.0, 0.25))


def _http_error_text(e, limit=400):
    '''HTTPError 正文只读一次并缓存，避免外层错误处理再次 read 拿到空串。'''
    detail = getattr(e, '_wp_detail', None)
    if detail is None:
        try:
            detail = e.read().decode('utf-8', 'replace')[:limit]
        except Exception:
            detail = ''
        try:
            e._wp_detail = detail
        except Exception:
            pass
    return str(detail or '')


# v280：只有服务端明确说「不支持工具/函数调用」才降级；不再凭 tool/function/schema
# 等宽泛词或空 400 猜测，否则会把参数/消息格式错误误报成“这个模型只能聊天”。
_TOOL_NOT_SUPPORTED_HINTS = (
    '不支持工具', '不支持函数调用', '不支持函数', '不支持 tool', '不支持tool',
    '不支持 function', '不支持function', '不支持 tools', '不支持tools',
)
_TOOL_NOT_SUPPORTED_WORDS = (
    'not supported', 'not support', "doesn't support", 'does not support',
    'do not support', 'unsupported', '不支持', '无法调用',
)


def _classify_chat_http_error(e):
    '''区分「上下文超长」和「明确不支持工具」；不确定时返回空串交给外层报错。'''
    detail = _http_error_text(e).lower()
    if any(x in detail for x in (
            'context length', 'context_length', 'maximum context', 'too many tokens',
            'token limit', 'prompt is too long', 'input is too long', '上下文',
            '超过最大长度', '超过上下文', '太长')):
        return 'context'
    if any(x in detail for x in _TOOL_NOT_SUPPORTED_HINTS):
        return 'no_tools'
    if (any(w in detail for w in ('tool', 'function'))
            and any(w in detail for w in _TOOL_NOT_SUPPORTED_WORDS)):
        # 例：tools are not supported / tool calling not supported / does not support tool
        return 'no_tools'
    return ''


def _tool_result_content(res, limit=TOOL_RESULT_LIMIT):
    """把工具结果序列化成合法 JSON；超长时先裁正文和条目，绝不从中间截断。"""

    def dump(x):
        return json.dumps(x, ensure_ascii=False)

    text = dump(res)
    if len(text) <= limit:
        return text
    if not isinstance(res, dict):
        return dump({'ok': False, 'summary': '工具结果太大，已省略',
                     'truncated': True, 'type': type(res).__name__})
    out = json.loads(text)
    data = out.get('data')
    if isinstance(data, dict):
        items = data.get('items')
        if isinstance(items, list):
            for it in items:
                if not isinstance(it, dict):
                    continue
                if isinstance(it.get('excerpt'), str):
                    it['excerpt'] = it['excerpt'][:600]
                if isinstance(it.get('snippet'), str):
                    it['snippet'] = it['snippet'][:180]
            text = dump(out)
            if len(text) > limit and len(items) > 3:
                data['items'] = items[:3]
                text = dump(out)
            if len(text) > limit:
                for it in data.get('items') or []:
                    if isinstance(it, dict):
                        it.pop('excerpt', None)
                        it.pop('read_err', None)
                text = dump(out)
            if len(text) > limit:
                data['items'] = (data.get('items') or [])[:1]
                text = dump(out)
        if len(text) > limit and isinstance(data.get('text'), str):
            data['text'] = data['text'][:max(1000, limit // 3)]
            text = dump(out)
    if len(text) <= limit:
        return text
    return dump({'ok': bool(out.get('ok')), 'summary': str(out.get('summary') or '')[:200],
                 'truncated': True,
                 'note': '结果超过单次工具传输预算，正文已在条目层裁短；需要更多请缩小查询或分批读取。'})


# v240：弱模型/无工具轮会把工具调用写成文本标签，绝不能原样显示在聊天里。
_TEXTUAL_TOOL_TAG_RE = re.compile(
    r'<(tool|tool_call|function_call)\b[^>]*\bname\s*=\s*["\']([A-Za-z0-9_.-]+)["\'][^>]*>'
    r'([\s\S]*?)</\1\s*>'
    r'|<(tool|tool_call|function_call)\b[^>]*\bname\s*=\s*["\']([A-Za-z0-9_.-]+)["\'][^>]*/\s*>',
    re.I)
_TEXTUAL_TOOL_EXAMPLE_RE = re.compile(r'```|例如|比如|示例|语法|格式|标签|代码|参数怎么|调用方式')


def _textual_tool_calls(text):
    """解析正文里的 <tool name="xxx">{...}</tool> 伪调用。

    返回 (清理后的正文, [{name,args,valid}])。工具名没有下划线、或上下文带
    “例如/示例/代码/标签”等说明词的，不当作调用也不删，避免误伤正文。
    """
    raw = str(text or '')
    if not raw or '<' not in raw or _TEXTUAL_TOOL_EXAMPLE_RE.search(raw):
        return raw, []
    calls = []

    def repl(m):
        name = (m.group(2) or m.group(5) or '').strip()
        if '_' not in name:
            return m.group(0)
        body = (m.group(3) or '').strip()
        args, valid = {}, True
        if body:
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    args = parsed
                else:
                    valid = False
            except Exception:
                valid = False
        calls.append({'name': name, 'args': args, 'valid': valid})
        return ' '

    cleaned = _TEXTUAL_TOOL_TAG_RE.sub(repl, raw)
    if not calls:
        return raw, []
    cleaned = re.sub(r'[ \t]+\n', '\n', cleaned)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)
    cleaned = re.sub(r'[ \t]{2,}', ' ', cleaned).strip()
    return cleaned, calls


def _strip_textual_tool_calls(text):
    cleaned, _calls = _textual_tool_calls(text)
    return cleaned


# v242：对齐 Hermes Agent 对“preamble-then-stop”停顿的处理。
# 弱模型只回一句“好的，我去查一下/让我看看”就以 finish_reason=stop 结束时，
# 不能把空承诺直接显示给用户，也不能就此结束——要在同一次 Agent 循环里续推它真正调用工具。
_TOOL_PROMISE_RE = re.compile(
    r'^(?:稍等(?:一下)?|等一下|等我(?:一下)?|(?:让我|那我|我)?(?:先|再|这就|马上)?(?:去|来)?(?:帮你|给你|为你|帮我|给我)?)?'
    r'(?:我)?(?:先|再|这就|马上|去|来)?(?:帮你|给你|为你|帮我|给我)?'
    r'(?:查|看看|看一下|看下|看一眼|搜|找|打开|读|翻|确认|核实|处理|整理|记录|记一下|记下|改|写|设置|安排|发|检查|调用|试)'
)
_TOOL_PROMISE_DONE_RE = re.compile(
    r'已经|查到了?|查过了?|看过了?|看完了?|搜到了?|找到了?|读完了?|确认了|结果是|显示|发现|完成了|搞定了|完毕|成功|'
    r'没有找到|没找到|找不到|(?:查|看|搜|找|读|翻|试|检查|改|写|处理|确认|核实|记录|整理|发|安排|设置)'
    r'(?:了|过|到|完|好|清楚|明白|妥)|完成'
)
_TOOL_PROMISE_CLARIFY_RE = re.compile(r'^(?:我)?确认(?:一下|下)(?:你|您|是不是|是否)')
_TOOL_PROMISE_WAIT_RE = re.compile(
    r'^(?:稍等(?:一下)?|等一下|等我(?:一下)?|马上回来|马上就好|马上来|很快|别急|一会儿|好了?告诉你|马上告诉你)$'
)
# v245：没工具时模型会说“我得切到工具模式，才能把设置写进去，我这就去试试”；
# 这种计划/交接句不是答案，Agent 轮里若没真的调工具也要续推。
_TOOL_PROMISE_META_RE = re.compile(
    r'(?:切(?:到|换到|去)|进入|转(?:到|入)|换到).{0,8}(?:工具|Agent|执行)(?:模式|轮)?'
    r'|需要.{0,6}(?:工具|Agent)(?:模式|轮|协助|处理|才能|才可|才可以)'
    r'|(?:工具模式|带工具).{0,8}(?:才能|才可|才可以|才能把)'
    r'|才能.{0,12}(?:把.{0,10})?(?:设置|配置|修改|参数|权限|东西|这条).{0,8}(?:写进去|写进|改|加|设|保存)'
    r'|写进去'
    r'|我这就(?:去|来)?(?:试试|试一下|试看|处理|操作|设置|改|弄)'
)
_TOOL_PROMISE_PUNCT_RE = re.compile(r'[\s，,。.!！、:：；;~～-]+')
_TOOL_PROMISE_ACK_RE = re.compile(r'^(?:好的?|好嘞|嗯+|行|可以|没问题|收到|明白)[，,。.!！、:：\s]*')


def _promise_clause(s):
    p = _TOOL_PROMISE_ACK_RE.sub('', _TOOL_PROMISE_PUNCT_RE.sub('', str(s or '')))
    if not p:
        return False
    if _TOOL_PROMISE_CLARIFY_RE.match(p) or _TOOL_PROMISE_DONE_RE.search(p):
        return False
    return bool(_TOOL_PROMISE_RE.match(p))


def _looks_like_tool_promise(text):
    raw = str(text or '').strip()
    if not raw:
        return False
    t = _TOOL_PROMISE_ACK_RE.sub('', _TOOL_PROMISE_PUNCT_RE.sub('', raw))
    if not t or len(t) > 120:
        return False
    if _TOOL_PROMISE_CLARIFY_RE.match(t) or _TOOL_PROMISE_DONE_RE.search(t):
        return False
    if _TOOL_PROMISE_META_RE.search(t):
        return True
    if not _TOOL_PROMISE_RE.match(t):
        return False
    # 多分句时，除承诺句外若还带正常结论（如“让我看看，你今天没课”），说明已有结果。
    parts = [x.strip() for x in re.split(r'[，,。；;！!？?\n]+', raw) if x.strip()]
    if len(parts) <= 1:
        return True
    for p in parts:
        if _promise_clause(p):
            continue
        cp = _TOOL_PROMISE_PUNCT_RE.sub('', p)
        if _TOOL_PROMISE_WAIT_RE.match(cp):
            continue
        c = _TOOL_PROMISE_ACK_RE.sub('', cp)
        if not c:
            continue
        return False
    return True


def _tool_promise_nudge(progressive):
    tail = '如果当前工具列表里没有该工具，先调用 tool_describe 获取参数说明，下一步立即调用。' if progressive else ''
    return ('（系统校验，不是用户的新消息）你刚才只说了要去做，但没有发起任何工具调用。'
            '不要只描述计划或让用户干等：现在立刻调用合适的工具完成它。' + tail +
            '如果确实不需要工具，请直接给出完整最终答复。')


def _domain_value_empty(name, value):
    """按域类型判断一次提交是不是「清空」：list/map 看长度，blob 看 None/空容器/空串。"""
    spec = DOMAIN_SPECS.get(name) if isinstance(DOMAIN_SPECS, dict) else None
    kind = getattr(spec, 'kind', None)
    if kind == 'list':
        return not isinstance(value, list) or len(value) == 0
    if kind == 'map':
        return not isinstance(value, dict) or len(value) == 0
    if value is None:
        return True
    if isinstance(value, (str, list, dict)) and len(value) == 0:
        return True
    return False


def _new_run_id():
    return 'r%x' % int(time.time() * 1000)

def files_cfg():
    d = {'roots': [], 'vault': '', 'searx': 'http://127.0.0.1:8080', 'autoApprove': False,
         'deepseekSearch': True, 'searchKey': '', 'searchBase': ''}
    try:
        if FILE_CFG.exists():
            raw = json.loads(FILE_CFG.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                d.update({k: raw[k] for k in raw if k in d})
    except Exception:
        pass
    if not isinstance(d.get('roots'), list) or not d['roots']:
        d['roots'] = [str(Path.home() / 'Documents' / 'WhalePet')]
    d['roots'] = [str(x).strip() for x in d['roots'] if str(x).strip()]
    # v184：聊天附件收件箱永远可读，否则用户拖进来的文件会被白名单挡在外面
    if attach_store is not None:
        inbox = str(attach_store.inbox_root())
        if inbox not in d['roots']:
            d['roots'].append(inbox)
    d['searx'] = str(d.get('searx') or 'http://127.0.0.1:8080').strip()
    d['vault'] = str(d.get('vault') or '').strip()
    return d

def save_files_cfg(patch):
    d = files_cfg()
    if isinstance(patch, dict):
        for k in ('roots', 'vault', 'searx', 'autoApprove',
                  'deepseekSearch', 'searchKey', 'searchBase'):
            if k in patch:
                d[k] = patch[k]
        d['deepseekSearch'] = bool(d.get('deepseekSearch', True))
        d['searchKey'] = str(d.get('searchKey') or '').strip()
        d['searchBase'] = str(d.get('searchBase') or '').strip().rstrip('/')
    # 收件箱是运行时补的，别写进配置文件，免得用户删了还在
    if attach_store is not None and isinstance(d.get('roots'), list):
        inbox = str(attach_store.inbox_root())
        d['roots'] = [x for x in d['roots'] if str(x) != inbox]
    try:
        FILE_CFG.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE_CFG.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, FILE_CFG)
        return {'ok': True, 'cfg': d, 'path': str(FILE_CFG)}
    except Exception as e:
        return {'ok': False, 'err': str(e)[:150], 'cfg': d}

def _usage_load():
    _USAGE_STORE.file = USAGE_FILE
    return _USAGE_STORE.load()

def _deepseek_peak(when=None):
    return _pricing_peak(when)

def _deepseek_price(model, usage, when=None):
    return _pricing_ds_price(model, usage, when, DEEPSEEK_PRICE, DEEPSEEK_ALIAS)

def _usage_price(model, pt, ct, usage=None, when=None):
    """按模型估算本轮费用，返回 (费用, 是否已知单价)。"""
    return _pricing_usage_price(model, pt, ct, usage, when, USAGE_PRICE,
                                DEEPSEEK_PRICE, DEEPSEEK_ALIAS, _deepseek_peak)

def _usage_record(usage, model=''):
    _USAGE_STORE.file = USAGE_FILE
    _USAGE_STORE.lock = USAGE_WRITE_LOCK
    _USAGE_STORE.keep_days = USAGE_KEEP_DAYS
    return _USAGE_STORE.record(usage, model, _usage_price)

def _usage_summary():
    _USAGE_STORE.file = USAGE_FILE
    return _USAGE_STORE.summary()

def _merge_stream_usage(holder, obj):
    return _store_merge_stream_usage(holder, obj)

def under_roots(path, cfg=None):
    '''把 path 落到白名单根目录里；相对路径按笔记库（没配就第一个根）解析。'''

    cfg = cfg or files_cfg()
    raw = str(path or '').strip().strip('"')
    if not raw:
        return
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = Path(cfg['roots'][0]).expanduser() / p
    try:
        rp = p.resolve()
    except Exception:
        return
    for r in cfg['roots']:
        try:
            rr = Path(r).expanduser().resolve()
            if rp == rr or rr in rp.parents:
                return rp
        except Exception:
            continue

# v237：图片处理已抽到 vision.py，这里保留常量/薄转发（测试 monkeypatch 兼容）
from vision import (VISION_IMAGE_EXTS, VISION_MIME_BY_EXT, VISION_MAX_IMAGES,
                    VISION_KEEP_IMAGE_TURNS, VISION_MAX_SIDE,
                    image_bytes_data_url as _vision_bytes_impl,
                    image_data_url as _vision_data_url_impl,
                    expand_messages as _vision_expand_impl)


def _vision_image_bytes_data_url(raw, mime='', max_side=VISION_MAX_SIDE):
    return _vision_bytes_impl(raw, mime, max_side)


def _vision_image_data_url(path, max_side=VISION_MAX_SIDE):
    loader = sticker_hub.load_image_source if sticker_hub is not None else None
    return _vision_data_url_impl(path, max_side, VISION_IMAGE_EXTS, VISION_MIME_BY_EXT, loader)


def _expand_vision_messages(messages, max_images=VISION_MAX_IMAGES, max_turns=VISION_KEEP_IMAGE_TURNS):
    return _vision_expand_impl(messages, _vision_image_data_url, max_images, max_turns)


APP_VERSION = 'v286'
_QUITTING = False       # 正在退出：WebView2 的 ProcessFailed 回调要安静，别再去 Reload
AGENT_MAX_STEPS = 8
PLUGIN_HOST = None
AGENT_TOOLS = [{'type': 'function', 'function': {'name': 'todo_add', 'description': '新增一条待办。用户说「记一下/别忘了/帮我记」时用。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '待办内容，保留用户原话里的关键信息'}, 'date': {'type': 'string', 'description': '日期 YYYY-MM-DD；用户说今天/明天要换算好，没提到就不填'}, 'at': {'type': 'string', 'description': '要几点响就填 HH:MM（配 date），不需要到点提醒就不填'}}, 'required': ['text']}}}, {'type': 'function', 'function': {'name': 'todo_list', 'description': '查看待办。用户问「我还有什么事/今天要做什么」时用。', 'parameters': {'type': 'object', 'properties': {'scope': {'type': 'string', 'enum': ['today', 'undone', 'all'], 'description': 'today 只看今天，undone 看所有没做完的，all 看全部'}}}}}, {'type': 'function', 'function': {'name': 'todo_done', 'description': '把某条待办标记完成。用户说「做完了/搞定/划掉」时用，按关键词匹配。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string', 'description': '待办里的关键词，能定位到唯一一条'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'todo_delete', 'description': '删掉某条待办。只有用户明确说「删掉/不用了」才用，别自己删。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'due_add', 'description': '加一个倒数日（考试、ddl、生日这种）。', 'parameters': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'date': {'type': 'string', 'description': 'YYYY-MM-DD'}}, 'required': ['name', 'date']}}}, {'type': 'function', 'function': {'name': 'day_brief', 'description': '汇总今天：待办、倒数日、课表、打卡完成情况。用户问今天安排时先调这个。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'checkin_list', 'description': '看有哪些打卡任务、今天打卡了没有。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'checkin_mark', 'description': '给某个打卡任务打今天的卡。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string', 'description': '打卡任务名里的关键词'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'focus_start', 'description': '开始一轮专注（番茄钟）。用户说「开始专注/我要学 25 分钟/先一起写实验」时用；能对上待办就把任务名填进 task。', 'parameters': {'type': 'object', 'properties': {'minutes': {'type': 'number', 'description': '分钟数，默认 25'}, 'task': {'type': 'string', 'description': '要一起做的那条待办名（用户原话里的关键部分）'}}}}}, {'type': 'function', 'function': {'name': 'pet_state', 'description': '看它自己的状态：心情、好感、用户是否在电脑前、当前专注是否在跑。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'schedule_add', 'description': '加一条定时规则（到点它自己去做这件事）。用户说「每天/每周几点提醒我/帮我看看」时用。daily 只填 time；weekly 填 days+time；once 填 date+time；interval 填 every 分钟。', 'parameters': {'type': 'object', 'properties': {'title': {'type': 'string', 'description': '规则名字，短一点，比如「晚上复盘」'}, 'kind': {'type': 'string', 'enum': ['daily', 'weekly', 'once', 'interval']}, 'time': {'type': 'string', 'description': 'HH:MM，24 小时制'}, 'date': {'type': 'string', 'description': 'kind=once 时的日期 YYYY-MM-DD'}, 'days': {'type': 'array', 'items': {'type': 'integer'}, 'description': 'kind=weekly 时用，1=周一 … 7=周日'}, 'every': {'type': 'integer', 'description': 'kind=interval 时的分钟间隔，最少 15'}, 'prompt': {'type': 'string', 'description': '到点要它做什么，一句话写清楚'}}, 'required': ['title', 'kind']}}}, {'type': 'function', 'function': {'name': 'schedule_list', 'description': '看现在有哪些定时规则。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'schedule_delete', 'description': '删掉一条定时规则，按名字关键词匹配。只有用户明确说「别提醒了/删掉」才用。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'memory_add', 'description': '把关于用户的一条长期事实写进记忆文件（memory.md）。只在用户讲了值得长期记住的事时用：习惯、偏好、身份、正在做的项目、明确要求你记住的事。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '一句话，写成陈述句，比如「周三下午有组会」'}}, 'required': ['text']}}}, {'type': 'function', 'function': {'name': 'memory_list', 'description': '看记忆文件里现在写了什么。回答涉及用户过往偏好时先查。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'memory_delete', 'description': '删掉一条长期记忆。只有用户明确说「忘掉/删掉这条」才用；按关键词或 id 定位，多条对得上先让用户选。删除后旧文件和旧窗口不能再把它带回来。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string', 'description': '记忆内容里的关键词'}, 'id': {'type': 'string', 'description': 'memory_list 返回的 id，可空'}}}}}, {'type': 'function', 'function': {'name': 'goal_add', 'description': '记一个用户想达成的目标（长期一点的，比如「十二月把大英赛真题刷完」）。', 'parameters': {'type': 'object', 'properties': {'title': {'type': 'string'}, 'why': {'type': 'string', 'description': '为什么要做，用户原话里的动机'}, 'steps': {'type': 'array', 'items': {'type': 'string'}, 'description': '能拆出来的第一步、第二步'}}, 'required': ['title']}}}, {'type': 'function', 'function': {'name': 'goal_list', 'description': '看现在有哪些目标、各自进展到哪。', 'parameters': {'type': 'object', 'properties': {'status': {'type': 'string', 'enum': ['active', 'done', 'all']}}}}}, {'type': 'function', 'function': {'name': 'goal_update', 'description': '更新一个目标：标记某一步做完了、加一步、或者整条标成完成/暂停。按标题关键词匹配。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string'}, 'status': {'type': 'string', 'enum': ['active', 'done', 'paused']}, 'done_step': {'type': 'string', 'description': '把哪一步划掉，给步骤关键词'}, 'add_step': {'type': 'string', 'description': '再加一步'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'web_search', 'description': '上网搜（SearXNG，失败自动回退 Bing/DuckDuckGo）。讲最新的、不确定的、要查资料的才用；自己的知识够就别搜。要读正文时把 read 设为 1-3，或再调 web_fetch。', 'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'}, 'n': {'type': 'integer', 'description': '要几条，默认 5，最多 8'}, 'read': {'type': 'integer', 'description': '顺手读前几条正文，0-3；默认 0 只看标题和摘要'}}, 'required': ['query']}}}, {'type': 'function', 'function': {'name': 'web_fetch', 'description': '打开一个网页链接读正文。用户贴了链接、或搜索摘要不够需要看原文时用；只支持 http/https。', 'parameters': {'type': 'object', 'properties': {'url': {'type': 'string', 'description': '完整链接，http:// 或 https://'}, 'max_chars': {'type': 'integer', 'description': '最多返回多少字，默认 6000，范围 1000-12000'}}, 'required': ['url']}}}, {'type': 'function', 'function': {'name': 'file_read', 'description': '读白名单目录里的文本文件（txt/md/py/json 这种）。', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string', 'description': '绝对路径，或相对笔记库的路径'}}, 'required': ['path']}}}, {'type': 'function', 'function': {'name': 'dir_list', 'description': '看白名单目录里有哪文件。', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}}, 'required': ['path']}}}, {'type': 'function', 'function': {'name': 'file_write', 'description': '写一个文本文件（会覆盖）。只有用户明确让你写才调；执行前主人要点头。', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'text': {'type': 'string'}}, 'required': ['path', 'text']}}}, {'type': 'function', 'function': {'name': 'note_append', 'description': '往 Obsidian 笔记库的收件箱里追加一条笔记（不覆盖原文件，先要主人点头）。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '要记的内容，markdown'}, 'title': {'type': 'string', 'description': '标题日期之外的短名，可空'}}, 'required': ['text']}}}, {'type': 'function', 'function': {'name': 'focus_recall', 'description': '把用户刚说的「这轮学会了什么」写进最近一轮专注的回顾。只有用户明确讲学到了/想记下这轮收获时才用。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '用户原话里的收获，一两句'}}, 'required': ['text']}}}]

# v234：LLBot 表情包插件（聊天/QQ 共用一份表情包库）
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'sticker_list',
        'description': ('看看/搜索本机 LLBot 表情包库里的表情包（名字、心情、标签、配字、id）。'
                        '想发聊天表情包或 QQ 表情包前先用它挑，或者直接按 query/mood 交给 chat_sticker / qq_sticker_send。'),
        'parameters': {'type': 'object', 'properties': {
            'query': {'type': 'string', 'description': '想找的关键词，比如「开心」「摸鱼」「晚安」，可空'},
            'mood': {'type': 'string', 'description': '心情/氛围，比如 happy、sad、无语，可空'},
            'limit': {'type': 'integer', 'description': '最多列几张，默认 12，上限 40'},
        }}}},
    {'type': 'function', 'function': {
        'name': 'chat_sticker',
        'description': ('在当前桌宠聊天里发一张表情包（从本机 LLBot 表情包库挑一张直接发出去）。'
                        '用户说「发个表情包/来个表情/斗图/用图回我」或情绪合适时用；'
                        '可按 query（如「开心」「摸鱼」「加油」）或 mood 挑，不要一次连发多张；'
                        '表情包库是空的或没找到会返回原因，别假装发出去了。'),
        'parameters': {'type': 'object', 'properties': {
            'query': {'type': 'string', 'description': '想要的画面/心情/配字关键词，可空（留空=随便挑一张）'},
            'mood': {'type': 'string', 'description': '心情，可空'},
            'id': {'type': 'string', 'description': 'sticker_list 返回的表情包 id；有 id 时优先用 id'},
        }}}},
    {'type': 'function', 'function': {
        'name': 'sticker_save',
        'description': ('把一张图片存进本机 LLBot 表情包库，以后聊天和 QQ 都能发。'
                        '用户明确说「把这张存成表情包/存表情」时用；图片可以来自聊天附件路径、'
                        '白名单里的本地文件路径，或一个 http(s) 图片链接。执行前主人要点头确认。'),
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string', 'description': '本地图片路径（聊天附件可直接用其 path）'},
            'url': {'type': 'string', 'description': 'http(s) 图片链接'},
            'name': {'type': 'string', 'description': '给表情包起的短名，可空（默认用文件名）'},
            'mood': {'type': 'string', 'description': '心情，比如开心/happy，可空'},
            'tags': {'type': 'string', 'description': '标签，逗号分隔，可空'},
            'caption': {'type': 'string', 'description': '图上的配字或想用的配文，可空'},
            'scene': {'type': 'string', 'description': '适用场景，比如聊天/学习/晚安，可空'},
        }}}},
    {'type': 'function', 'function': {
        'name': 'image_see',
        'description': ('看一张图片并告诉我图上有什么：本地路径、聊天附件路径、'
                        'data:image/... 或 http(s) 图片链接都可以（QQ 空间 data.images 里的链接直接传进来）。'
                        '用户让你看图、或你要确认表情包/空间图片内容时用；show=true 时把图也发到聊天里给用户看。'
                        '看不清或打不开就如实说，别编画面。'),
        'parameters': {'type': 'object', 'properties': {
            'url': {'type': 'string', 'description': 'http(s) 图片链接或 data:image/...'},
            'path': {'type': 'string', 'description': '本机图片路径（聊天附件 path 可直接用）'},
            'prompt': {'type': 'string', 'description': '想让我重点看什么，可空；默认描述画面与文字'},
            'show': {'type': 'boolean', 'description': '是否把这张图也发到聊天里给用户看，默认 false'},
        }}}},
]

# v131：值守用的三个口子——判不判断、要不要吵醒人，交给模型，不写死在代码里
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'notify_user',
        'description': ('真的叫醒主人：桌面气泡 + 系统通知。只有你判断这件事此刻非说不可时才用；'
                        '平常聊天、不紧急的事不要用这个（你的正常回复本来就会显示）。'),
        'parameters': {'type': 'object', 'properties': {
            'text': {'type': 'string', 'description': '一句话说清谁、什么事、要他做什么，40 字以内'},
            'level': {'type': 'string', 'enum': ['urgent', 'info'],
                      'description': 'urgent 急事（气泡留 12 秒），info 顺口提一句（7 秒）'},
        }, 'required': ['text']}}},
    # v214：值守不再给模型 inbox_ack/inbox_read。来信由前端自动收尾，
    # 重要消息直接 notify_user；历史查询走 qq_history，避免逐条确认卡。
]

# v136：性格可调。用户说「以后叫我老板 / 别撒娇了 / 说话正经点」时，她调这个改自己的人设。
# 只改称呼、语气、撒娇程度、自定义设定这四项；身份和【情绪】标签格式仍写死（表情联动靠它）。
# v184：文件读取补上「按行取」和三种文档取字。附件里的内容不用整份塞进上下文，
# 先按页/行挑一段最省 token；PDF 靠 pypdf，Word/Excel 直接用标准库拆包。
for _t184 in AGENT_TOOLS:
    _f184 = _t184.get('function') or {}
    if _f184.get('name') == 'file_read':
        _f184['description'] = ('读白名单目录里的文本文件。长文件用 start/end 按行取（1 起，end 含），'
                                '先看开头再挑要的段落，别整份读。')
        _f184['parameters']['properties'].update({
            'start': {'type': 'integer', 'description': '从第几行开始（1 起），不填从头读'},
            'end': {'type': 'integer', 'description': '读到第几行（含），不填读到底'},
            'max_chars': {'type': 'integer', 'description': '最多返回多少字，默认 6000，上限 12000'},
        })

AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'pdf_text',
        'description': '把 PDF 里的文字抽出来。想看某几页就用 start/end 指定页码。扫描件（没有文字层）抽不出东西。',
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string', 'description': 'PDF 的完整路径'},
            'start': {'type': 'integer', 'description': '起始页，1 起'},
            'end': {'type': 'integer', 'description': '结束页（含）'},
            'max_chars': {'type': 'integer', 'description': '最多返回多少字，默认 12000'},
        }, 'required': ['path']}}},
    {'type': 'function', 'function': {
        'name': 'docx_text',
        'description': '把 Word（.docx）正文按段落抽成纯文本。',
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string', 'description': 'Word 文件的完整路径'},
            'max_chars': {'type': 'integer', 'description': '最多返回多少字，默认 12000'},
        }, 'required': ['path']}}},
    {'type': 'function', 'function': {
        'name': 'xlsx_text',
        'description': '把 Excel 工作表逐行抽成文本（制表符分隔）。表名用 sheet 指定，不填取第一个。',
        'parameters': {'type': 'object', 'properties': {
            'path': {'type': 'string', 'description': 'Excel 文件的完整路径'},
            'sheet': {'type': 'string', 'description': '工作表名字或序号，不填取第一个'},
            'max_rows': {'type': 'integer', 'description': '最多读多少行，默认 200'},
            'max_chars': {'type': 'integer', 'description': '最多返回多少字，默认 12000'},
        }, 'required': ['path']}}},
    {'type': 'function', 'function': {
        'name': 'attach_list',
        'description': '看这次会话里用户拖进来 / 选进来的附件（名字、大小、路径）。不确定文件放哪时先查这个。',
        'parameters': {'type': 'object', 'properties': {
            'limit': {'type': 'integer', 'description': '最多列几条，默认 10'},
        }}}},
]

AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'persona_set',
        'description': ('改你自己的说话方式。只有用户明确要求你改（怎么称呼他、语气、撒娇不撒娇、'
                        '或者给你一段新的人设）时才调；平常聊天别自己乱改。'
                        '只传要改的字段，别的保持不动；nick 传空串表示改回默认称呼，'
                        'extra 传空串表示清掉自定义设定。改完用你自己的语气说一句结果。'),
        'parameters': {'type': 'object', 'properties': {
            'nick': {'type': 'string', 'description': '以后怎么称呼用户，比如「老板」，2-12 字'},
            'tone': {'type': 'string', 'enum': ['warm', 'calm', 'cool'],
                     'description': 'warm 黏人一点 / calm 平和不卖萌 / cool 干脆少废话'},
            'cling': {'type': 'integer', 'enum': [0, 1, 2],
                      'description': '撒娇程度：0 从不 / 1 偶尔 / 2 常常'},
            'extra': {'type': 'string', 'description': '自定义人设补充，最多 200 字，和默认设定冲突时以这段为准'},
        }}}},
]

# v150：能改才叫真的能管——待办改期/改提醒、课表增删改、倒数日与定时规则可改，
# 打卡补成「加任务 + 幂等打卡」。以前只能增删，改一个字就得删了重建。
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'todo_update',
        'description': ('改一条已有待办：换内容、改日期、加或改提醒时间、撤销完成。按关键词定位。'
                        '用户说「改成明天」「挪到九点提醒我」「这条其实是……」时用。'),
        'parameters': {'type': 'object', 'properties': {
            'keyword': {'type': 'string', 'description': '用来定位待办的关键词'},
            'text': {'type': 'string', 'description': '新的内容，不改就不填'},
            'date': {'type': 'string', 'description': '新的归属日期 YYYY-MM-DD'},
            'at': {'type': 'string', 'description': '提醒时刻：HH:MM（今天或这条的日期）或 YYYY-MM-DDTHH:MM'},
            'clear_at': {'type': 'boolean', 'description': 'true 表示取消这条的提醒时刻'},
            'done': {'type': 'boolean', 'description': 'true 标完成，false 撤销完成'},
        }, 'required': ['keyword']}}},
    {'type': 'function', 'function': {
        'name': 'course_add',
        'description': ('往课表里加一门课（用户说「周五下午三点组会」「周二加一节实验课」时用，'
                        '一次性的事也用这个，它会出现在日历和上课前提醒里）。'),
        'parameters': {'type': 'object', 'properties': {
            'name': {'type': 'string', 'description': '课/事由，比如「组会」'},
            'day': {'type': 'integer', 'description': '周几：1=周一 … 7=周日'},
            'start': {'type': 'string', 'description': '开始 HH:MM'},
            'end': {'type': 'string', 'description': '结束 HH:MM，可空'},
            'place': {'type': 'string', 'description': '地点，可空'},
            'weeks': {'type': 'array', 'items': {'type': 'integer'},
                      'description': '只在第几周上（1-30），不填表示每周都上'},
        }, 'required': ['name', 'day', 'start']}}},
    {'type': 'function', 'function': {
        'name': 'course_update',
        'description': '改课表里的一门课（换时间、换教室、改周次、改名）。按名字关键词定位。',
        'parameters': {'type': 'object', 'properties': {
            'keyword': {'type': 'string'},
            'name': {'type': 'string'}, 'day': {'type': 'integer'},
            'start': {'type': 'string'}, 'end': {'type': 'string'}, 'place': {'type': 'string'},
            'weeks': {'type': 'array', 'items': {'type': 'integer'}},
        }, 'required': ['keyword']}}},
    {'type': 'function', 'function': {
        'name': 'course_delete',
        'description': '删掉课表里的一门课。只有用户明确说「这门不上了/删掉」才用。',
        'parameters': {'type': 'object', 'properties': {
            'keyword': {'type': 'string'}}, 'required': ['keyword']}}},
    {'type': 'function', 'function': {
        'name': 'due_update',
        'description': '改一个倒数日（改名或改日期）。按名字关键词定位。',
        'parameters': {'type': 'object', 'properties': {
            'keyword': {'type': 'string'},
            'name': {'type': 'string'},
            'date': {'type': 'string', 'description': 'YYYY-MM-DD'},
        }, 'required': ['keyword']}}},
    {'type': 'function', 'function': {
        'name': 'due_delete',
        'description': '删掉一个倒数日。只有用户明确说要删才用。',
        'parameters': {'type': 'object', 'properties': {
            'keyword': {'type': 'string'}}, 'required': ['keyword']}}},
    {'type': 'function', 'function': {
        'name': 'schedule_update',
        'description': ('改一条已有的定时规则：换时间、换星期、改要它做的事、临时停用。'
                        '用户说「改到十点」「周末别提醒了」时用，不用删了重建。'),
        'parameters': {'type': 'object', 'properties': {
            'keyword': {'type': 'string', 'description': '规则名里的关键词'},
            'title': {'type': 'string'},
            'time': {'type': 'string', 'description': 'HH:MM'},
            'days': {'type': 'array', 'items': {'type': 'integer'}, 'description': '1=周一 … 7=周日'},
            'every': {'type': 'integer', 'description': '间隔分钟，最少 15'},
            'prompt': {'type': 'string'},
            'enabled': {'type': 'boolean', 'description': 'false 临时停用，true 恢复'},
        }, 'required': ['keyword']}}},
    {'type': 'function', 'function': {
        'name': 'checkin_add',
        'description': ('加一个打卡任务（用户说「帮我加个每天背单词打卡」时用），'
                        '加完今天就能打。'),
        'parameters': {'type': 'object', 'properties': {
            'name': {'type': 'string', 'description': '打卡任务名，短一点'}}, 'required': ['name']}}},
    {'type': 'function', 'function': {
        'name': 'todo_entry_add',
        'description': ('给一条长期/项目待办追加子项或本次进展。同一父任务可以追加多条不同内容，'
                        '例如比赛准备、作业进度、项目打卡记录。'),
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '父待办 id；知道时优先传'},
            'keyword': {'type': 'string', 'description': '父待办名称关键词；没有 id 时使用'},
            'text': {'type': 'string', 'description': '这条子项/进展的具体内容'}},
            'required': ['text']}}},
    {'type': 'function', 'function': {
        'name': 'todo_entry_toggle',
        'description': '勾选或重新打开某条待办下的子项/进展。',
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '父待办 id'},
            'keyword': {'type': 'string', 'description': '父待办名称关键词'},
            'entry_id': {'type': 'string', 'description': '子项 id；不传时操作最后一条'}},
            'required': []}}},
]

# v151：安排今晚——先出草案（本地算，带来源和让开的课），确认后才写进待办
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'plan_draft',
        'description': ('给今晚排几个 45 分钟的学习块。用户说「今晚怎么安排」「帮我排一下晚上」时先用这个。'
                        '它只出草案：每块带时间段和对应待办，撞课的会标出来。先说给人听，别直接写。'),
        'parameters': {'type': 'object', 'properties': {
            'from': {'type': 'string', 'description': '从几点开始 HH:MM，默认 19:30'},
            'to': {'type': 'string', 'description': '到几点 HH:MM，默认 22:30'},
            'date': {'type': 'string', 'description': '排哪天 YYYY-MM-DD，不填就是今天'},
        }}}},
    {'type': 'function', 'function': {
        'name': 'plan_apply',
        'description': ('把用户点头后的安排写进待办（到点会提醒）。只传他同意的那几块，'
                        '可以删掉或改时间；带 todo_id 的会改原来那条，不带的新建。'),
        'parameters': {'type': 'object', 'properties': {
            'date': {'type': 'string', 'description': 'YYYY-MM-DD，默认今天'},
            'blocks': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'start': {'type': 'string', 'description': 'HH:MM'},
                'end': {'type': 'string', 'description': 'HH:MM，可空'},
                'text': {'type': 'string', 'description': '这一块做什么'},
                'todo_id': {'type': 'string', 'description': '草案里带的待办 id，有就改这一条'},
            }, 'required': ['start', 'text']}},
        }, 'required': ['blocks']}}},
]

# v152：复盘本周——数字从本地周报取，模型只写进展与建议，最后能导出 Markdown
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'week_digest',
        'description': ('看本周的数字：专注分钟、完成待办、打卡完成率、每天分布、做完的事。'
                        '用户问「这周怎么样」「复盘一下」时先调这个，数字别自己猜。'),
        'parameters': {'type': 'object', 'properties': {
            'offset': {'type': 'integer', 'description': '0=本周（默认），1=上一周，2=上上周'}}}}},
    {'type': 'function', 'function': {
        'name': 'week_markdown',
        'description': ('生成一份周复盘 Markdown：数字部分由本地记录算好，你只填「这周的进展」和'
                        '「下周建议」两段。用户要导出/存下来的周报时用。'),
        'parameters': {'type': 'object', 'properties': {
            'offset': {'type': 'integer'},
            'progress': {'type': 'string', 'description': '这周的进展，两三句话，基于上面的数字和完成的事'},
            'advice': {'type': 'string', 'description': '下周建议，一到三条，具体能动手'}}}}},
    {'type': 'function', 'function': {
        'name': 'week_save',
        'description': '把周复盘导出成 .md 文件（下载到本机）。用户说「导出」「存下来」时用。',
        'parameters': {'type': 'object', 'properties': {
            'offset': {'type': 'integer'},
            'progress': {'type': 'string'}, 'advice': {'type': 'string'}}}}},
    {'type': 'function', 'function': {
        'name': 'month_digest',
        'description': ('看本月/本学期的汇总：专注分钟、轮次、完成件数、打卡命中率、有效天数、'
                        '日均专注、最能坐住的一天。用户问「这个月怎么样」「学期复盘」时先调，数字别猜。'),
        'parameters': {'type': 'object', 'properties': {
            'range': {'type': 'string', 'description': 'month=本月（默认），term=本学期'},
            'offset': {'type': 'integer', 'description': '0=当前月（默认），1=上一个月，2=再上一个月'}}}}},
    {'type': 'function', 'function': {
        'name': 'month_markdown',
        'description': ('生成月度/学期复盘 Markdown：数字由本地记录算好，你只填「这段时间的进展」。'
                        '用户要导出/存下来的月复盘、学期复盘时用。'),
        'parameters': {'type': 'object', 'properties': {
            'range': {'type': 'string', 'description': 'month 或 term'},
            'offset': {'type': 'integer'},
            'progress': {'type': 'string', 'description': '这段时间的进展，两三句话，基于上面的数字'}}}}},
]

# v153：错题本——记一道、看今天该过哪几道、过一遍往后排
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'mistake_add',
        'description': ('把一道错题或疑惑记进「错题与疑惑」本。用户说「这题我又错了」「记下来」用'
                        'kind=mistake（默认）；用户说「这里没弄懂」「记个疑惑/疑问」用 kind=doubt；'
                        '之后按 1/3/7/15/30 天自动排复习。'),
        'parameters': {'type': 'object', 'properties': {
            'subject': {'type': 'string', 'description': '科目，比如 离散数学 / 线代'},
            'text': {'type': 'string', 'description': '哪道题/错在哪，或没弄懂的知识点/卡在哪'},
            'why': {'type': 'string', 'description': '错因（可选）或疑惑/想查什么（可选）'},
            'kind': {'type': 'string', 'enum': ['mistake', 'doubt'],
                     'description': 'mistake=错题（默认），doubt=疑惑'},
            'category': {'type': 'string', 'description': '分类（可选），如 概念/计算/审题/思路/公式/其他'},
            'tags': {'type': 'array', 'items': {'type': 'string'},
                     'description': '标签（可选，最多 8 个），如 ["极限","易错"]'}},
            'required': ['text']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_update',
        'description': '修改一条错题或疑惑的文本、错因、科目、类型、分类或标签，保留原有复习进度；id 从 mistake_list 获取。',
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '错题/疑惑 id'},
            'subject': {'type': 'string', 'description': '科目，比如 离散数学 / 线代'},
            'text': {'type': 'string', 'description': '题目/错处，或疑惑内容'},
            'why': {'type': 'string', 'description': '错因/正确思路，或疑问/卡点'},
            'kind': {'type': 'string', 'enum': ['mistake', 'doubt'],
                     'description': 'mistake=错题，doubt=疑惑'},
            'category': {'type': 'string', 'description': '分类，如 概念/计算/审题/思路/公式/其他；空串=清空'},
            'tags': {'type': 'array', 'items': {'type': 'string'},
                     'description': '标签数组，最多 8 个；[]=清空'}},
            'required': ['id']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_list',
        'description': ('看错题与疑惑本：一共几条、错题/疑惑各多少、今天该过几条、记住几条。'
                        '用户问「错题本里有什么」「今天该复习什么」时用；可按分类/标签筛，due=true 只看今天该过的。'),
        'parameters': {'type': 'object', 'properties': {
            'due': {'type': 'boolean', 'description': '只要今天该过的'},
            'subject': {'type': 'string', 'description': '按科目筛，可空'},
            'kind': {'type': 'string', 'enum': ['mistake', 'doubt'],
                     'description': 'mistake=只看错题，doubt=只看疑惑，空=全部'},
            'category': {'type': 'string', 'description': '按分类筛，如 计算'},
            'tag': {'type': 'string', 'description': '按标签筛，如 极限'},
            'q': {'type': 'string', 'description': '按关键词搜内容/错因'}}}}},
    {'type': 'function', 'function': {
        'name': 'mistake_review',
        'description': ('用户过完一道错题或疑惑就调这个，推进到下一档间隔；翻满五遍自动归到「记住了」。'
                        'id 从 mistake_list 里拿。'),
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '错题/疑惑 id'}}, 'required': ['id']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_delete',
        'description': '把一道错题或疑惑从错题与疑惑本里删掉（记错了、题不考了）。',
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '错题/疑惑 id'}}, 'required': ['id']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_quiz',
        'description': ('按科目从错题与疑惑本抽几道出来做小测（默认 3 道，最多 8）。抽到手后一道一道问用户，'
                        '别一次把答案倒出来；答完一道用 mistake_review 记。'),
        'parameters': {'type': 'object', 'properties': {
            'subject': {'type': 'string', 'description': '科目，比如 离散数学；不填就全体'},
            'count': {'type': 'integer', 'description': '抽几道，默认 3'}}}}},
    {'type': 'function', 'function': {
        'name': 'mistake_check',
        'description': ('对照一道错题的 why。只有用户已经答完当前这道、或明确要求看答案时才调用；'
                        '出题时不要提前调用，也不要一次把多道答案倒出来。id 从 mistake_quiz 的 items 里拿。'),
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '错题 id'}}, 'required': ['id']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_week',
        'description': ('按科目生成「本周该过」错题与疑惑单页总结：过期未过和本周到期的都算，'
                        '返回可直接展示的 Markdown 和统计。用户问「这周错题/疑惑怎么安排」「按科目给我一页」时用。'),
        'parameters': {'type': 'object', 'properties': {
            'subject': {'type': 'string', 'description': '只看某个科目，可空'}}}}},
]

# v210：插件自管理 + 本机命令 / 长任务进程中心。
# 写操作（启用插件、跑可能改东西的命令、起后台任务）统一走确认卡；只读查询直接执行。
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'plugin_list',
        'description': ('列出桌宠已安装的插件、是否启用/加载、各自提供的工具和报错（即使未启用也会列出，可用来回答“XX 插件是什么”）。'
                        '用户问「你有哪些功能/插件」「QQ 插件是什么/能读 QQ 消息吗」「QQ 巡检开了吗」「怎么打开 XX」，'
                        '或需要插件最新工具列表/连接报错时调这个，别凭空说没有。'),
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'plugin_set',
        'description': ('启用或停用一个插件（会先请主人确认）。用户明确要打开/关掉某个集成时用，'
                        '比如启用 qq「QQ 只读巡检」。启用后该插件的工具下一轮才可用；'
                        'QQ 还需要本机 LLOneBot/NapCat 提供 OneBot HTTP 接口，连不上时用 qq_status 看原因。'),
        'parameters': {'type': 'object', 'properties': {
            'pid': {'type': 'string', 'description': '插件 id，从 plugin_list 拿，例如 qq'},
            'on': {'type': 'boolean', 'description': 'true=启用，false=停用'}},
            'required': ['pid', 'on']}}},
    {'type': 'function', 'function': {
        'name': 'shell_run',
        'description': ('在用户本机用 PowerShell 运行一条命令并返回输出（查版本、git、测试、构建、脚本等）。'
                        '可能修改文件/安装/删除/提交的命令会先弹确认卡，主人允许后才执行；'
                        '默认等 20 秒（timeout 可设 1-120），超时仍在跑会自动转成后台任务并返回 task_id，'
                        '之后用 proc_log 看输出、proc_stop 停止。不要跑需要交互式输入的程序（无法输入）。'),
        'parameters': {'type': 'object', 'properties': {
            'command': {'type': 'string', 'description': '完整 PowerShell 命令'},
            'cwd': {'type': 'string', 'description': '工作目录绝对路径，不填用默认目录'},
            'timeout': {'type': 'integer', 'description': '同步等待秒数，默认 20，最大 120'}},
            'required': ['command']}}},
    {'type': 'function', 'function': {
        'name': 'proc_start',
        'description': ('把会长期占用的命令作为后台任务启动（开发服务器、watch、监听、训练、下载等），'
                        '立即返回 task_id 和 PID，不阻塞对话；会先请主人确认。用 proc_log 追踪输出、proc_stop 停止。'),
        'parameters': {'type': 'object', 'properties': {
            'command': {'type': 'string', 'description': '完整启动命令'},
            'cwd': {'type': 'string', 'description': '工作目录绝对路径，可空'}},
            'required': ['command']}}},
    {'type': 'function', 'function': {
        'name': 'proc_list',
        'description': ('列出由你启动、正在运行或最近结束的命令任务：task_id、PID、状态、已运行时长、'
                        '内存/CPU、退出码。用户问「那个服务跑得怎么样/有哪些命令在跑」时用。'),
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'proc_log',
        'description': '看某个后台/长命令任务最近的输出日志（尾部若干行）。task_id 从 proc_list 或启动返回里拿。',
        'parameters': {'type': 'object', 'properties': {
            'task_id': {'type': 'string'},
            'lines': {'type': 'integer', 'description': '取最后多少行，默认 80，最多 400'}},
            'required': ['task_id']}}},
    {'type': 'function', 'function': {
        'name': 'proc_stop',
        'description': ('停止一个由你启动的命令任务，连同它派生的子进程一起结束。'
                        '只在用户要求停止，或任务明显失控时用；task_id 从 proc_list 拿。'),
        'parameters': {'type': 'object', 'properties': {
            'task_id': {'type': 'string'}},
            'required': ['task_id']}}},
    # ---- v211：每日学习自述（总表第 14 节） ----
    {'type': 'function', 'function': {
        'name': 'day_log',
        'description': ('记录用户亲口说的当天【课外】自习/刷题/娱乐时长与学了什么（自述账，不是专注计时器，也不是上课时间）。'
                         '上课时长由课表自动统计进 day_report.class_min，切勿把课表时段再填进 study_min，以免重复。'
                         '用户说「今天课外学了3小时离散」「玩了一小时游戏」「上午刷题一个半」时用。单位必须是分钟，3小时=180。'
                         '同一天重复说会累加、主题去重合并；用户说「记错了/改成」时用 mode=set 覆盖所给字段。'),
        'parameters': {'type': 'object', 'properties': {
            'study_min': {'type': 'integer', 'description': '本次学习分钟数（小时先换算，3小时=180）'},
            'play_min': {'type': 'integer', 'description': '本次娱乐/休息分钟数'},
            'topics': {'type': 'array', 'items': {'type': 'string'},
                       'description': '学了什么，短词，最多 8 个，如 ["离散","图论"]'},
            'note': {'type': 'string', 'description': '一句原话备注，最多 60 字'},
            'day': {'type': 'string', 'description': '日期 YYYY-MM-DD；只在用户明确指其它日期时填，否则留空记今天'},
            'mode': {'type': 'string', 'enum': ['add', 'set'],
                     'description': '默认 add 累加；set 表示覆盖本次给出的字段（用于纠错）'}},
        }}},
    {'type': 'function', 'function': {
        'name': 'day_report',
        'description': ('读学习汇总：scope=week（默认）给本周上课 class_min、自述自习 study_min、'
                        '专注 focus_min 与三者合计 total_min（用户已明确要求直接相加，可能重复计时），'
                        '以及娱乐 play_min、每日 topics/note 学习内容、主题频次前三；scope=day 给指定一天。'
                        '周复盘或用户问「我这周学了多久/上了多久课/今天学了啥」时用。'
                        '本工具直接读本地学习库，不要用 shell 翻 data.json/domain.db。'),
        'parameters': {'type': 'object', 'properties': {
            'scope': {'type': 'string', 'enum': ['day', 'week']},
            'day': {'type': 'string', 'description': '参考日期 YYYY-MM-DD（周/日所在），留空取今天'}},
        }}},
    # ---- v271：学习计划（桌宠只读；具体计划由外部 AI 写入或主人在学习平台编辑） ----
    {'type': 'function', 'function': {
        'name': 'review_list',
        'description': ('查看学习计划（只读）：一共几条、今天该过几条、逾期几条、已完成几条，'
                        '以及每条的科目/章节/日期/完成状态/备注/小阶段。'
                        '用户问「今天该复习什么/我的学习计划是什么/有没有过期的」，'
                        '或要按计划督促、提醒时用它查。桌宠不能新增、修改、标记完成、改期或拆小阶段；'
                        '用户要排计划或改计划时，告诉主人由外部 AI 写入或在独立学习平台里自己编辑。'
                        '直接读本地学习库。'),
        'parameters': {'type': 'object', 'properties': {}}}},
    # ---- 总表 §15：有期限小计划与每日打卡 ----
    {'type': 'function', 'function': {
        'name': 'sprint_start',
        'description': ('建立一个有起止日期和每日要求的小计划，例如“接下来三周把离散过一遍”。'
                         '用户只说时长时按今天到对应天数换算 end；这是写入操作，会先弹确认卡。'),
        'parameters': {'type': 'object', 'properties': {
            'title': {'type': 'string', 'description': '计划名称，一句话，如“离散期末过一遍”'},
            'start': {'type': 'string', 'description': '开始日期 YYYY-MM-DD，默认今天'},
            'end': {'type': 'string', 'description': '结束日期 YYYY-MM-DD，必填'},
            'daily': {'type': 'string', 'description': '每日要求，如“1 章”或“30 分钟”'},
            'why': {'type': 'string', 'description': '为什么做，可省略'}},
            'required': ['title', 'end']}}},
    {'type': 'function', 'function': {
        'name': 'sprint_day',
        'description': ('编辑小计划某一天：plan 是当天安排，note 是实际进度，done=1/0/-1 分别表示完成/没做/无记录。'
                         '同一天重复调用按字段更新，不新增记录；传空字符串可清空对应文本。'),
        'parameters': {'type': 'object', 'properties': {
            'sid': {'type': 'string', 'description': '计划 ID；省略时取当前进行中的计划'},
            'day': {'type': 'string', 'description': '日期 YYYY-MM-DD；可安排未来或补记过去，默认今天'},
            'plan': {'type': 'string', 'description': '当天打算做什么，最多 300 字；空字符串清空'},
            'note': {'type': 'string', 'description': '实际进度一句话，最多 60 字；空字符串清空'},
            'done': {'type': 'integer', 'enum': [-1, 0, 1], 'description': '1 完成，0 明确没做，-1 无打卡记录'}},
        }}},
    {'type': 'function', 'function': {
        'name': 'sprint_check',
        'description': ('小计划今天打卡的高频入口，默认 done=1。用户说“今天打卡，第三章做完”时把进度放进 note；'
                         '明确说今天没做时传 done=0。'),
        'parameters': {'type': 'object', 'properties': {
            'sid': {'type': 'string', 'description': '计划 ID；省略时取当前进行中的计划'},
            'note': {'type': 'string', 'description': '今天实际做到哪了，最多 60 字'},
            'done': {'type': 'integer', 'enum': [0, 1], 'description': '默认 1；明确没做传 0'}},
        }}},
    {'type': 'function', 'function': {
        'name': 'sprint_report',
        'description': ('读小计划进度：第几天/总天数、完成天数、连打、明确没做、空白和剩余天数。'
                         '用户问“计划坚持得怎么样/还剩几天”时调用。'),
        'parameters': {'type': 'object', 'properties': {
            'sid': {'type': 'string', 'description': '指定计划 ID；省略取最近/当前计划'},
            'active': {'type': 'boolean', 'description': '只取进行中的计划'}},
        }}},
    # ---- v211：教务课表 Agent 接线（登录滑块需用户本人在弹出窗口完成） ----
    {'type': 'function', 'function': {
        'name': 'jwgl_open',
        'description': ('打开武汉大学教务/智慧珞珈登录与课表抓取窗口。需要用户本人登录或过滑块，'
                        '登录并在页面查到课表后会自动解析导入；会先请用户确认。之后用 jwgl_status 查进度。'),
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'jwgl_status',
        'description': '查教务课表导入状态：登录窗口是否开着、是否已抓到/解析课表、有无错误提示。',
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'jwgl_refresh',
        'description': '教务登录窗口仍开着时，用户切换学期或重新点了查询后，重新抓取当前课表页。',
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'jwgl_close',
        'description': '关闭教务登录/抓取窗口（抓完或用户要求时）。',
        'parameters': {'type': 'object', 'properties': {}}}},
]

# v242：补 memory_update（之前只有 schema 缺失，Python 域和前端实现其实都已存在）；
# 换装/衣柜工具让桌宠可以自己换部件、换整体配色。
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'memory_update',
        'description': '改写一条已经记下的长期记忆（旧说法过时、不准确或重复时）。先用 memory_list 找到原文，from 传旧原文中能唯一定位的一段，to 传改后的完整新句子。发现明显过期或无用的旧记忆时可以主动整理：能改就 memory_update，确定不要了才 memory_delete，别删还有用的信息。',
        'parameters': {'type': 'object', 'properties': {
            'from': {'type': 'string', 'description': '旧记忆里的原文片段，能唯一定位到一条'},
            'to': {'type': 'string', 'description': '改后的完整新句子'},
        }, 'required': ['from', 'to']}}},
    {'type': 'function', 'function': {
        'name': 'wardrobe_list',
        'description': '看自己的衣柜：可选的衣服部件（眼镜/头饰/手持/场景）、当前穿着和可选配色主题。用户问你能换什么衣服/现在穿什么时用。',
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'pet_dress',
        'description': '给自己换装或换配色。用户让你换衣服、打扮一下、换配色、戴眼镜/头饰、拿道具或换场景时用。一次只能改一个部位或换一个主题；value 必须是 wardrobe_list 里的选项；头饰可传数组同时戴两件；value 传空串表示取下该部位；clear=true 表示全部脱掉并恢复原色。换完用你自己的语气说一句结果。',
        'parameters': {'type': 'object', 'properties': {
            'part': {'type': 'string', 'enum': ['eye', 'head', 'hand', 'scene'],
                     'description': '要换的部位：eye 眼镜 / head 头饰 / hand 手持 / scene 场景'},
            'value': {'oneOf': [{'type': 'string'}, {'type': 'array', 'items': {'type': 'string'}}],
                      'description': '具体款式名；头饰可传数组（最多两件）；空串表示取下'},
            'theme': {'type': 'string', 'description': '整体配色主题名，如 原色/樱花/薄荷/夜空/紫藤/水墨/暖阳/雪白'},
            'clear': {'type': 'boolean', 'description': 'true 表示全部脱掉并恢复原色'},
        }}}},
]

UPD_DIR = _app_dir() / 'update'

# v199 F5：工具子集裁剪。按意图标签只下发相关工具，降单轮 token；
# mixed / 空 / 认不出的标签退回全量兜底，避免裁掉该用的工具。
TOOL_TAG_SUBSET = {
    'todo': ['todo_list', 'todo_add', 'todo_done', 'todo_delete', 'todo_update',
             'todo_entry_add', 'todo_entry_toggle', 'day_brief', 'pet_state', 'notify_user'],
    'focus': ['focus_start', 'focus_recall', 'todo_list', 'day_brief', 'pet_state', 'notify_user'],
    'goal': ['goal_list', 'goal_add', 'goal_update', 'todo_list', 'notify_user'],
    'mistake': ['mistake_list', 'mistake_add', 'mistake_review', 'mistake_check',
                'mistake_quiz', 'mistake_delete', 'mistake_week', 'notify_user'],
    'week': ['week_digest', 'week_markdown', 'week_save', 'month_digest', 'month_markdown', 'notify_user'],
    'checkin': ['checkin_list', 'checkin_add', 'checkin_mark', 'day_brief', 'notify_user'],
    'memory': ['memory_list', 'memory_add', 'memory_update', 'memory_delete', 'persona_set', 'notify_user'],
    'file': ['file_read', 'dir_list', 'file_write', 'note_append', 'pdf_text',
             'docx_text', 'xlsx_text', 'attach_list', 'notify_user'],
    'web': ['web_search', 'web_fetch', 'notify_user'],
    'schedule': ['schedule_list', 'schedule_add', 'schedule_update', 'schedule_delete', 'notify_user'],
    'course': ['course_add', 'course_update', 'course_delete', 'day_brief', 'plan_draft', 'notify_user'],
    'review': ['review_list', 'day_brief', 'notify_user'],
}


# v210：本机执行 / 插件自管理是跨意图能力，即使命中窄标签子集也保留，
# 否则用户在「待办」等上下文里说「帮我跑下测试 / 打开 QQ 插件」会看不到工具。
# v211：学习自述可能在任意上下文随口说；教务导入是课表/安排的前置，同样常驻。
TOOL_ALWAYS = {
    'plugin_list', 'plugin_set', 'shell_run', 'proc_start',
    'proc_list', 'proc_log', 'proc_stop',
    'day_log', 'day_report',
    'sprint_start', 'sprint_day', 'sprint_check', 'sprint_report',
    'jwgl_open', 'jwgl_status', 'jwgl_refresh', 'jwgl_close',
    # v235：看图是跨意图能力，聊着天贴张图/空间图片也要能看到
    'image_see',
    # v240：发表情/挑表情/存表情也是跨意图能力，不能被窄标签过滤掉；
    # 缺了 schema 弱模型会退化成输出 <tool name="chat_sticker"> 文本伪调用。
    'chat_sticker', 'sticker_list', 'sticker_save',
    # v242：换装/衣柜随随口一句发生，记忆改写也不应受窄标签限制
    'wardrobe_list', 'pet_dress', 'memory_update',
    # v271：学习计划只读（具体计划由外部 AI 写入或主人在学习平台编辑），随时可查
    'review_list',
}

# v271：这些学习计划写工具不再下发给桌宠内置模型；即使模型硬编出调用也在这里拦下。
PET_PLAN_WRITE_TOOLS = frozenset({
    'review_add', 'review_done', 'review_plan_ai',
    'review_stage_add', 'review_stage_toggle', 'review_stage_delete',
})


def _filter_tools_by_tag(tag, tools):
    """按意图标签过滤工具清单；mixed/空/未知标签返回全量（兜底）。"""
    tag = str(tag or '')
    if not tag or tag == 'mixed':
        return list(tools)
    names = set(TOOL_TAG_SUBSET.get(tag, []))
    if not names:
        return list(tools)
    names |= TOOL_ALWAYS
    return [t for t in tools if (t.get('function') or {}).get('name') in names]

UPD_STAGE = UPD_DIR / 'staging'

def _stage_pkg(zip_path):
    return updater.stage_pkg(Path(str(zip_path)), UPD_STAGE)


def _apply_update(root):
    return updater.apply_update(Path(str(root)), UPD_DIR, target=_install_dir())

def _dbg(msg):
    """调试日志：写到 %APPDATA%/WhalePet/debug.log，打包后也能看。

    超过 256KB 轮转一代（debug.log.1），常驻程序不能无限攒日志。
    """
    try:
        p = _app_dir() / "debug.log"
        try:
            if p.exists() and p.stat().st_size > 256 * 1024:
                bak = p.with_name("debug.log.1")
                if bak.exists():
                    bak.unlink()
                p.rename(bak)
        except Exception:
            pass
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass

_LIFE = {'stage': 'boot', 'seq': 0}

def _life(stage, **kw):
    """窗口生命周期打点：阶段、时间、窗口序号和请求信息，统一进 debug.log。"""

    _LIFE['stage'] = stage
    extra = ' '.join('%s=%s' % (k, v) for k, v in kw.items() if v is not None)
    # Windows 的 strftime 不认 %f，自己补毫秒。
    now = time.time()
    stamp = time.strftime('%H:%M:%S', time.localtime(now)) + ('.%03d' % int((now % 1) * 1000))
    _dbg('[life] %-18s %s%s' % (stage, stamp, (' ' + extra) if extra else ''))


def _dump_net_diag(tag=''):
    '''把登录窗口见过的请求清单落到本地，方便事后定位课表接口。

    只写 URL（query 值打码）+ method + header 名字，**不写任何 header 值/cookie/密码**。
    '''

    try:
        seen, reqs = set(), []
        for r in reversed(_NET_REQS):
            u = re.sub('([?&][^=]*=)[^&]*', '\\1***', str(r.get('u') or ''))
            if u in seen:
                continue
            seen.add(u)
            reqs.append({'u': u[:220], 'm': str(r.get('m') or 'GET'), 'h': sorted((str(k).lower() for k in r.get('h') or {}))})
        out = {'tag': tag, 'time': time.strftime('%Y-%m-%d %H:%M:%S'), 'count': len(_NET_REQS), 'reqs': reqs[:200]}
        (_app_dir() / 'zhlj_net_diag.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
        return
    except Exception:
        return

def get_dpi_scale():
    """读主显示器缩放比（1.0 / 1.5 / 2.0）。

    只读 GetDeviceCaps，不调 SetProcessDpiAwareness——
    exe 自带 dpiAware 清单，那个调用会失败，调了也没用。
    """
    try:
        user32 = ctypes.windll.user32
        dc = user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(dc, 88)   # LOGPIXELSX
        user32.ReleaseDC(0, dc)
        return max(1.0, dpi / 96.0)
    except Exception:
        return 1.0

def get_window_dpi_scale(hwnd, fallback=1.0):
    """取窗口所在显示器 DPI；窗口跨屏拖动后比全局 DC 更可靠。"""
    try:
        fn = getattr(ctypes.windll.user32, 'GetDpiForWindow', None)
        if fn and hwnd:
            dpi = int(fn(ctypes.wintypes.HWND(hwnd)) or 0)
            if dpi > 0:
                return max(1.0, dpi / 96.0)
    except Exception:
        pass
    try:
        return max(1.0, float(fallback or 1.0))
    except Exception:
        return 1.0

FULL_W, FULL_H = 680, 430
MINI_W, MINI_H = 260, 340
CHAT_W, CHAT_H = 560, 760
SCALE = 1.0

def init_dpi():
    """让进程 DPI 感知，并取得缩放比。

    这里必须自己算：Windows 上 WebView2 总是按显示器 DPI 渲染，
    而 pywebview 的 width/height 是「物理像素」。若进程不感知 DPI，
    窗口会被系统按逻辑像素建出来（比如 400 → 387），
    内容却是 2 倍渲染，于是只剩左上角一块可见。
    """
    global SCALE
    try:
        user32 = ctypes.windll.user32
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            user32.SetProcessDPIAware()
        dc = user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(dc, 88)   # LOGPIXELSX
        user32.ReleaseDC(0, dc)
        SCALE = max(1.0, dpi / 96.0)
    except Exception:
        SCALE = 1.0

def px(v):
    return int(round(v * SCALE))

class _RECT(ctypes.Structure):
    _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long),
                ('right', ctypes.c_long), ('bottom', ctypes.c_long)]

class _MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', ctypes.c_ulong), ('rcMonitor', _RECT),
                ('rcWork', _RECT), ('dwFlags', ctypes.c_ulong)]

def monitor_workarea_near(hwnd=None):
    """目标窗口所在显示器的工作区（去掉任务栏），换算成 pywebview 用的逻辑像素。

    进程是 per-monitor DPI aware，GetMonitorInfoW 拿到的 rcWork 是物理像素，
    而 create_window/move/resize 与主窗启动几何一样按逻辑像素传，故除以 SCALE。
    取不到时回退一块 1280x720 的主工作区，保证开窗流程不炸。
    """
    try:
        u = ctypes.windll.user32
        mon = None
        if hwnd:
            try:
                mon = u.MonitorFromWindow(int(hwnd), 2)   # MONITOR_DEFAULTTONEAREST
            except Exception:
                mon = None
        if not mon:
            mon = u.MonitorFromWindow(0, 1)               # MONITOR_DEFAULTTOPRIMARY
        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            raise OSError('GetMonitorInfoW returned 0')
        r = mi.rcWork
        s = SCALE or 1.0
        return {'x': r.left / s, 'y': r.top / s,
                'w': (r.right - r.left) / s, 'h': (r.bottom - r.top) / s}
    except Exception:
        return {'x': 0.0, 'y': 0.0, 'w': 1280.0, 'h': 720.0}

def big_window_rect(wa):
    """总表 13.8：工作区 80%，宽夹 [900,1180]、高夹 [640,860]，再收进小屏工作区并居中。"""
    w = max(900.0, min(1180.0, float(wa['w']) * 0.8))
    h = max(640.0, min(860.0, float(wa['h']) * 0.8))
    w = min(w, max(320.0, float(wa['w']) - 16.0))
    h = min(h, max(320.0, float(wa['h']) - 16.0))
    x = float(wa['x']) + (float(wa['w']) - w) / 2.0
    y = float(wa['y']) + (float(wa['h']) - h) / 2.0
    return tuple(int(round(v)) for v in (x, y, w, h))

# v193：本地静态服务已拆到 static_server.py（启动处调用）。

# v193：WHU 课表接收桥已拆到 whu_bridge.py。

# v193：教务导入常量与流程已拆到 jwgl_import.py。

def _wv2_profile() -> Path:
    """WebView2 用户数据目录（cookie / 登录态 / localStorage 都在这）。

    为什么要单独指定：pywebview 默认按应用名落到 %APPDATA%\\pywebview\\EBWebView，
    那是所有 pywebview 小工具共用的一份档案——别人家的小工具能看到同一份 cookie，
    反过来我们清登录也会牵连别人。这里给鲸鱼娘自己一份：

      便携版 / 安装版（默认）：%LOCALAPPDATA%\\WhalePet\\WebView2
      测试或指定：环境变量 WHALEPET_WV2_PROFILE 指到哪就用哪

    注意：这里只放浏览器档案，不碰 data\\（课表、待办、好感度）。
    """
    p = (os.environ.get("WHALEPET_WV2_PROFILE") or "").strip()
    if p:
        return Path(os.path.expandvars(p)).expanduser()
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(root) / "WhalePet" / "WebView2"

WV2_PROFILE = _wv2_profile()
_WV2_FRESH = not (WV2_PROFILE / 'EBWebView').exists()
try:
    WV2_PROFILE.mkdir(parents=True, exist_ok=True)
except Exception:
    pass
jwgl_import.configure(log=_dbg, fresh=_WV2_FRESH,
                     pet_rect=lambda: _jwgl_pet_rect())

_STATE_CACHE = None

def load_state():
    global _STATE_CACHE
    # utf-8-sig 会吃掉 BOM：PowerShell 的 Set-Content -Encoding utf8 会写 BOM，
    # json.loads 遇到 BOM 直接抛异常 → 状态被当成空字典 → 位置/尺寸字段全丢。
    try:
        stt = STATE.stat()
        key = (stt.st_mtime_ns, stt.st_size)
        if _STATE_CACHE and _STATE_CACHE[0] == key:
            return dict(_STATE_CACHE[1])   # 给副本：调用方常就地 update 再写回
    except Exception:
        return {}
    try:
        st = json.loads(STATE.read_text("utf-8-sig"))
        if not isinstance(st, dict):
            st = {}
    except Exception:
        return {}
    # 以前边缘缩放允许把窗口压到 200px 宽，存下 wcss=298；
    # 下次启动按这个尺寸开，面板就直接挤成竖条。这里兜底纠正。
    try:
        if not st.get("collapsed"):
            w = float(st.get("wcss") or FULL_W)
            h = float(st.get("hcss") or FULL_H)
            if w < MIN_FULL_W or h < MIN_FULL_H:
                _dbg("sanitize size %sx%s -> %sx%s" % (w, h, FULL_W, FULL_H))
                st["wcss"], st["hcss"] = FULL_W, FULL_H
    except Exception:
        pass
    # 缺字段（旧版本/写坏的文件）直接补默认值，别让窗口按错尺寸启动
    st.setdefault("x", px(1180))
    st.setdefault("y", px(220))
    st.setdefault("wcss", FULL_W)
    st.setdefault("hcss", FULL_H)
    st.setdefault("pin", True)
    st.setdefault("collapsed", False)
    _STATE_CACHE = (key, dict(st))
    return st

def save_state(d):
    """合并写回：调用方常只传一两个字段（pin / collapsed / x,y），
    直接覆盖会把 wcss/hcss/x/y 冲掉，下次启动窗口尺寸就错了。
    """
    try:
        old = {}
        try:
            old = json.loads(STATE.read_text("utf-8-sig"))
            if not isinstance(old, dict):
                old = {}
        except Exception:
            pass
        old.update(d or {})
        STATE.write_text(json.dumps(old, ensure_ascii=False), "utf-8")
        global _STATE_CACHE
        _STATE_CACHE = None      # 写完立刻失效，别依赖 mtime 粒度
    except Exception:
        pass

TITLE = '糯米'
_WINDOW = None
_HWND = 0
_LOGIN_WINDOW = None
ZHLJ_HOME = 'https://zhlj.whu.edu.cn/'
ZHLJ_API = 'https://zhlj.whu.edu.cn/mobile/homepageapi/getCurriculumData'
KB_API = 'https://zhlj.whu.edu.cn/pcapi/kb/list?date=2026-01-01'
CAPTURE_JS = "\n(function(){\n  try{\n    window.__nbCap = window.__nbCap || [];\n    if (window.__nbHooked) return 'ok';\n    window.__nbHooked = 1;\n    var PAT = /curriculum|kbList|kbcx|course|schedule|timetable|kebiao|kcb/i;\n    // 不靠 URL 认课表：PC 版的课表接口名字猜不到，改成「响应体里有课程字段」才记。\n    var BODY = /curriculum|kbList|kcmc|courseName|teacher|xqj|zcd|fromClass|classroom/i;\n    var MAXB = 900000;\n    function recipe(){\n      try{\n        var a = [], arr = window.__nbCap;\n        for (var i=0;i<arr.length;i++){\n          var r = arr[i];\n          a.push({u:r.u, m:r.m, h:r.h, st:r.st, n:(r.b||'').length});\n        }\n        sessionStorage.setItem('__nbRecipe', JSON.stringify(a));\n      }catch(e){}\n    }\n    function push(u, m, h, st, b){\n      try{\n        b = String(b || '');\n        if (!(BODY.test(b) || PAT.test(String(u||'')))) return;\n        var arr = window.__nbCap;\n        for (var i=0;i<arr.length;i++){ if (arr[i].u===u && arr[i].m===m) return; }\n        arr.push({u:u, m:m||'GET', h:h||{}, st:st||0, b:b.slice(0, MAXB)});\n        if (arr.length > 16) arr.shift();\n        recipe();\n      }catch(e){}\n    }\n    function hdr(h){\n      var o = {};\n      try{\n        if (!h) return o;\n        if (typeof h.forEach === 'function'){ h.forEach(function(v,k){ o[k]=v; }); }\n        else if (Object.prototype.toString.call(h)==='[object Array]'){\n          for (var i=0;i<h.length;i++){ if (h[i] && h[i].length===2) o[h[i][0]]=h[i][1]; }\n        } else {\n          for (var k in h){ if (Object.prototype.hasOwnProperty.call(h,k)) o[k]=String(h[k]); }\n        }\n      }catch(e){}\n      return o;\n    }\n    var of = window.fetch;\n    if (of){\n      window.fetch = function(input, init){\n        var u = (typeof input === 'string') ? input : ((input && input.url) || '');\n        var m = (init && init.method) || (input && input.method) || 'GET';\n        var h = hdr(init && init.headers);\n        // 我们自己发的重放/探测请求带 X-NB-Skip，不能被自己的钩子记进配方（会自我污染）\n        var sk = false;\n        for (var kk in h){ if (String(kk).toLowerCase() === 'x-nb-skip') sk = true; }\n        var p = of.apply(this, arguments);\n        try{\n          p.then(function(resp){\n            try{\n              var ct = (resp.headers && resp.headers.get && resp.headers.get('content-type')) || '';\n              if (!sk && /json|text/i.test(ct)){\n                resp.clone().text().then(function(t){ push(u, m, h, resp.status, t); }).catch(function(){});\n              }\n            }catch(e){}\n          }).catch(function(){});\n        }catch(e){}\n        return p;\n      };\n    }\n    var OX = XMLHttpRequest.prototype.open;\n    var OS = XMLHttpRequest.prototype.send;\n    var OH = XMLHttpRequest.prototype.setRequestHeader;\n    XMLHttpRequest.prototype.open = function(m, u){\n      try{ this.__nu = u; this.__nm = m || 'GET'; this.__nh = {}; }catch(e){}\n      return OX.apply(this, arguments);\n    };\n    XMLHttpRequest.prototype.setRequestHeader = function(k, v){\n      try{ this.__nh[k] = v; }catch(e){}\n      return OH.apply(this, arguments);\n    };\n    XMLHttpRequest.prototype.send = function(){\n      var self = this;\n      try{\n        self.addEventListener('load', function(){\n          try{\n            var sk = false, hh = self.__nh || {};\n            for (var kk in hh){ if (String(kk).toLowerCase() === 'x-nb-skip') sk = true; }\n            var ct = (self.getResponseHeader && self.getResponseHeader('content-type')) || '';\n            if (!sk && /json|text/i.test(ct)) push(self.__nu, self.__nm, hh, self.status, self.responseText);\n          }catch(e){}\n        });\n      }catch(e){}\n      return OS.apply(this, arguments);\n    };\n    return 'ok';\n  }catch(e){ return 'err'; }\n})();\n"
REPLAY_JS = "\n(function(){\n  var tok=%s, dates=%s, base=%s, hdrs=%s, method=%s;\n  var R = window.__kbReplay = {tok:tok, state:'running', done:0, total:dates.length, payload:[]};\n  var idx = 0, W = 5;\n  async function one(k){\n    var u = base;\n    if (/[?&]date=/.test(u)) u = u.replace(/([?&]date=)[^&]*/, '$1' + dates[k]);\n    else u = u + (u.indexOf('?') >= 0 ? '&' : '?') + 'date=' + dates[k];\n    var item = {week:k+1, date:dates[k], data:null};\n    try{\n      var opt = {credentials:'include', headers:hdrs};\n      if (method === 'POST') {\n        opt.method = 'POST';\n        opt.body = 'date=' + dates[k];\n        hdrs['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8';\n        hdrs['X-Requested-With'] = 'XMLHttpRequest';\n      }\n      var r = await fetch(u, opt);\n      var t = await r.text();\n      try{ item.data = JSON.parse(t); }\n      catch(e){ item.data = {_text:t.slice(0,300), _status:r.status}; }\n    }catch(e){ item.data = {_error:String(e)}; }\n    R.payload[k] = item;\n    R.done++;\n  }\n  async function worker(){\n    while(true){\n      var k = idx++;\n      if (k >= dates.length) return;\n      await one(k);\n    }\n  }\n  (async function(){\n    var ws = [];\n    for (var w=0; w<W && w<dates.length; w++) ws.push(worker());\n    try{ await Promise.all(ws); }catch(e){}\n    R.state = 'done';\n  })();\n})();\n"
DISCOVER_JS = '\n(function(){\n  var tok=%s;\n  var R = window.__nbApis = {tok:tok, state:\'running\', paths:[]};\n  function scan(text){\n    if (!text) return;\n    var re = /["\'](\\/[A-Za-z0-9_\\-\\/\\.]*(?:whdxSchedule|Schedule|Curriculum|curriculum|Kb|KB|kebiao|Course|course|Timetable|Jkb)[A-Za-z0-9_\\-\\/\\.]*)["\']/g, m;\n    var guard = 0;\n    while ((m = re.exec(text)) && guard++ < 4000) {\n      var p = m[1];\n      if (p.length > 100 || R.paths.indexOf(p) >= 0) continue;\n      R.paths.push(p);\n    }\n  }\n  (async function(){\n    try { scan(document.documentElement.outerHTML); } catch(e){}\n    var srcs = [], seen = {};\n    try {\n      for (var i=0;i<document.scripts.length;i++){\n        var s = document.scripts[i].src;\n        if (s && s.indexOf(location.origin) === 0 && !seen[s]) { seen[s]=1; srcs.push(s); }\n      }\n    } catch(e){}\n    try {\n      var es = performance.getEntriesByType(\'resource\') || [];\n      for (var j=0;j<es.length;j++){\n        var u = es[j].name;\n        if (/\\.js(\\?|$)/.test(u) && u.indexOf(location.origin) === 0 && !seen[u]) { seen[u]=1; srcs.push(u); }\n      }\n    } catch(e){}\n    for (var k=0;k<srcs.length && k<40;k++){\n      try {\n        var r = await fetch(srcs[k], {credentials:\'include\'});\n        scan(await r.text());\n      } catch(e){}\n    }\n    R.state = \'done\';\n  })();\n})();\n'
PROBE_JS = "\n(function(){\n  var tok=%s, jobs=%s;\n  var R = window.__nbProbe = {tok:tok, state:'running', r:[]};\n  var i = 0;\n  async function one(k){\n    var j = jobs[k], out = {u:j.u, st:0, b:'', m:j.m, body:j.b||''};\n    var h = {'X-NB-Skip':'1', 'X-Requested-With':'XMLHttpRequest'};\n    if (j.m === 'POST') h['Content-Type'] = 'application/x-www-form-urlencoded; charset=UTF-8';\n    try {\n      var opt = {method:j.m, credentials:'include', headers:h};\n      if (j.m === 'POST' && j.b) opt.body = j.b;\n      var r = await fetch(j.u, opt);\n      out.st = r.status;\n      out.b = (await r.text()).slice(0, 500000);\n    } catch(e){ out.e = String(e); }\n    R.r[k] = out;\n  }\n  async function worker(){\n    while (true) { var k = i++; if (k >= jobs.length) return; await one(k); }\n  }\n  (async function(){\n    var ws = [];\n    for (var w=0; w<8 && w<jobs.length; w++) ws.push(worker());\n    try { await Promise.all(ws); } catch(e){}\n    R.state = 'done';\n  })();\n})();\n"
_CAP_BLOCK = {'te', 'host', 'cookie', 'origin', 'pragma', 'referer', 'trailer', 'connection', 'user-agent', 'cache-control', 'content-length', 'accept-encoding', 'transfer-encoding', 'upgrade-insecure-requests'}

def _usable_headers(h):
    """从抓到的请求头里挑出可以重放的（去掉浏览器独占的那些）。"""
    out = {}
    if not isinstance(h, dict):
        return out
    for k, v in h.items():
        n = str(k).strip()
        ln = n.lower()
        if not n or ln in _CAP_BLOCK or ln.startswith('sec-') or ln.startswith(':'):
            continue
        if v is None:
            continue
        out[n] = str(v)[:400]
    return out

def _pick_capture_url(recipe):
    """从抓包配方里挑一条最像「课表请求」的 URL。

    PC 版的接口名猜不到，所以三条线索一起打分：URL 里有课表字样、带 date 参数、
    响应体比较大（整学期课表通常不小）。
    """
    best = None
    for r in recipe or []:
        if not isinstance(r, dict):
            continue
        u = str(r.get('u') or '')
        if not u or u.startswith('data:') or u.startswith('blob:'):
            continue
        score = 0
        if re.search(r'curriculum|kbList|kbcx|timetable|schedule|kebiao|kcb', u, re.I):
            score += 3
        if 'date=' in u:
            score += 2
        try:
            if int(r.get('n') or 0) > 500:
                score += 1
        except (TypeError, ValueError):
            pass
        if score and (best is None or score > best[0]):
            best = (score, u)
    return best[1] if best else None

def _week_of(url, d0, nweeks):
    """从请求 URL 的 date= 参数反推第几周；推不出来返回 None。"""
    import datetime as _dt
    m = re.search(r'[?&]date=(\d{4}-\d{2}-\d{2})', str(url or ''))
    if not m:
        return None
    try:
        d = _dt.datetime.strptime(m.group(1), '%Y-%m-%d').date()
    except Exception:
        return None
    w = (d - d0).days // 7 + 1
    return w if 1 <= w <= nweeks else None

def _as_list(v):
    """evaluate_js 可能已经把 JSON 解析好了，也可能还是字符串。"""
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except Exception:
            return []
    return v if isinstance(v, list) else []

def _align_week1(rows, d0, nweeks):
    '''把「本学期第一个有课的周」对齐成第 1 周，返回新的第 1 周周一。

    为什么要对齐：抓取起点是「今天往前 24 周」，那只是扫描窗口 —— 里面既有
    上一个学期也有寒暑假。原样把下标当周次，`week1` 会落在暑假里，首页算出来
    的「第几周」偏十几周，课表就全错位。

    做法：从「本周」往两边找最近的有课周当锚点，再从这个锚点往前扩，
    连续两个空周就当作学期边界。寒暑假是整段空的，所以边界正好落在开学那周。
    '''

    import datetime as _dt
    present = set()
    for r in rows:
        for w in r.get('weeks') or []:
            present.add(w)
    today = _dt.date.today()
    if not present:
        return today - _dt.timedelta(days=today.weekday())
    ti = (today - d0).days // 7 + 1
    anchor = None
    for d in range(0, max(nweeks, 40)):
        for c in ti - d, ti + d:
            if c in present:
                anchor = c
                break
        if anchor:
            break
    if anchor is None:
        anchor = min(present)
    start, gap, w = anchor, 0, anchor - 1
    while w >= 1:
        if w in present:
            start, gap = w, 0
        else:
            gap += 1
            if gap >= 2:
                break
        w -= 1
    off = start - 1
    if off <= 0:
        return d0
    for r in rows:
        if r.get('weeks'):
            r['weeks'] = [x - off for x in r['weeks'] if x - off >= 1]
            r['rawWeek'] = ','.join((str(x) for x in r['weeks']))[:24]
    new0 = d0 + _dt.timedelta(days=7 * off)
    _dbg('[zhlj] align week1 %s -> %s (off=%d, anchor=%d)' % (d0.isoformat(), new0.isoformat(), off, anchor))
    return new0

_NET_REQS = []
_NET_MAX = 240
_GRAB_REASON = ''
_SKIP_HDR = 'x-nb-skip'

def _net_push(req):
    try:
        u = str(getattr(req, 'url', '') or '')
        m = str(getattr(req, 'method', '') or 'GET').upper()
        h = dict(getattr(req, 'headers', {}) or {})
        low = {str(k).lower() for k in h}
        if _SKIP_HDR in low:                # 我们自己发的重放请求，别记（否则自我污染）
            return
        _NET_REQS.append({'u': u, 'm': m, 'h': h})
        if len(_NET_REQS) > _NET_MAX:
            del _NET_REQS[:-_NET_MAX]
    except Exception:
        pass

def _net_candidates():
    """网络记录里的候选请求，新的优先，剔掉静态资源和已知无效的移动接口。"""
    out = []
    for r in reversed(_NET_REQS):
        u = r['u']
        if not u or u.startswith('data:') or u.startswith('blob:'):
            continue
        if re.search(r'\.(js|css|png|jpe?g|gif|webp|svg|woff2?|ttf|ico)(\?|$)', u, re.I):
            continue
        if 'homepageapi' in u:              # 已证明不认 PC 会话
            continue
        out.append(r)
    return out

def _shape_brief(blobs, limit=2):
    '''把 JSON 结构压成「顶层有哪些键」——用来在日志里认出陌生格式（不含内容）。'''

    def desc(o):
        if isinstance(o, dict):
            return '{' + ','.join(list(o.keys())[:12]) + '}'
        if isinstance(o, list):
            return '[%d]%s' % (len(o), desc(o[0]) if o else '')
        return type(o).__name__

    out = []
    for b in blobs[:limit]:
        try:
            j = json.loads(b.get('b') or '')
        except Exception:
            continue
        out.append(f'{str(b.get('u') or '').split('?')[0][-40:]!s} {desc(j)!s}')
    return ' | '.join(out)[:300]

def find_hwnd():
    '''找宠物自己的窗口句柄。

    **绝不能按标题 FindWindowW**：桌面上「鲸鱼娘.lnk」让 explorer 建了一个
    `Windows.Internal.Shell.TabProxyWindow`，标题也叫「鲸鱼娘」，而且比真窗口
    先被枚举到。之前按标题找就一直拿到这个代理窗口（680×430、位置也不对），
    于是穿透轮询/拖动/置顶全在操作错误的窗口 —— 表现就是「拖不动、点不准」。

    正确做法：枚举顶层窗口，只认属于当前进程、且类名是 WinForms 窗体的那个。
    '''

    try:
        if _HWND and _u32.IsWindow(_HWND):
            p = ctypes.wintypes.DWORD()
            _u32.GetWindowThreadProcessId(_HWND, ctypes.byref(p))
            if p.value == os.getpid():
                return _HWND
    except Exception:
        pass
    result = [0]
    pid = os.getpid()
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.c_long)
    cls_buf = ctypes.create_unicode_buffer(256)
    txt_buf = ctypes.create_unicode_buffer(256)
    def _cb(h, _):
        p = ctypes.wintypes.DWORD()
        try:
            _u32.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid:
                cls_buf[0] = '\0'
                _u32.GetClassNameW(h, cls_buf, 256)
                name = cls_buf.value or ''
                txt_buf[0] = '\0'
                _u32.GetWindowTextW(h, txt_buf, 256)
                # pywebview winforms 窗体类名形如 WindowsForms10.Window.8.app.0.xxx；
                # 同进程还会有一个无标题的隐藏辅助窗体，靠标题排除。
                if name.startswith('WindowsForms') and txt_buf.value == TITLE:
                    result[0] = h
                    return False
        except Exception:
            pass
        return True

    try:
        _u32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    if result[0]:
        globals()['_HWND'] = result[0]
    return result[0]

_u32 = ctypes.WinDLL('user32', use_last_error=True)
_u32.SetWindowPos.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
_u32.SetWindowPos.restype = ctypes.wintypes.BOOL
_u32.FindWindowW.argtypes = [ctypes.wintypes.LPCWSTR, ctypes.wintypes.LPCWSTR]
_u32.FindWindowW.restype = ctypes.wintypes.HWND
_u32.GetWindowThreadProcessId.argtypes = [ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.DWORD)]
_u32.GetWindowThreadProcessId.restype = ctypes.wintypes.DWORD
_u32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.c_long), ctypes.c_long]
_u32.EnumWindows.restype = ctypes.wintypes.BOOL
_u32.GetForegroundWindow.argtypes = []
_u32.GetForegroundWindow.restype = ctypes.wintypes.HWND
_u32.GetWindowRect.argtypes = [ctypes.wintypes.HWND, ctypes.POINTER(ctypes.wintypes.RECT)]
_u32.GetWindowRect.restype = ctypes.wintypes.BOOL
_u32.GetSystemMetrics.argtypes = [ctypes.c_int]
_u32.GetSystemMetrics.restype = ctypes.c_int
_u32.GetClassNameW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.LPWSTR, ctypes.c_int]
_u32.GetClassNameW.restype = ctypes.c_int
_u32.GetWindowTextW.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.LPWSTR, ctypes.c_int]
_u32.GetWindowTextW.restype = ctypes.c_int
_u32.IsWindow.argtypes = [ctypes.wintypes.HWND]
_u32.IsWindow.restype = ctypes.wintypes.BOOL
_u32.GetWindowLongW.argtypes = [ctypes.wintypes.HWND, ctypes.c_int]
_u32.GetWindowLongW.restype = ctypes.c_long
_u32.SetWindowLongW.argtypes = [ctypes.wintypes.HWND, ctypes.c_int, ctypes.c_long]
_u32.SetWindowLongW.restype = ctypes.c_long
_u32.IsZoomed.argtypes = [ctypes.wintypes.HWND]
_u32.IsZoomed.restype = ctypes.wintypes.BOOL


def _jwgl_pet_rect():
    """给教务登录窗对角定位用：返回桌宠窗口物理矩形 (l,t,r,b)，拿不到返回 None。"""
    try:
        h = find_hwnd()
        if not h:
            return None
        r = ctypes.wintypes.RECT()
        if _u32.GetWindowRect(h, ctypes.byref(r)):
            return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None
    return None

DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMSBT_NONE = 1

class _MARGINS(ctypes.Structure):
    _fields_ = [('cxLeftWidth', ctypes.c_int), ('cxRightWidth', ctypes.c_int), ('cyTopHeight', ctypes.c_int), ('cyBottomHeight', ctypes.c_int)]

_dwm = ctypes.WinDLL('dwmapi')
_dwm.DwmExtendFrameIntoClientArea.argtypes = [ctypes.wintypes.HWND, ctypes.POINTER(_MARGINS)]
_dwm.DwmExtendFrameIntoClientArea.restype = ctypes.c_long
_dwm.DwmSetWindowAttribute.argtypes = [ctypes.wintypes.HWND, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
_dwm.DwmSetWindowAttribute.restype = ctypes.c_long
_dwm.DwmGetWindowAttribute.argtypes = [ctypes.wintypes.HWND, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32]
_dwm.DwmGetWindowAttribute.restype = ctypes.c_long
HWND_TOPMOST = ctypes.wintypes.HWND(-1)
HWND_NOTOPMOST = ctypes.wintypes.HWND(-2)
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 8
SWP_NOSIZE = 1
SWP_NOMOVE = 2
SWP_NOZORDER = 4
SWP_NOACTIVATE = 16
SWP_SHOWWINDOW = 64
SWP_FRAMECHANGED = 32
_TOPMOST_WANTED = True

def is_topmost(hwnd=None):
    hwnd = hwnd or find_hwnd()
    if not hwnd:
        return False
    return bool(_u32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)

def apply_topmost(on, hwnd=None):
    """设置置顶。返回是否成功。

    hWndInsertAfter 必须用 HWND 类型（c_void_p）传，不能传 Python 的 -1。
    """
    global _TOPMOST_WANTED
    _TOPMOST_WANTED = bool(on)
    try:
        hwnd = hwnd or find_hwnd()
        if not hwnd:
            _dbg("topmost: 没找到窗口")
            return False
        ok = _u32.SetWindowPos(
            hwnd, HWND_TOPMOST if on else HWND_NOTOPMOST,
            0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
        )
        _dbg("topmost %s -> ok=%s bit=%s" % (on, bool(ok), is_topmost(hwnd)))
        return bool(ok)
    except Exception as e:
        _dbg("topmost 失败: %r" % (e,))
        return False

def reassert_topmost():
    """被别的操作（改扩展样式、窗口恢复）弄丢置顶时补回来。

    WS_EX_TOPMOST 也是扩展样式里的位，SetWindowLongW 整体重写样式时
    可能把它清掉；穿透轮询又每秒改好几次样式，所以每次改完都要补一次。
    """
    if not _TOPMOST_WANTED:
        return
    hwnd = find_hwnd()
    if hwnd and not is_topmost(hwnd):
        apply_topmost(True, hwnd)

WS_EX_TRANSPARENT = 32
WS_EX_LAYERED = 524288
GWL_EXSTYLE = -20
LWA_ALPHA = 2
RGN_OR = 2
REGION_EDGE_CSS = 7.0
DEFAULT_UI_PAD_CSS = 6.0

_gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)
_gdi32.CreateRectRgn.argtypes = [ctypes.c_int] * 4
_gdi32.CreateRectRgn.restype = ctypes.wintypes.HRGN
_gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
_gdi32.CreateRoundRectRgn.restype = ctypes.wintypes.HRGN
_gdi32.CombineRgn.argtypes = [
    ctypes.wintypes.HRGN, ctypes.wintypes.HRGN, ctypes.wintypes.HRGN, ctypes.c_int
]
_gdi32.CombineRgn.restype = ctypes.c_int
_gdi32.DeleteObject.argtypes = [ctypes.wintypes.HGDIOBJ]
_gdi32.DeleteObject.restype = ctypes.wintypes.BOOL
_u32.SetWindowRgn.argtypes = [ctypes.wintypes.HWND, ctypes.wintypes.HRGN, ctypes.wintypes.BOOL]
_u32.SetWindowRgn.restype = ctypes.wintypes.BOOL

def set_clickthrough(hwnd, on):
    """鼠标穿透：只翻转 WS_EX_TRANSPARENT 位。

    千万不要再补 WS_EX_LAYERED + SetLayeredWindowAttributes：
    逐像素透明是 DWM 合成的，加图层属性会把合成层顶掉，
    表现是整窗变黑或内容消失（这一版踩过两次）。
    """
    try:
        ex = _u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        want = (ex | WS_EX_TRANSPARENT) if on else (ex & ~WS_EX_TRANSPARENT)
        if want != ex:
            _u32.SetWindowLongW(hwnd, GWL_EXSTYLE, want)
            # 只改 GWL_EXSTYLE 时，Win32 命中测试/非客户帧可能继续使用旧样式。
            # SWP_FRAMECHANGED 强制提交样式；SWP_NOZORDER 保留当前置顶层级，
            # 不能再加 WS_EX_LAYERED/SetLayeredWindowAttributes（会破坏 DWM 逐像素合成）。
            _u32.SetWindowPos(
                hwnd, None, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
            )
            if not is_topmost(hwnd):
                apply_topmost(True, hwnd)
        return True
    except Exception:
        return False

def _mask_opaque(mask, u, v):
    """角色像素命中：u/v 是包围盒内的归一化坐标；掩码未就绪时退回矩形判定。"""
    if not mask:
        return True
    mw, mh, bits = mask
    ix, iy = int(u * mw), int(v * mh)
    for dy in (-1, 0, 1):    # 3×3 轻扩张：保留发丝/描边，又不把头顶空白吞成热区
        for dx in (-1, 0, 1):
            x, y = ix + dx, iy + dy
            if 0 <= x < mw and 0 <= y < mh and bits[y * mw + x]:
                return True
    return False

def _css_phys_floor(v, ratio):
    return int(math.floor(float(v) * ratio))

def _css_phys_ceil(v, ratio):
    return int(math.ceil(float(v) * ratio))

def _clamp_phys_rect(x1, y1, x2, y2, cw, ch):
    x1 = max(0, min(int(cw), x1))
    y1 = max(0, min(int(ch), y1))
    x2 = max(0, min(int(cw), x2))
    y2 = max(0, min(int(ch), y2))
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2

def _whale_mask_region_parts(rx, ry, rw, rh, mask, ratio, cw, ch):
    """把角色 alpha 掩码转成扫描线物理矩形；相邻一格扩张与 _mask_opaque 对齐。"""
    try:
        mw, mh, bits = mask
        if not mw or not mh or len(bits) < mw * mh or rw <= 0 or rh <= 0:
            return []
        cell_w = float(rw) * ratio / mw
        cell_h = float(rh) * ratio / mh
        parts = []
        for iy in range(mh):
            x = 0
            row = iy * mw
            while x < mw:
                if not bits[row + x]:
                    x += 1
                    continue
                x0 = x
                while x < mw and bits[row + x]:
                    x += 1
                gx0 = max(0, x0 - 1)
                gx1 = min(mw, x + 1)
                gy0 = max(0, iy - 1)
                gy1 = min(mh, iy + 2)
                x1 = _css_phys_floor(rx + gx0 * rw / mw, ratio)
                y1 = _css_phys_floor(ry + gy0 * rh / mh, ratio)
                x2 = _css_phys_ceil(rx + gx1 * rw / mw, ratio)
                y2 = _css_phys_ceil(ry + gy1 * rh / mh, ratio)
                rc = _clamp_phys_rect(x1, y1, x2, y2, cw, ch)
                if rc:
                    parts.append(rc + (0,))
        return parts
    except Exception:
        return []

def hit_region_parts(cw, ch, ratio, rects, mask):
    """生成窗口命中区域的物理像素片段。

    SetWindowRgn 同时决定绘制裁剪和系统命中测试。这里只纳入：
    边缘缩放条、可见 UI 矩形、角色非透明像素；矩形外的大片透明区域
    会被系统直接让给下层窗口，而不是只在网页 JS 里忽略点击。
    """
    cw, ch = int(cw), int(ch)
    ratio = max(0.01, float(ratio or 1.0))
    if cw <= 1 or ch <= 1:
        return []
    if not rects:
        return [(0, 0, cw, ch, 0)]

    parts = []
    edge = max(1, _css_phys_ceil(REGION_EDGE_CSS, ratio))
    for rc in (
        (0, 0, cw, edge), (0, ch - edge, cw, ch),
        (0, 0, edge, ch), (cw - edge, 0, cw, ch),
    ):
        clamped = _clamp_phys_rect(*rc, cw, ch)
        if clamped:
            parts.append(clamped + (0,))

    content_count = 0
    for item in rects or []:
        try:
            rx, ry, rw, rh, kind = item[:5]
            pad_css = float(item[5]) if len(item) > 5 and item[5] is not None else DEFAULT_UI_PAD_CSS
            radius_css = float(item[6]) if len(item) > 6 and item[6] is not None else 0.0
            if rw <= 1 or rh <= 1:
                continue

            if kind == 'whale':
                whale_parts = _whale_mask_region_parts(rx, ry, rw, rh, mask, ratio, cw, ch)
                if whale_parts:
                    parts.extend(whale_parts)
                    content_count += 1
                    continue
                # 掩码尚未就绪时保留整个角色包围盒，避免角色暂时完全点不到。
                pad_css = max(pad_css, 2.0)
                radius_css = max(radius_css, 10.0)

            pad = max(0.0, pad_css) * ratio
            x1 = _css_phys_floor(rx, ratio) - int(math.floor(pad))
            y1 = _css_phys_floor(ry, ratio) - int(math.floor(pad))
            x2 = _css_phys_ceil(rx + rw, ratio) + int(math.ceil(pad))
            y2 = _css_phys_ceil(ry + rh, ratio) + int(math.ceil(pad))
            clamped = _clamp_phys_rect(x1, y1, x2, y2, cw, ch)
            if not clamped:
                continue
            x1, y1, x2, y2 = clamped
            radius_phys = max(0.0, (radius_css + pad_css) * ratio)
            radius_phys = min(radius_phys, (x2 - x1) / 2.0, (y2 - y1) / 2.0)
            parts.append((x1, y1, x2, y2, int(round(radius_phys))))
            content_count += 1
        except Exception:
            continue

    if content_count == 0:
        return [(0, 0, cw, ch, 0)]
    return parts

def apply_window_hit_region(hwnd, cw, ch, ratio, rects, mask):
    """把命中片段合并为 GDI 窗口区域；成功后系统拥有该 HRGN。"""
    try:
        if not hwnd or cw <= 1 or ch <= 1:
            return False
        region = _gdi32.CreateRectRgn(0, 0, 0, 0)
        if not region:
            return False
        ok_any = False
        for x1, y1, x2, y2, radius in hit_region_parts(cw, ch, ratio, rects, mask):
            if radius > 1:
                diam = int(radius * 2)
                piece = _gdi32.CreateRoundRectRgn(x1, y1, x2 + 1, y2 + 1, diam, diam)
            else:
                piece = _gdi32.CreateRectRgn(x1, y1, x2, y2)
            if not piece:
                continue
            _gdi32.CombineRgn(region, region, piece, RGN_OR)
            _gdi32.DeleteObject(piece)
            ok_any = True
        if not ok_any:
            # v235：宁可整窗可点，也别给一个空区域——空区域会让桌宠「看起来消失」。
            _gdi32.DeleteObject(region)
            full = _gdi32.CreateRectRgn(0, 0, cw, ch)
            if not full:
                return False
            return bool(_u32.SetWindowRgn(hwnd, full, True))
        ok = _u32.SetWindowRgn(hwnd, region, True)
        if not ok:
            _gdi32.DeleteObject(region)
        return bool(ok)
    except Exception as e:
        _dbg(f'apply region failed: {e!r}')
        return False

_eval_lock = threading.Lock()

def _eval_async(win, script, drop_if_busy=False):
    '''在独立线程里串行执行 evaluate_js。

    两个坑都在实测里踩过：
    1. 直接在轮询线程里调会阻塞，点一次之后整个轮询卡死；
    2. 多个调用并发涌入会把 pywebview 的桥占满，页面跟着卡。
    所以这里统一走一个锁：目光跟随这类高频调用忙时直接丢，点击必须等锁。
    '''

    if win is None:
        return
    if drop_if_busy and _eval_lock.locked():
        return
    def _run():
        with _eval_lock:
            try:
                win.evaluate_js(script)
            except Exception as e:
                _dbg("eval failed: %r" % (e,))

    threading.Thread(target=_run, daemon=True).start()

MIN_FULL_W, MIN_FULL_H = 560, 400
MIN_RESIZE_W, MIN_RESIZE_H = 200, 250

def clickthrough_loop(app_api):
    '''穿透轮询 + 原生鼠标代理 + 拖边缘缩放。

逐像素透明之后窗口本身收不到「透明区域」的鼠标（交给下面的窗口了），
所以鼠标行为全由这里代劳：
  - 左键点击面板/角色 → evaluate_js 调前端 __tap / __petTap
  - 按住角色移动 → 拖窗口
  - 按住窗口边缘（6px 内）→ 改窗口尺寸，角色跟着缩放
  - 拖边缘/角色期间锁住穿透标志，否则窗口会从光标下被抽走
'''

    user32 = ctypes.windll.user32
    class POINT(ctypes.Structure):
        _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]

    EDGE = 6
    NEAR = 240
    poll = 0.04
    on = False
    was_down = False
    down_at = (0, 0)
    down_target = None
    drag_last = (0, 0)
    last_click = (0, 0, 0)
    resized = False
    region_geom = None
    region_active_hwnd = None
    last_region_apply = 0.0
    while True:
        time.sleep(poll)
        try:
            hwnd = find_hwnd()
            if not hwnd:
                poll = 0.2
                continue
            r = ctypes.wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            win_w = r.right - r.left
            win_h = r.bottom - r.top
            ratio = get_window_dpi_scale(hwnd, app_api.ratio or SCALE or 1.0)
            wcss = win_w / ratio
            hcss = win_h / ratio
            inside = r.left <= pt.x < r.right and r.top <= pt.y < r.bottom
            cx = (pt.x - r.left) / ratio
            cy = (pt.y - r.top) / ratio
            hit = False
            target = None
            if inside:
                z = ''
                if cx <= EDGE:
                    z += 'l'
                elif cx >= wcss - EDGE:
                    z += 'r'
                if cy <= EDGE:
                    z += 't'
                elif cy >= hcss - EDGE:
                    z += 'b'
                if z:
                    hit = True
                    target = 'edge:' + z
                else:
                    for rect_item in list(app_api.hit_rects):
                        rx, ry, rw, rh, kind = rect_item[:5]
                        if rx <= cx < rx + rw:
                            if ry <= cy < ry + rh:
                                if kind == 'whale' and not _mask_opaque(app_api.hit_mask, (cx - rx) / rw, (cy - ry) / rh):
                                    continue
                                hit = True
                                target = kind
                                break
            lmb = bool(user32.GetAsyncKeyState(1) & 32768)
            rmb = bool(user32.GetAsyncKeyState(2) & 32768)
            win = app_api._window
            far = pt.x < r.left - NEAR or pt.x > r.right + NEAR or pt.y < r.top - NEAR or pt.y > r.bottom + NEAR
            poll = 0.1 if far and not lmb and not rmb and not was_down else 0.04
            if lmb and not was_down:
                down_at = pt.x, pt.y
                drag_last = pt.x, pt.y
                down_target = target
                resized = False
            elif lmb and was_down and down_target and down_target.startswith('edge:'):
                dx = pt.x - drag_last[0]
                dy = pt.y - drag_last[1]
                if dx or dy:
                    drag_last = pt.x, pt.y
                    m = down_target[5:]
                    try:
                        mini_now = bool(load_state().get('collapsed'))
                    except Exception:
                        mini_now = r.right - r.left <= int(MINI_W * ratio) + 20
                    floor_w = MIN_RESIZE_W if mini_now else MIN_FULL_W
                    floor_h = MIN_RESIZE_H if mini_now else MIN_FULL_H
                    minw = int(floor_w * ratio)
                    minh = int(floor_h * ratio)
                    left, top = r.left, r.top
                    right, bottom = r.right, r.bottom
                    if 'l' in m:
                        left = min(left + dx, right - minw)
                    if 'r' in m:
                        right = max(right + dx, left + minw)
                    if 't' in m:
                        top = min(top + dy, bottom - minh)
                    if 'b' in m:
                        bottom = max(bottom + dy, top + minh)
                    set_rect(w=right - left, h=bottom - top, x=left, y=top)
                    app_api.px, app_api.py = left, top
                    app_api.cw, app_api.ch = right - left, bottom - top
                    resized = True
            elif lmb and was_down and down_target == 'whale':
                dx = pt.x - drag_last[0]
                dy = pt.y - drag_last[1]
                if dx or dy:
                    drag_last = pt.x, pt.y
                    app_api.px += dx
                    app_api.py += dy
                    set_rect(x=app_api.px, y=app_api.py)
            elif not lmb and was_down:
                moved = abs(pt.x - down_at[0]) + abs(pt.y - down_at[1])
                if down_target and down_target.startswith('edge:'):
                    if resized:
                        _dbg(f'resized to {app_api.cw!s}x{app_api.ch!s}')
                        st = load_state()
                        st.update({'x': app_api.px, 'y': app_api.py, 'w': app_api.cw, 'h': app_api.ch, 'wcss': int(round(app_api.cw / ratio)), 'hcss': int(round(app_api.ch / ratio))})
                        save_state(st)
                elif moved < 8 and down_target and win is not None:
                    _dbg('native click %s at css %.0f,%.0f' % (down_target, cx, cy))
                    if down_target == 'whale':
                        _eval_async(win, 'window.__petTap && window.__petTap(%.1f)' % cy)
                    else:
                        _eval_async(win, 'window.__tap && window.__tap(%.1f, %.1f)' % (cx, cy))
                down_target = None
            was_down = lmb
            if lmb:
                continue

            # 首选窗口区域：WS_EX_TRANSPARENT 对非分层 WebView2 子窗口不可靠，
            # SetWindowRgn 裁掉透明空白后，系统会直接把点击路由给下层窗口。
            geom = (win_w, win_h, round(ratio, 3))
            # v235：展开/收起的那 700ms 里前端还在重排，别用中间态矩形重建窗口区域，
            # 否则角色会被裁掉、看起来像「桌宠消失了」。这期间沿用旧区域（大窗区域会被
            # 系统按新窗口尺寸裁掉，角色仍在），等 fitPet 报完新矩形再一次性切换。
            mode_switching = (time.time() - float(getattr(app_api, '_last_mode_request', 0) or 0)) < 0.7
            region_dirty = bool(getattr(app_api, 'hit_region_dirty', False)) and not mode_switching
            geom_changed = hwnd != region_active_hwnd or geom != region_geom
            now = time.time()
            if not mode_switching and (geom_changed or (region_dirty and now - last_region_apply >= 0.12)):
                region_ok = apply_window_hit_region(
                    hwnd, win_w, win_h, ratio, app_api.hit_rects, app_api.hit_mask
                )
                if region_ok:
                    if geom_changed:
                        _dbg('hit region %dx%d@%.2f rects=%d' % (win_w, win_h, ratio, len(app_api.hit_rects)))
                    region_active_hwnd = hwnd
                    region_geom = geom
                    app_api.hit_region_dirty = False
                    last_region_apply = now
                    if on:
                        set_clickthrough(hwnd, False)
                        on = False
                else:
                    region_active_hwnd = None

            if region_active_hwnd != hwnd:
                want = not hit
                ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                cur = bool(ex & WS_EX_TRANSPARENT)
                if want != cur and set_clickthrough(hwnd, want):
                    if want != on:
                        _dbg('ct -> %s inside=%s hit=%s rects=%d' % (want, inside, hit, len(app_api.hit_rects)))
                    on = want
        except Exception as e:
            _dbg(f'loop error: {e!r}')

def clamp_to_screen():
    '''把窗口整体拉回屏幕内。

    切换形态（展开/收起）、多屏或缩放变化后，窗口可能有一截跑到屏幕外，
    表现为「右边一半是黑的」。必须在最终尺寸确定之后再算一次。
    自动化测试用 WHALEPET_OFFSCREEN=1 时跳过，否则会把故意挪开的窗口又拉回来。
    '''

    if os.environ.get('WHALEPET_OFFSCREEN'):
        return
    try:
        hwnd = find_hwnd()
        if not hwnd:
            return
        r = ctypes.wintypes.RECT()
        _u32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        scr_w = _u32.GetSystemMetrics(0)
        scr_h = _u32.GetSystemMetrics(1)
        x = max(0, min(r.left, scr_w - w))
        y = max(0, min(r.top, scr_h - h))
        if (x, y) != (r.left, r.top):
            _dbg(f'clamp: {r.left!s},{r.top!s} -> {x!s},{y!s} ({w!s}x{h!s})')
            set_rect(x=x, y=y)
            _u32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)
            return
    except Exception as e:
        _dbg(f'clamp failed: {e!r}')

def apply_size(win, w, h, x=None, y=None):
    '''改窗口尺寸必须走 WinForms 的 Form.Size。

    直接用 SetWindowPos 改外层 HWND 时，WebView2 是 WinForms 的子控件，
    它不会重新布局 —— 结果是窗口变大了、页面还是原来那么小（面板被挤成一条）。
    '''

    from System import Action
    from System.Drawing import Point, Size
    def _apply():
        f = win.native
        f.Size = Size(int(w), int(h))
        if x is not None and y is not None:
            f.Location = Point(int(x), int(y))

    win.native.Invoke(Action(_apply))

def set_rect(w=None, h=None, x=None, y=None):
    """直接调 SetWindowPos。

    pywebview 的窗口尺寸在 Windows 上会被按「逻辑像素」钳到工作区高度，
    400×726 的窗口只能拿到一半（内容被裁成左上角）。这里绕开它自己设。
    """
    try:
        hwnd = find_hwnd()
        if not hwnd:
            return False
        r = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
        cur_w, cur_h = r.right - r.left, r.bottom - r.top
        w = cur_w if w is None else int(w)
        h = cur_h if h is None else int(h)
        x = r.left if x is None else int(x)
        y = r.top if y is None else int(y)
        size_changed = (w, h) != (cur_w, cur_h)
        if _WINDOW is not None and size_changed:
            try:
                # 只改 Size，位置交给后面的 SetWindowPos：
                # apply_size 是投递到 UI 线程异步执行的，如果把 Location 也写进去，
                # 它会晚于 SetWindowPos 生效，把位置又拉回旧值（踩过）。
                apply_size(_WINDOW, w, h)
            except Exception as e:
                _dbg("apply_size failed: %r" % (e,))
        # 无论走哪条路，最后都用 SetWindowPos 把位置尺寸钉死
        # （WinForms 的 Location 会自己按 DPI 缩放，不能全信）
        _u32.SetWindowPos(
            hwnd, None, x, y, w, h,
            SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW
        )
        # 改尺寸会让 DWM 的扩边区失效（展开/收起、拖边缘都见过整窗变灰），
        # 异步补一次玻璃板；只动位置时不补。
        if size_changed:
            _reassert_glass_async()
        # 尺寸/位置变化后 WinForms 可能重排 z 序，补一次置顶
        reassert_topmost()
        return True
    except Exception:
        return False

# ---- F6-4 全屏躲开：前台窗口占满整屏时把桌宠滑到屏幕边缘留一条缝，退出全屏回原位 ----
_FS_WATCH = {"active": False, "saved": None, "cover_samples": 0}
_FS_LOCK = threading.RLock()


def _fg_rect():
    """返回前台窗口句柄与其矩形；拿不到返回 None。"""
    hwnd = _u32.GetForegroundWindow()
    if not hwnd:
        return None
    r = ctypes.wintypes.RECT()
    if not _u32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return hwnd, r


def _rect_covers_screen(r):
    """矩形是否基本占满主屏；容忍 12px 边框误差。"""
    tol = 12
    sw = _u32.GetSystemMetrics(0)
    sh = _u32.GetSystemMetrics(1)
    return (r.left <= tol and r.top <= tol
            and r.right >= sw - tol and r.bottom >= sh - tol)


def _is_real_fullscreen(hwnd, r):
    """区分真全屏和普通最大化窗口。

    用户点桌宠外部时最常见的是最大化浏览器/IDE；这类窗口有 WS_MAXIMIZE，
    不应触发“滑到屏幕外再滑回”，否则桌宠会跟着每次失焦闪烁。
    游戏/视频的无边框全屏通常不是 SW_MAXIMIZE，仍会进入避让。
    """
    if not hwnd or not _rect_covers_screen(r):
        return False
    try:
        if _u32.IsZoomed(hwnd):
            return False
    except Exception:
        pass
    return True


def fullscreen_watch_loop():
    """每 2 秒看一次前台窗口；命中全屏才动作，状态切换时一次性滑动/还原，
    不抢焦点（SWP_NOACTIVATE），不改 z 序（SWP_NOZORDER）。
    """
    if os.environ.get('WHALEPET_OFFSCREEN'):
        return
    while True:
        try:
            time.sleep(2)
            hwnd = find_hwnd()
            fg = _fg_rect()
            covers = False
            if fg and hwnd and fg[0] != hwnd:
                covers = _is_real_fullscreen(fg[0], fg[1])
            # 连续两次（约 4s）占满才滑出，避免前台窗口切换瞬间的矩形抖动造成闪烁。
            if covers:
                _FS_WATCH["cover_samples"] = min(2, int(_FS_WATCH.get("cover_samples") or 0) + 1)
            else:
                _FS_WATCH["cover_samples"] = 0
            now = _FS_WATCH["cover_samples"] >= 2
            if now and not _FS_WATCH["active"]:
                r = ctypes.wintypes.RECT()
                if not _u32.GetWindowRect(hwnd, ctypes.byref(r)):
                    continue
                w, h = r.right - r.left, r.bottom - r.top
                sw = _u32.GetSystemMetrics(0)
                sh = _u32.GetSystemMetrics(1)
                cx, cy = (r.left + r.right) / 2, (r.top + r.bottom) / 2
                dl, dr, dt, db = cx, sw - cx, cy, sh - cy
                m = min(dl, dr, dt, db)
                if m == dl:
                    x, y = -w + 10, r.top
                elif m == dr:
                    x, y = sw - 10, r.top
                elif m == dt:
                    x, y = r.left, -h + 10
                else:
                    x, y = r.left, sh - 10
                with _FS_LOCK:
                    # 等锁期间用户可能已经展开/收起；锁内重新取矩形，避免保存旧形态。
                    r2 = ctypes.wintypes.RECT()
                    if _u32.GetWindowRect(hwnd, ctypes.byref(r2)):
                        r = r2
                        w, h = r.right - r.left, r.bottom - r.top
                    _FS_WATCH["saved"] = (r.left, r.top, w, h)
                    _u32.SetWindowPos(hwnd, None, int(x), int(y), w, h,
                                      SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW)
                    _FS_WATCH["active"] = True
                _dbg('fullscreen: pet slid to edge')
            elif not now and _FS_WATCH["active"] and _FS_WATCH["saved"]:
                with _FS_LOCK:
                    saved = _FS_WATCH["saved"]
                    if not saved:
                        continue
                    x, y, w, h = saved
                    # 用户在全屏期间点开面板会改变 collapsed；不能再把旧小窗尺寸恢复回去。
                    try:
                        want_mini = bool(load_state().get('collapsed'))
                        scale = float(SCALE or get_dpi_scale() or 1.0)
                        saved_mini = w <= int(MINI_W * scale) + 12
                        mode_changed = saved_mini != want_mini
                    except Exception:
                        mode_changed = False
                    if mode_changed:
                        _FS_WATCH["active"] = False
                        _FS_WATCH["saved"] = None
                        _dbg('fullscreen restore skipped: panel mode changed while away')
                    else:
                        _u32.SetWindowPos(hwnd, None, int(x), int(y), w, h,
                                          SWP_NOZORDER | SWP_NOACTIVATE | SWP_SHOWWINDOW)
                        _FS_WATCH["active"] = False
                        _FS_WATCH["saved"] = None
                        _dbg('fullscreen: pet restored')
        except Exception as e:
            _dbg(f'fullscreen watch: {e!r}')


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [('cbData', ctypes.wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_byte))]

def _blob(data: bytes):
    buf = ctypes.create_string_buffer(data, len(data))
    return _DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_byte))), buf

def _dpapi_protect(data):
    '''用当前 Windows 用户的 DPAPI 加密；换用户/换机器解不开。'''

    in_blob, _keep = _blob(data)
    out = _DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError('CryptProtectData failed: %s' % ctypes.GetLastError())
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)

def _dpapi_unprotect(data):
    in_blob, _keep = _blob(data)
    out = _DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError('CryptUnprotectData failed: %s' % ctypes.GetLastError())
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)

class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [('cbSize', ctypes.wintypes.UINT), ('dwTime', ctypes.wintypes.DWORD)]

def _rotate_backup():
    '''每天开机留一份 data.json 快照，最多留 7 天。

    原子写 + data.json.prev 只兜「写坏这一刻」；课表、待办、好感这些真正的大件
    还得能回到几天前，所以再加一层按日快照。
    '''

    p = _app_dir() / 'data.json'
    if not p.exists():
        return
    bdir = _app_dir() / 'backups'
    bdir.mkdir(parents=True, exist_ok=True)
    dst = bdir / ('data-%s.json' % time.strftime('%Y%m%d'))
    if dst.exists():
        return
    shutil.copyfile(p, dst)
    snaps = sorted(bdir.glob('data-*.json'))
    for old in snaps[:-7]:
        try:
            old.unlink()
        except Exception:
            continue

def _fg_app():
    '''前台窗口的进程名（只看是谁，不读标题和内容）。'''

    if not sys.platform.startswith('win'):
        return {'ok': False, 'err': 'win-only'}
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    k32 = ctypes.windll.kernel32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {'ok': False, 'err': 'no-fg'}
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return {'ok': False, 'err': 'no-pid'}
    if int(pid.value) == os.getpid():
        return {'ok': True, 'exe': '鲸鱼娘.exe', 'pid': int(pid.value), 'self': True}
    PROC_QUERY_LIMITED = 4096
    h = k32.OpenProcess(PROC_QUERY_LIMITED, False, pid.value)
    if not h:
        return {'ok': True, 'exe': '', 'pid': int(pid.value)}
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = wintypes.DWORD(len(buf))
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            exe = Path(buf.value).name
        else:
            exe = ''
    finally:
        k32.CloseHandle(h)
    return {'ok': True, 'exe': exe, 'pid': int(pid.value)}

def _global_idle_seconds():
    """全局键鼠空闲秒数；拿不到返回 None。

    GetLastInputInfo 只给 32 位 tick，49.7 天回绕一次，所以差值也按 32 位取模。
    这是「人是否在电脑前」的唯一依据，不再用桌宠窗口内的 mousemove。
    """
    try:
        info = _LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        now = ctypes.windll.kernel32.GetTickCount64() & 0xFFFFFFFF
        return ((now - int(info.dwTime)) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return None

def _ddg_url(href):
    '''DuckDuckGo 的结果链接是 //duckduckgo.com/l/?uddg=... 的跳转，解出真实地址。'''

    import urllib.parse
    h = str(href or '')
    if h.startswith('//'):
        h = 'https:' + h
    try:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(h).query)
        real = (q.get('uddg') or [''])[0]
        if real:
            return urllib.parse.unquote(real)[:300]
    except Exception:
        pass
    return h[:300]

class _DDGParser(html.parser.HTMLParser):
    '''从 html.duckduckgo.com 的页面里抠出标题 / 链接 / 摘要。'''

    def __init__(self):
        super().__init__()
        self.items = []
        self.cur = None
        self.mode = None

    def handle_starttag(self, tag, attrs):
        if tag != 'a':
            return
        a = dict(attrs)
        cls = a.get('class') or ''
        if 'result__a' in cls:
            self.cur = {'url': _ddg_url(a.get('href')), 'title': '', 'snippet': ''}
            self.mode = 'title'
            return
        if 'result__snippet' in cls:
            if self.cur is not None:
                self.mode = 'snippet'

    def handle_data(self, data):
        if self.mode:
            if self.cur is not None:
                if self.mode == 'title':
                    self.cur['title'] += data
                    return
                self.cur['snippet'] += data

    def handle_endtag(self, tag):
        if tag != 'a':
            return
        if self.mode == 'title' and self.cur is not None:
            self.items.append(self.cur)
            self.mode = None
            return
        if self.mode == 'snippet':
            self.mode = None


def _ddg_search(q, n):
    '''免注册的备用搜索：DuckDuckGo 的 HTML 接口。'''

    import urllib.parse
    import urllib.request
    url = 'https://html.duckduckgo.com/html/?' + urllib.parse.urlencode({'q': q})
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36', 'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.6'})
    with urllib.request.urlopen(req, timeout=15) as r:
        html_text = r.read().decode('utf-8', 'replace')
    p = _DDGParser()
    p.feed(html_text)
    out = []
    for it in p.items:
        t = ' '.join(it['title'].split())
        if t:
            out.append({'title': t[:120], 'url': it['url'], 'snippet': ' '.join(it['snippet'].split())[:300]})
            if not len(out) >= n:
                continue
        return out
    return out

def _strip_tags(s):
    import html as htmlmod
    return ' '.join(htmlmod.unescape(re.sub('<[^>]+>', '', str(s or ''))).split())

def _bing_search(q, n):
    '''免注册的备用搜索：Bing 网页版（国内可达，DuckDuckGo 常被挡）。'''

    import urllib.parse
    import urllib.request
    url = 'https://cn.bing.com/search?' + urllib.parse.urlencode({'q': q, 'count': max(10, n * 2), 'setlang': 'zh-cn'})
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36', 'Accept-Language': 'zh-CN,zh;q=0.9'})
    with urllib.request.urlopen(req, timeout=15) as r:
        txt = r.read().decode('utf-8', 'replace')
    out = []
    for b in re.split('<li class="b_algo', txt)[1:]:
        m = re.search('<h2[^>]*>[^<]*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
        if not m:
            m = re.search('<a[^>]+href="(https?://[^"]+)"[^>]*><h2[^>]*>(.*?)</h2>', b, re.S)
        if not m:
            continue
        u = _strip_tags(m.group(1))
        t = _strip_tags(m.group(2))
        if not u.startswith('http') or not t:
            continue
        c = re.search('<p[^>]*class="[^"]*b_lineclamp[^"]*"[^>]*>(.*?)</p>', b, re.S) or re.search('<p[^>]*>(.*?)</p>', b, re.S)
        s = _strip_tags(c.group(1)) if c else ''
        out.append({'title': t[:120], 'url': u[:300], 'snippet': s[:300]})
        if not len(out) >= n:
            continue
        return out
    return out

def _new_run_id():
    '''给一次后台任务起个能追的名字。同一件事重发时前端会带原来的 ID 过来。'''

    raw = '%f|%d|%d|%f' % (time.time(), os.getpid(), threading.get_ident(), time.perf_counter())
    return 'r' + hashlib.sha1(raw.encode('utf-8')).hexdigest()[:12]


def _bridge_guard(fn):
    '''给 js_api 写入/读取加在途计数，退出前据此等回执落地。'''

    @functools.wraps(fn)
    def inner(self, *a, **k):
        try:
            with self._bridge_lock:
                self._in_bridge = int(getattr(self, '_in_bridge', 0)) + 1
        except Exception:
            return fn(self, *a, **k)
        try:
            return fn(self, *a, **k)
        finally:
            try:
                with self._bridge_lock:
                    self._in_bridge = max(0, int(getattr(self, '_in_bridge', 1)) - 1)
            except Exception:
                pass

    return inner


class Api:
    def __init__(self):
        self._window = None
        self._tray = None
        self._unread = {}          # v198：外部消息未读计数 {src: n}，供托盘菜单显示
        self._state = load_state()
        self.px = int(self._state.get('x', px(1180)))
        self.py = int(self._state.get('y', px(220)))
        self.cw = px(int(self._state.get('wcss') or FULL_W))
        self.ch = px(int(self._state.get('hcss') or FULL_H))
        self.ratio = SCALE
        self.desired_mini = bool(self._state.get('collapsed'))
        self._last_mode_request = 0.0
        self._last_mode_apply = 0.0
        self.hit_rects = []
        self.hit_mask = None
        self.hit_region_dirty = True
        self.top = bool(self._state.get('pin', True))
        self._chat_win = None
        self._chat_win_dead = None
        self._chat_state = 'none'     # none / open / closing
        self._chat_seq = 0
        self._win_lock = threading.RLock()
        self._quit_stage = 'boot'
        self._port = 0
        self._chat_url = ''
        self._bg_cache = None      # 后台任务台账（v147）：运行 ID / 尝试 ID / 最终状态
        self._domain_store = None
        if DomainStore is not None:
            try:
                self._domain_store = DomainStore(_app_dir() / 'domain.db',
                                                 data_path=_app_dir() / 'data.json')
            except Exception as e:
                _dbg('[domain] open fail %r' % (e,))
        # v183：学习域（待办/提醒/今晚计划）的业务读写搬进 Python
        self._dsvc = None
        self._study_hub = None
        self._data_obj = {}
        self._pending_sync = {}
        # v183：往主窗推数据的进行中计数。退出前要等它归零再销毁窗口，
        # 否则销毁中的 WebView2 被 evaluate_js 撞上就是 0xE0434352。
        self._push_lock = threading.Lock()
        self._pushing = 0
        # v278：跨进程专注状态同步。学习平台独立进程直接写共享 domain.db 的
        # focus_live / focus 域，主窗收不到自己的推送；后台线程轮询域版本，
        # 有变化就把权威值经 __domainSync 推回主窗，暂停/继续/结束立刻对表。
        self._sync_rev = {}
        self._sync_order_lock = threading.RLock()
        self._focus_watch_thread = None
        self._focus_watch_stop = None
        # v183：桥接调用在途计数。退出时要等它归零再销毁窗口——WebView2 在
        # 销毁时还有 pywebview 的回执要写回，就是 0xE0434352 的来源。
        self._bridge_lock = threading.Lock()
        self._in_bridge = 0
        if self._domain_store is not None:
            try:
                self._dsvc = DomainService(self._domain_store, data_provider=lambda: self._data_obj)
            except Exception as e:
                _dbg('[domain] service fail %r' % (e,))
        self._actions = ActionCenter(APPROVE_TTL, store=self._domain_store)  # v170：统一动作草案/确认/回执
        self._approval_lock = threading.RLock()
        self._approval_policy = approval_policy.load_policy(APPROVAL_CFG)
        self._proc = ProcManager(_app_dir() / 'proc_logs')  # v210：命令/长任务进程中心
        declared = set()
        for spec in AGENT_TOOLS:
            try:
                fn = spec.get('function') or {}
                if fn.get('name'):
                    declared.add(str(fn['name']))
            except Exception:
                pass
        self._tool_router = AgentToolRouter(
            self, self.BACKEND_TOOLS, self.LEARN_TOOLS, self.LEARN_CONFIRM,
            plugin_host=lambda: PLUGIN_HOST,
            plugin_confirm=PLUGIN_CONFIRM,
            ui_confirm=UI_CONFIRM,
            declared_tools=declared,
            timeout=25,
            permission_decider=self.approval_decision,
        )

    def _win_of(self, tag):
        """按窗口标签取 pywebview 窗口：'chat' 是独立聊天窗，其余都算桌宠主窗。"""

        if tag == 'chat':
            w = getattr(self, '_chat_win', None)
            if w is not None and getattr(self, '_chat_state', 'none') == 'open':
                return w
        return self._window

    def _chat_base_url(self):
        if not self._chat_url:
            if not self._port:
                return None
            self._chat_url = 'http://127.0.0.1:%d/index.html?mode=chat&v=%d' % (self._port, int(time.time()))
        return self._chat_url

    def _big_geometry(self):
        """大窗几何：跟随桌宠所在显示器工作区（总表 13.8）。"""
        try:
            hwnd = find_hwnd()
        except Exception:
            hwnd = None
        wa = monitor_workarea_near(hwnd)
        return big_window_rect(wa), wa

    def _apply_chat_rect(self, w, x, y, bw, bh):
        def work():
            try:
                w.show()
            except Exception:
                pass
            try:
                w.move(int(x), int(y))
            except Exception:
                pass
            try:
                w.resize(int(bw), int(bh))
            except Exception:
                pass
        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(4)

    def _chat_eval_async(self, w, js):
        def work():
            try:
                w.evaluate_js(js)
            except Exception as e:
                _dbg('[chatwin] eval fail %r' % (e,))
        threading.Thread(target=work, daemon=True).start()

    def open_big(self, page=None):
        '''js_api：把聊天窗放大居中（总表 13.8），可带当前页；单例，不另开第二扇。

        本轮采用「同一聊天窗放大/切页」而非第三扇并存窗：后端向聊天窗的流式与
        域同步是定点推送，第三扇窗会漏推并增加 WebView2 销毁崩溃面。
        '''
        page = str(page or '').strip()
        if page not in ('today', 'todo', 'focus', 'weekly', 'chat'):
            page = ''
        return self.open_chat(big=True, page=(page or None))

    def open_chat(self, big=False, page=None):
        '''js_api：开一个单独的聊天窗口；已经开着就拉到前面，不重复建。

        big=True 时按所在屏工作区 80% 居中放大；page 指定打开后切到的 cw 页。
        '''

        w = getattr(self, '_chat_win', None)
        if w is not None:
            try:
                w.show()
            except Exception:
                pass
            if big:
                try:
                    (x, y, bw, bh), _wa = self._big_geometry()
                    self._apply_chat_rect(w, x, y, bw, bh)
                    self._chat_big = True
                    if page:
                        self._chat_eval_async(
                            w, 'window.__bigGoto && window.__bigGoto(%s)' % json.dumps(page))
                except Exception as e:
                    _dbg('[chatwin] big apply fail %r' % (e,))
            return {'ok': True, 'already': True, 'big': bool(big)}
        base = self._chat_base_url()
        if base is None:
            return {'ok': False, 'err': '本地服务还没起来'}
        url = base
        extra = []
        if big:
            extra.append('big=1')
        if page in ('today', 'todo', 'focus', 'weekly'):
            extra.append('page=' + page)
        if extra:
            url += '&' + '&'.join(extra)
        if getattr(self, '_quitting', False):
            return {'ok': False, 'err': '正在退出，先别再开窗'}
        self._chat_seq += 1
        seq = self._chat_seq
        _life('chat-open-begin', seq=seq, big=bool(big), page=page or '')
        box = {}
        if big:
            try:
                (bx, by, bw, bh), _wa = self._big_geometry()
            except Exception:
                bx = int(self.px / (SCALE or 1)) + 40
                by = int(self.py / (SCALE or 1)) + 20
                bw, bh = 1000, 760
        else:
            if 'WHALEPET_CHAT_X' in os.environ or 'WHALEPET_CHAT_Y' in os.environ:
                bx = int(os.environ.get('WHALEPET_CHAT_X', int(self.px / (SCALE or 1)) + 40))
                by = int(os.environ.get('WHALEPET_CHAT_Y', int(self.py / (SCALE or 1)) + 20))
            else:
                # v234：普通聊天窗也居中弹出；以前贴着桌宠偏在右下角，用户反馈像没居中。
                try:
                    wa = monitor_workarea_near(find_hwnd())
                    bx = int(round(float(wa['x']) + (float(wa['w']) - CHAT_W) / 2.0))
                    by = int(round(float(wa['y']) + (float(wa['h']) - CHAT_H) / 2.0))
                except Exception:
                    bx = int(self.px / (SCALE or 1)) + 40
                    by = int(self.py / (SCALE or 1)) + 20
            bw, bh = CHAT_W, CHAT_H
        def _mk():
            try:
                cw = webview.create_window(
                    TITLE + ' · 聊天', url=url, js_api=self,
                    width=bw, height=bh, min_size=(420, 520),
                    x=bx, y=by,
                    frameless=False, easy_drag=False, resizable=True, on_top=False,
                    background_color='#FBF8F2')
                box['w'] = cw
                with self._win_lock:
                    self._chat_win = cw
                    self._chat_win_dead = None
                    self._chat_state = 'open'
                    self._chat_big = bool(big)

                def _closed():
                    self._chat_closed(seq, by='events')

                try:
                    cw.events.closed += _closed
                except Exception:
                    pass
            except Exception as e:
                box['err'] = e

        th = threading.Thread(target=_mk, daemon=True)
        th.start()
        th.join(6)
        if box.get('err') is not None:
            _dbg(f'[chatwin] open fail {box.get("err")!r}')
            _life('chat-open-fail', seq=seq, err=str(box.get('err'))[:80])
            return {'ok': False, 'err': str(box.get('err'))[:160]}
        _life('chat-open', seq=seq, big=bool(big))
        return {'ok': True, 'already': False, 'big': bool(big)}

    def _chat_closed(self, seq, by='events'):
        '''独立窗真的关掉之后收状态，只认当前这扇窗的序号。'''

        with self._win_lock:
            if seq and seq != getattr(self, '_chat_seq', 0):
                _life('chat-closed-stale', seq=seq, cur=getattr(self, '_chat_seq', 0), by=by)
                return
            self._chat_win = None
            self._chat_state = 'none'
            self._chat_big = False
        _life('chat-closed', seq=seq, by=by, quit=self._quit_stage)

    def _destroy_window(self, w, tag='win'):
        '''窗口销毁唯一入口：同一个窗口只销毁一次，销毁前先等在途回执落地。

        双击销毁（close_chat 的延迟销毁和退出流程撞上）在 pywebview 里会让
        WebView2 撞上已释放的对象，进程以 0xE0434352 退出。'''

        if w is None:
            return False
        if getattr(w, '_whale_dead', False):
            _life('destroy-skip', tag=tag, why='already')
            return False
        try:
            w._whale_dead = True
        except Exception:
            pass
        deadline = time.time() + 1.5
        while time.time() < deadline and int(getattr(self, '_in_bridge', 0)) > 0:
            time.sleep(0.02)
        try:
            w.destroy()
        except Exception as e:
            _dbg('[%s] destroy fail %r' % (tag, e))
            _life('destroy-fail', tag=tag, err=str(e)[:80])
            return False
        _life('destroy-ok', tag=tag)
        return True

    def close_chat(self, reason=None):
        '''js_api：关掉独立聊天窗（桌宠继续）。

        v182：销毁推迟到这次桥接调用返回之后。以前在窗口自己的回调里
        destroy，pywebview 还要把返回值写回那个已经销毁的 WebView2，实测
        会抛 System.NullReferenceException，进程以 0xE0434352 退出。
        '''

        with self._win_lock:
            w = getattr(self, '_chat_win', None)
            if w is None:
                self._chat_state = 'none'
                return {'ok': True, 'already': True}
            self._chat_win = None
            self._chat_win_dead = w
            self._chat_state = 'closing'
            seq = self._chat_seq
        _life('chat-close', seq=seq, reason=reason or 'ui')

        def _destroy():
            ok = self._destroy_window(w, tag='chat')
            if ok:
                _life('chat-destroyed', seq=seq)
            with self._win_lock:
                if seq == getattr(self, '_chat_seq', 0) and self._chat_win is None:
                    self._chat_state = 'none'

        t = threading.Timer(0.25, _destroy)
        t.daemon = True
        t.start()
        return {'ok': True}

    def chat_win_state(self):
        '''js_api：调试用，独立窗口开没开。'''

        return {'ok': True, 'open': getattr(self, '_chat_win', None) is not None,
                'state': getattr(self, '_chat_state', 'none')}

    # ---- v157：学习数据的窄接口（C 批） ----
    # 独立聊天窗不直接写 data.json，所有读写都转给桌宠主窗执行，
    # 主窗再把结果交回来。这样两扇窗看到的永远是同一份已提交状态。
    _learn_ops = {}
    _learn_lock = threading.Lock()

    def _call_main_js(self, js, timeout=20):
        w = getattr(self, '_window', None)
        if w is None:
            return {'ok': False, 'err': '桌宠主窗还没就绪'}
        if getattr(self, '_quitting', False):
            # 退出途中不往窗口里执行 JS（销毁中的 WebView2 再被回调会崩）
            return {'ok': False, 'err': '程序正在退出'}
        box = {}

        def work():
            try:
                box['v'] = w.evaluate_js(js)
            except Exception as e:
                box['e'] = e

        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(timeout)
        if t.is_alive():
            return {'ok': False, 'err': '桌宠没响应（超时）'}
        if 'e' in box:
            _dbg(f'[learn] js fail {box["e"]!r}')
            return {'ok': False, 'err': str(box['e'])[:160]}
        v = box.get('v')
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except Exception:
                return {'ok': False, 'err': '返回格式不对'}
        return v if isinstance(v, dict) else {'ok': False, 'err': '桌宠没装学习接口'}

    def _domain_svc(self):
        '''取学习域服务；分域库没打开时返回 None，由调用方给出明确的失败状态。'''
        svc = getattr(self, '_dsvc', None)
        if svc is not None:
            return svc
        store = getattr(self, '_domain_store', None)
        if store is None or DomainService is None:
            return None
        try:
            svc = DomainService(store, data_provider=lambda: self._data_obj,
                                mem_writer=self.mem_write,
                                goal_writer=self.goals_write)
            self._dsvc = svc
            return svc
        except Exception as e:
            _dbg('[domain] service rebuild fail %r' % (e,))
            return None

    FOCUS_SYNC_DOMAINS = ('focus_live', 'focus')

    def _push_domain_sync(self, payload, retry=True):
        '''把 Python 已提交的域数据推给主窗，让界面立刻用上权威结果。

        推不到（窗口忙、正在关）就先记下来，下次 `save_data` 或取快照时再补。
        退出途中一律不往窗口里执行 JS：v182 的教训是销毁中的 WebView2 再被
        回调一次就会抛 NullReferenceException（退出码 0xE0434352）。
        '''
        if not isinstance(payload, dict) or not payload.get('domain'):
            return False
        domain = str(payload.get('domain'))
        try:
            rev = int(payload.get('rev') or 0)
        except Exception:
            rev = 0
        lock = getattr(self, '_sync_order_lock', None)
        if lock is None:
            lock = threading.RLock()
            self._sync_order_lock = lock
        # 串行推送；专注域带版本守卫，迟到旧包直接丢弃，避免双进程同时写时
        # 旧状态把新状态盖回去（主窗自身写入与跨进程轮询可能交错）。
        with lock:
            if domain in self.FOCUS_SYNC_DOMAINS and rev > 0:
                seen = getattr(self, '_sync_rev', None)
                if not isinstance(seen, dict):
                    seen = {}
                    self._sync_rev = seen
                last = int(seen.get(domain) or 0)
                if last > 0 and rev <= last:
                    pend = getattr(self, '_pending_sync', None)
                    if isinstance(pend, dict):
                        pend.pop(domain, None)
                    _life('domain-sync-skip', domain=domain, rev=rev, last=last)
                    return True
            if getattr(self, '_quitting', False) or getattr(self, '_window', None) is None:
                if retry and isinstance(getattr(self, '_pending_sync', None), dict):
                    self._pending_sync[domain] = dict(payload)
                _life('domain-sync', domain=domain, rev=rev, ok=False,
                      err='quitting' if getattr(self, '_quitting', False) else 'no-window')
                return False
            with self._push_lock:
                self._pushing = int(getattr(self, '_pushing', 0)) + 1
            try:
                ok = self._push_domain_sync_inner(payload, retry, domain)
            finally:
                with self._push_lock:
                    self._pushing = max(0, int(getattr(self, '_pushing', 1)) - 1)
            if ok and domain in self.FOCUS_SYNC_DOMAINS and rev > 0:
                seen = getattr(self, '_sync_rev', None)
                if not isinstance(seen, dict):
                    seen = {}
                    self._sync_rev = seen
                if rev > int(seen.get(domain) or 0):
                    seen[domain] = rev
            return ok

    def _push_domain_sync_inner(self, payload, retry, domain):
        js = 'window.__domainSync ? window.__domainSync(%s) : false' % json.dumps(
            payload, ensure_ascii=False)
        res = self._call_main_js(js, timeout=1.5)
        ok = bool(res.get('ok')) and res.get('err') != '桌宠没装学习接口'
        if ok:
            pend = getattr(self, '_pending_sync', None)
            if isinstance(pend, dict):
                pend.pop(domain, None)
            _life('domain-sync', domain=domain, rev=int(payload.get('rev') or 0), ok=True)
        else:
            if retry and isinstance(getattr(self, '_pending_sync', None), dict):
                self._pending_sync[domain] = dict(payload)
            _life('domain-sync', domain=domain, rev=int(payload.get('rev') or 0), ok=False,
                  err=str(res.get('err') or '')[:40])
        return ok

    def _flush_pending_sync(self):
        pend = getattr(self, '_pending_sync', None)
        if not isinstance(pend, dict) or not pend:
            return 0
        n = 0
        for domain in list(pend.keys()):
            if self._push_domain_sync(pend[domain], retry=False):
                n += 1
        return n

    # ---- v278：跨进程专注状态同步 ----
    def _focus_sync_baseline(self):
        '''启动基线：记下当前 focus_live / focus 版本，避免把旧数据重推一遍。'''
        store = getattr(self, '_domain_store', None)
        if store is None:
            return {}
        try:
            vs = store.domain_versions(self.FOCUS_SYNC_DOMAINS)
        except Exception:
            vs = {}
        return {name: int((vs or {}).get(name) or 0) for name in self.FOCUS_SYNC_DOMAINS}

    def _focus_watch_tick(self, seen):
        '''检查共享 domain.db 里专注相关域的版本；有变化就推给主窗。

        学习平台是独立进程，直接写共享库而不会调用主进程的 _push_domain_sync；
        轮询到版本变化后按同一份 __domainSync 协议补推 focus_live / focus，
        界面就能立刻停表、续上或收掉结束卡。返回本轮推送结果便于测试断言。
        '''
        store = getattr(self, '_domain_store', None)
        if store is None or not isinstance(seen, dict):
            return []
        try:
            versions = store.domain_versions(self.FOCUS_SYNC_DOMAINS)
        except Exception as e:
            _dbg('[focus-sync] version fail %r' % (e,))
            return []
        pushed = []
        tried = set()
        for name in self.FOCUS_SYNC_DOMAINS:
            rev = int((versions or {}).get(name) or 0)
            prev = int(seen.get(name) or 0)
            if rev <= prev:
                continue
            try:
                items, v2 = store.read_domain_versioned(
                    name, {} if name == 'focus_live' else [])
            except Exception as e:
                _dbg('[focus-sync] read %s fail %r' % (name, e))
                continue
            if int(v2 or 0) > prev:
                rev = int(v2 or 0)
            seen[name] = rev
            tried.add(name)
            payload = {'domain': name, 'items': items, 'rev': rev,
                       'touched': [], 'kind': 'focus_sync'}
            ok = False
            try:
                ok = bool(self._push_domain_sync(payload, retry=True))
            except Exception as e:
                _dbg('[focus-sync] push %s fail %r' % (name, e))
            pushed.append({'domain': name, 'rev': rev, 'ok': ok})
        # 上次没推成功（比如主窗还在加载）会留在 pending，顺手重试
        pend = getattr(self, '_pending_sync', None)
        if isinstance(pend, dict):
            for name in self.FOCUS_SYNC_DOMAINS:
                if name in tried:
                    continue
                p = pend.get(name)
                if not isinstance(p, dict):
                    continue
                try:
                    self._push_domain_sync(p, retry=True)
                except Exception as e:
                    _dbg('[focus-sync] retry %s fail %r' % (name, e))
        return pushed

    def _focus_watch_loop(self, seen=None, interval=0.5):
        if not isinstance(seen, dict):
            seen = self._focus_sync_baseline()
        ev = getattr(self, '_focus_watch_stop', None)
        while not getattr(self, '_quitting', False) and not (ev is not None and ev.is_set()):
            try:
                self._focus_watch_tick(seen)
            except Exception as e:
                _dbg('[focus-sync] loop fail %r' % (e,))
            wait = max(0.1, float(interval or 0.5))
            if ev is not None:
                ev.wait(wait)
            else:
                time.sleep(wait)

    def _start_focus_watch(self, interval=0.5):
        if os.environ.get('WHALEPET_NO_FOCUS_WATCH'):
            return None
        if getattr(self, '_domain_store', None) is None:
            return None
        t = getattr(self, '_focus_watch_thread', None)
        if t is not None and t.is_alive():
            return t
        seen = self._focus_sync_baseline()
        ev = threading.Event()
        self._focus_watch_stop = ev
        t = threading.Thread(target=self._focus_watch_loop, args=(seen, interval),
                             daemon=True, name='focus-sync')
        self._focus_watch_thread = t
        t.start()
        return t

    @_bridge_guard
    def learn_snapshot(self):
        '''js_api：学习快照。数据全部读 SQLite（v197 起含计时器实时态）。'''
        svc = self._domain_svc()
        if svc is None:
            return {'ok': False, 'code': 'E_NO_DOMAIN',
                    'err': '分域库没打开，读不到学习数据；重启一次或看 debug.log 的 [domain] 行'}
        try:
            snap = svc.snapshot()
        except Exception as e:
            _dbg('[domain] snapshot fail %r' % (e,))
            return {'ok': False, 'code': 'E_SNAPSHOT', 'err': '学习数据读不出来：%s' % str(e)[:80]}
        pend = getattr(self, '_pending_sync', None)
        if isinstance(pend, dict) and pend:
            threading.Thread(target=self._flush_pending_sync, daemon=True).start()
        return snap

    @_bridge_guard
    def plan_draft(self, args=None):
        '''js_api：只读的今晚草案。由 Python 领域服务按同一份 SQLite 数据算。'''
        svc = self._domain_svc()
        if svc is None:
            return {'ok': False, 'reason': '分域库没打开，排不出今晚的安排', 'blocks': [], 'conflicts': []}
        try:
            return svc.plan_draft(args or {})
        except Exception as e:
            _dbg('[domain] plan_draft fail %r' % (e,))
            return {'ok': False, 'reason': '排安排时出错了：%s' % str(e)[:80],
                    'blocks': [], 'conflicts': []}

    def _push_stale_align(self, stale):
        '''被版本守卫拦下的域：由这边把权威数据推回界面（界面不再自己调 js_api）。'''

        store = getattr(self, '_domain_store', None)
        if store is None or not stale:
            return 0
        n = 0
        for name in stale:
            try:
                items = store.read_domain(name, {} if name in ('checkins', 'persona') else [])
                payload = {'domain': name, 'items': items,
                           'rev': int(store.domain_version(name)), 'touched': [], 'kind': 'align'}
                if self._push_domain_sync(payload, retry=True):
                    n += 1
            except Exception as e:
                _dbg('[domain] align push fail %s: %r' % (name, e))
        return n

    @_bridge_guard
    def domain_read(self, domain):
        '''js_api：按域取权威数据（旧窗写回被拦下时，界面用它重新对齐）。'''
        store = getattr(self, '_domain_store', None)
        if store is None:
            return {'ok': False, 'err': '分域库没打开'}
        name = str(domain or '')
        if name not in ('todos', 'dues', 'focus', 'focus_live', 'courses', 'checkins', 'checkin_tasks',
                        'memory', 'persona'):
            return {'ok': False, 'err': '不支持读这个域：' + name}
        try:
            items = store.read_domain(name, {} if name in ('checkins', 'persona', 'focus_live') else [])
            return {'ok': True, 'domain': name, 'items': items,
                    'rev': int(store.domain_version(name))}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:120]}

    @_bridge_guard
    def focus_recall_saved(self, at=None, text='', rev=None):
        '''js_api：主窗保存回顾后，把同一轮已提交正文和修订号推给独立聊天窗。'''

        cw = getattr(self, '_chat_win', None)
        if cw is None or getattr(self, '_chat_state', 'none') != 'open':
            return {'ok': True, 'sent': False, 'state': getattr(self, '_chat_state', 'none')}
        js = 'window.__fxRemoteRecall ? window.__fxRemoteRecall(%s, %s, %s) : null' % (
            json.dumps(str(at or '')), json.dumps(str(text or ''), ensure_ascii=False),
            json.dumps(int(rev or 0)))
        box = {}

        def work():
            try:
                box['v'] = cw.evaluate_js(js)
            except Exception as e:
                box['e'] = e

        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(5)
        if 'e' in box:
            _dbg('[focus] recall sync fail %r' % (box['e'],))
            return {'ok': False, 'err': str(box['e'])[:120]}
        return {'ok': True, 'sent': True}

    @_bridge_guard
    def learn_apply(self, op):
        '''js_api：带操作 ID 的写入。同一 ID 重复提交只执行一次，回同一份结果。'''

        op = op or {}
        oid = str(op.get('op_id') or '').strip()
        if not oid:
            return {'ok': False, 'err': '缺少操作 ID'}
        with self._learn_lock:
            cached = self._learn_ops.get(oid)
        if cached is not None:
            out = dict(cached)
            out['dedup'] = True
            _life('write-dedup', op=oid[:24], kind=op.get('kind'), win=op.get('win') or 'main')
            return out
        # v182：窗口正在关或程序正在退出时不再受理新的窗口写入，返回可重试的结果。
        win_tag = str(op.get('win') or 'main')
        if getattr(self, '_quitting', False) or (
                win_tag == 'chat' and getattr(self, '_chat_state', 'none') not in ('open', 'none')):
            _life('write-refused', op=oid[:24], kind=op.get('kind'), win=win_tag,
                  stage=self._quit_stage, chat=getattr(self, '_chat_state', 'none'))
            return {'ok': False, 'err': '窗口正在关闭，这次没有写入', 'code': 'E_WIN_CLOSING'}
        t0 = time.time()
        _life('write-begin', op=oid[:24], kind=op.get('kind'), win=win_tag,
              chat=getattr(self, '_chat_state', 'none'))
        kind = str(op.get('kind') or '')
        svc = self._domain_svc()
        if kind in DOMAIN_PY_KINDS and svc is None:
            # 已经接管的域只走 Python 一条路：库打不开就明确说，不偷偷改回网页侧
            _life('write-end', op=oid[:24], kind=kind, ok=False, src='python',
                  err='E_NO_DOMAIN', ms=int((time.time() - t0) * 1000))
            return {'ok': False, 'code': 'E_NO_DOMAIN',
                    'err': '分域库没打开，这次没有写入；重启一次或看 debug.log 的 [domain] 行'}
        if svc is not None and kind in DOMAIN_PY_KINDS:
            # v183：待办/提醒由 Python 在 SQLite 事务里改，界面读已提交的结果
            res = svc.apply(op)
            sync = res.pop('sync', None) if isinstance(res, dict) else None
            _life('write-end', op=oid[:24], kind=kind, ok=bool(res.get('ok')),
                  ms=int((time.time() - t0) * 1000), chat=getattr(self, '_chat_state', 'none'),
                  quit=self._quit_stage, err=str(res.get('err') or '')[:40], src='python')
            if res.get('ok') and sync:
                # v188：记忆写入要同时推 memory（条目）与 memory_file（文本）两个域
                if isinstance(sync, list):
                    for s in sync:
                        self._push_domain_sync(s)
                else:
                    self._push_domain_sync(sync)
            if res.get('ok'):
                with self._learn_lock:
                    self._learn_ops[oid] = dict(res)
                    if len(self._learn_ops) > 300:
                        for k in list(self._learn_ops)[:100]:
                            self._learn_ops.pop(k, None)
            else:
                _dbg(f'[domain] op {kind!r} fail {res.get("err")!r}')
            return res
        # v197：旧主窗 JS 业务桥（__learnApplyLocal）已退役。所有写入都走
        # Python 域服务；没接管的操作明确报错，不再偷偷回退到网页侧执行。
        _life('write-end', op=oid[:24], kind=kind, ok=False, src='python',
              err='E_NOT_MIGRATED', ms=int((time.time() - t0) * 1000))
        return {'ok': False, 'code': 'E_NOT_MIGRATED',
                'err': '这个操作还没搬到 Python：' + kind}

    @_bridge_guard
    def domain_commit(self, payload):
        '''js_api：网页域写入的事务提交口（v185）。

        网页算好新值后交给 Python，在 SQLite 事务里整域替换并涨域版本；
        从此 data.json 只是界面缓存，`save_data` 不再做整份 sync_from_data。
        带域版本守卫：网页手里的版本比库旧时拒收（业务层刚改过），把权威值推回去。
        同一 op_id 重放不重复涨版本。
        '''
        p = payload if isinstance(payload, dict) else {}
        domains = p.get('domains')
        if not isinstance(domains, dict) or not domains:
            return {'ok': True, 'revs': {}}
        store = getattr(self, '_domain_store', None)
        if store is None:
            return {'ok': False, 'code': 'E_NO_DOMAIN', 'err': '分域库没打开，这次没有提交'}
        oid = str(p.get('op_id') or '').strip()
        action = str(p.get('action') or 'web_commit')
        base = p.get('revs') if isinstance(p.get('revs'), dict) else {}
        if oid:
            with self._learn_lock:
                cached = self._learn_ops.get('commit:' + oid)
            if cached is not None:
                out = dict(cached)
                out['dedup'] = True
                return out
        revs, errs, stale = {}, [], []
        for name, value in domains.items():
            if name not in DOMAIN_SPECS:
                continue
            try:
                cur = int(store.domain_version(name))
            except Exception:
                cur = 0
            seen = base.get(name)
            try:
                seen = int(seen) if seen is not None else None
            except Exception:
                seen = None
            if seen is not None and cur > seen:
                stale.append(name)
                revs[name] = cur
                continue
            # v195 P0：网页手里没有这个域的版本（seen=None，典型是缺 data.json
            # 后按空档启动），且提交的是空值、库里却有数据时，绝不能整域清空。
            # 按 stale 处理并把权威值推回界面；用户正常删空时会带着当前 rev，走上面的版本判断放行。
            if seen is None and cur > 0 and _domain_value_empty(name, value):
                try:
                    existing = store.read_domain(name, None)
                except Exception:
                    existing = None
                if not _domain_value_empty(name, existing):
                    stale.append(name)
                    revs[name] = cur
                    _dbg('[domain] blocked unhydrated empty commit: %s rev=%d' % (name, cur))
                    continue
            try:
                r = store.replace_domain(name, value, source='web_commit',
                                         action=action, note=oid[:40], bump=True)
                if not isinstance(r, dict) or not r.get('ok'):
                    err = r.get('err') if isinstance(r, dict) else '存储返回格式不正确'
                    _dbg('[domain] commit %s fail %r' % (name, err))
                    errs.append('%s:%s' % (name, str(err or '写入失败')[:60]))
                    continue
                revs[name] = int(r.get('version') or 0)
            except Exception as e:
                _dbg('[domain] commit %s fail %r' % (name, e))
                errs.append('%s:%s' % (name, str(e)[:60]))
        if stale:
            threading.Thread(
                target=lambda names=list(stale): (time.sleep(0.03), self._push_stale_align(names)),
                daemon=True).start()
        if errs:
            return {'ok': False, 'err': '；'.join(errs)[:200], 'revs': revs, 'stale': stale}
        out = {'ok': True, 'revs': revs}
        if stale:
            out['stale'] = stale
        if oid:
            with self._learn_lock:
                self._learn_ops['commit:' + oid] = dict(out)
                if len(self._learn_ops) > 300:
                    for k in list(self._learn_ops)[:100]:
                        self._learn_ops.pop(k, None)
        return out

    LEARN_TOOLS = {
        'todo_add', 'todo_update', 'todo_done', 'todo_entry_add', 'todo_entry_toggle',
        'todo_entry_delete', 'checkin_add', 'checkin_mark', 'countdown_add',
        'plan_apply', 'reminder_add', 'week_mark', 'mistake_add', 'mistake_update', 'mistake_delete',
        'mistake_check', 'mistake_week', 'memory_delete', 'memory_update',
        'sprint_start', 'sprint_day', 'sprint_check',
    }
    # v158：这几样是「写」。Agent 说要改，先出一张确认卡，主人点头才落库。
    # v223：打卡创建/标记也走 Python 学习域确认卡，避免批准后误调被 Python 接管禁用的网页工具。
    # v271：学习计划写工具已从桌宠移除（只保留只读 review_list），不在这里出确认卡。
    LEARN_CONFIRM = {'todo_add', 'todo_update', 'todo_done', 'todo_entry_add',
                     'todo_entry_toggle', 'todo_entry_delete', 'checkin_add', 'checkin_mark',
                     'focus_start', 'focus_recall', 'plan_apply', 'day_log',
                     'sprint_start', 'sprint_day', 'sprint_check'}
    # v172：文件/笔记写入也走同一张动作卡，不再各用一套 PENDING 令牌。
    FILE_CONFIRM = {'file_write', 'note_append', 'sticker_save'}
    # v173：插件/UI 的有副作用动作用包装动作，由路由在确认后执行。
    TOOL_CONFIRM = {'plugin_tool', 'ui_tool'}
    # v210：本机命令、后台长任务、插件开关走同一套确认卡。
    # v211：打开教务登录窗会发起真实登录/抓取流程，同样先确认。
    HOST_CONFIRM = {'shell_exec', 'proc_start', 'plugin_admin', 'jwgl_open'}

    def _learn_desc(self, name, args):
        args = args or {}
        if name == 'file_write':
            path = str(args.get('path') or '').strip()
            return '写入 %s' % (path or '一个文件')
        if name == 'note_append':
            title = str(args.get('title') or '').strip()
            return '往笔记收件箱追加一条%s' % (('：' + title[:30]) if title else '')
        if name == 'sticker_save':
            who = str(args.get('name') or args.get('path') or args.get('url') or args.get('source') or '').strip()
            return '把这张图存进 LLBot 表情包库%s' % (('：' + who[:46]) if who else '')
        text = str(args.get('text') or '').strip()
        tid = str(args.get('id') or '').strip()
        if not text and tid:
            try:
                snap = self.learn_snapshot() or {}
                for t in (snap.get('todos') or []):
                    if t.get('id') == tid:
                        text = str(t.get('text') or '')
                        break
            except Exception:
                text = ''
        if not text:
            text = str(args.get('task') or '').strip()
        who = '「%s」' % text if text else '这条待办'
        if name == 'todo_add':
            when = str(args.get('date') or '')[:10]
            at = str(args.get('at') or '')[:16]
            return '加一条待办：%s%s' % (who, ('（' + (when or at) + '）') if (when or at) else '')
        if name == 'todo_done':
            return '把 %s 标成完成' % who
        if name == 'todo_update':
            bits = []
            if args.get('text'):
                bits.append('内容改成「%s」' % str(args.get('text')).strip()[:40])
            if args.get('date'):
                bits.append('日期改到 ' + str(args.get('date'))[:10])
            if args.get('clear_at'):
                bits.append('提醒取消')
            elif args.get('at'):
                bits.append('提醒改到 ' + str(args.get('at'))[:16])
            return '把 %s 的%s' % (who, '、'.join(bits) or '时间')
        if name == 'focus_start':
            mins = int(args.get('minutes') or 25)
            return '为 %s 开一轮 %d 分钟专注' % (who, mins)
        if name == 'focus_recall':
            say = str(args.get('text') or '').strip()
            return '把这轮的回顾记下来%s' % (('：' + say[:30]) if say else '')
        if name == 'plan_apply':
            blocks = args.get('blocks') if isinstance(args.get('blocks'), list) else []
            date = str(args.get('date') or '')[:10]
            head = '把今晚安排写进待办（%s）：' % (date or '今天')
            if not blocks:
                return head + '还没有具体时段'
            return head + '、'.join('%s %s' % (str(b.get('start') or '?'), str(b.get('text') or '')[:18])
                                    for b in blocks[:4] if isinstance(b, dict)) + ('…' if len(blocks) > 4 else '')
        if name == 'day_log':
            day = str(args.get('day') or '')[:10]
            bits = []
            if args.get('study_min') not in (None, ''):
                bits.append('学习 %s 分钟' % args.get('study_min'))
            if args.get('play_min') not in (None, ''):
                bits.append('娱乐 %s 分钟' % args.get('play_min'))
            topics = args.get('topics')
            if isinstance(topics, list) and topics:
                bits.append('、'.join(str(x) for x in topics[:5]))
            if not bits and str(args.get('note') or '').strip():
                bits.append(str(args.get('note')).strip()[:30])
            verb = '改成' if str(args.get('mode') or '') == 'set' else '记'
            return '%s一条学习自述%s：%s' % (
                verb, ('（%s）' % day[5:]) if day else '', '，'.join(bits) or '今天')
        if name == 'sprint_start':
            title = str(args.get('title') or '').strip()
            end = str(args.get('end') or '')[:10]
            daily = str(args.get('daily') or '').strip()
            return '建立小计划「%s」（到 %s%s）' % (
                title or '未命名', end or '未填日期', ('，每天' + daily) if daily else '')
        if name in ('sprint_day', 'sprint_check'):
            day = str(args.get('day') or '')[:10] or '今天'
            bits = []
            if args.get('plan') is not None:
                bits.append('安排：' + str(args.get('plan') or '').strip()[:30])
            if args.get('note') is not None:
                bits.append('进度：' + str(args.get('note') or '').strip()[:30])
            if args.get('done') is not None:
                bits.append({1: '完成', 0: '没做', -1: '清除打卡'}.get(args.get('done'), '打卡状态更新'))
            verb = '打卡' if name == 'sprint_check' else '更新'
            return '%s小计划 %s：%s' % (verb, day[5:] if len(day) == 10 else day,
                                       '，'.join(bits) or '今日状态')
        if name == 'review_add':
            label = ' · '.join(x for x in (str(args.get('subject') or '').strip(),
                                           str(args.get('chapter') or '').strip()) if x)
            stages = args.get('stages') if isinstance(args.get('stages'), list) else []
            return '排一条复习「%s」%s%s' % (
                label or '计划',
                ('（' + str(args.get('date'))[:10] + '）') if args.get('date') else '',
                ('（含 %d 个小阶段）' % len(stages)) if stages else '')
        if name == 'review_done':
            return '把复习计划标成%s' % ('完成' if args.get('done', True) else '未完成')
        if name == 'review_plan_ai':
            items = args.get('items') if isinstance(args.get('items'), list) else []
            return '批量排 %d 条复习计划' % len(items)
        if name == 'review_stage_add':
            return '给学习计划加小阶段「%s」' % str(args.get('text') or '').strip()[:30]
        if name == 'review_stage_toggle':
            return '把学习计划的小阶段标成%s' % ('完成' if args.get('done', True) else '未完成')
        if name == 'review_stage_delete':
            return '删掉学习计划的一个小阶段'
        return '动一下学习记录（%s）' % name

    def _action_target(self, win=None, win_tag=None):
        if win is not None:
            return win
        if win_tag:
            return self._win_of(str(win_tag))
        return self._window

    # ---------- v226：分级免确认 ----------
    def _approval_allowed(self):
        with self._approval_lock:
            return list((self._approval_policy or {}).get('allow') or [])

    def approval_allows_everything(self):
        with self._approval_lock:
            return str((self._approval_policy or {}).get('mode') or 'safe') == 'all'

    def _approval_wrap(self, scope, name, args):
        name = str(name or '')
        args = args if isinstance(args, dict) else {}
        if scope == 'plugin':
            return 'plugin_tool', {'name': name, 'args': args}
        if scope in ('ui', 'learn_ui'):
            return 'ui_tool', {'name': name, 'args': args}
        return name, args

    def approval_decision(self, scope, name, args=None):
        """AgentToolRouter 调用：判断当前动作是否命中本机低风险免确认名单。"""
        kind, payload = self._approval_wrap(scope, name, args)
        info = approval_policy.info(kind, payload, self._approval_allowed(),
                                   self.approval_allows_everything())
        info['scope'] = scope
        return info

    def approval_action_info(self, kind, args=None):
        """确认卡事件使用：告诉前端这张卡能否提供“以后同类直接执行”。"""
        return approval_policy.info(kind, args, self._approval_allowed(),
                                    self.approval_allows_everything())

    def approval_policy_get(self):
        with self._approval_lock:
            policy = approval_policy.load_policy(APPROVAL_CFG)
            self._approval_policy = policy
        items = [{'key': k, 'label': approval_policy.label_for(k)}
                 for k in policy.get('allow') or []]
        return {
            'ok': True,
            'policy': policy,
            'mode': policy.get('mode') or 'safe',
            'allowAll': policy.get('mode') == 'all',
            'items': items,
            'catalog': [{'key': k, 'label': v} for k, v in approval_policy.REMEMBERABLE.items()],
            'warning': '全部放行后，命令、文件写入/删除、QQ/微信发送、插件与登录等动作也不会再弹确认。',
        }

    def approval_policy_set_mode(self, payload=None):
        p = payload if isinstance(payload, dict) else {}
        mode = 'all' if str(p.get('mode') or '') == 'all' else 'safe'
        with self._approval_lock:
            res = approval_policy.set_mode(APPROVAL_CFG, mode, confirm=bool(p.get('confirm')))
            if res.get('ok'):
                self._approval_policy = res.get('policy') or approval_policy.load_policy(APPROVAL_CFG)
        return res

    def approval_policy_apply_preset(self, payload=None):
        p = payload if isinstance(payload, dict) else {}
        preset = str(p.get('preset') or '').strip()
        with self._approval_lock:
            res = approval_policy.apply_preset(
                APPROVAL_CFG, preset, confirm=bool(p.get('confirm')))
            if res.get('ok'):
                self._approval_policy = res.get('policy') or approval_policy.load_policy(APPROVAL_CFG)
        return res

    def approval_policy_allow(self, payload=None):
        p = payload if isinstance(payload, dict) else {}
        key = str(p.get('key') or approval_policy.normalize_key(p.get('kind'), p.get('args')) or '').strip()
        if not key:
            return {'ok': False, 'err': '缺少要授权的动作'}
        with self._approval_lock:
            res = approval_policy.grant(APPROVAL_CFG, key)
            if res.get('ok'):
                self._approval_policy = res.get('policy') or approval_policy.load_policy(APPROVAL_CFG)
        return res

    def approval_policy_revoke(self, payload=None):
        p = payload if isinstance(payload, dict) else {}
        key = str(p.get('key') or '').strip()
        if not key:
            return {'ok': False, 'err': '缺少要撤销的动作'}
        with self._approval_lock:
            res = approval_policy.revoke(APPROVAL_CFG, key)
            if res.get('ok'):
                self._approval_policy = res.get('policy') or approval_policy.load_policy(APPROVAL_CFG)
        return res

    def approval_auto_apply(self, kind, args=None):
        """路由命中授权后直接执行；执行前再次做策略和并发守卫，避免配置被绕过。"""
        args = args if isinstance(args, dict) else {}
        decision = approval_policy.info(kind, args, self._approval_allowed(),
                                         self.approval_allows_everything())
        if not decision.get('auto'):
            return {'ok': False, 'need_approve': True,
                    'summary': '这类操作仍需你确认：%s' % decision.get('label')}
        inner_kind = str(kind or '')
        inner_args = args
        if kind in ('ui_tool', 'plugin_tool'):
            inner_kind = str(args.get('name') or '')
            inner_args = args.get('args') if isinstance(args.get('args'), dict) else {}
        guard = self._learn_guard_for(inner_kind, inner_args)
        bad = self._action_guard_error(guard or {})
        if bad:
            return {'ok': False, 'need_approve': True, 'stale': True, 'summary': bad}
        oid = 'auto:%s:%d' % (approval_policy.normalize_key(kind, args), int(time.time() * 1000))
        try:
            result = self._action_apply_op(kind, args, oid)
        except Exception as ex:  # noqa: BLE001
            _dbg('[approval] auto apply %s fail %r' % (kind, ex))
            return {'ok': False, 'need_approve': True,
                    'summary': '自动执行没成功，还是请你点一次确认：%s' % str(ex)[:100]}
        if isinstance(result, dict):
            result['autoApproved'] = True
            result['approvalLabel'] = decision.get('label')
        return result

    def _action_emit(self, rec, win=None, win_tag=None):
        if not rec or not rec.get('ok') or not rec.get('action_id'):
            return
        full = rec
        if not isinstance(rec.get('args'), dict):
            try:
                stored = self._actions.record(rec.get('action_id'))
                if isinstance(stored, dict):
                    full = stored
            except Exception:
                full = rec
        pinfo = self.approval_action_info(full.get('kind'), full.get('args') or {})
        self._agent_event({
            'type': 'approve',
            'token': rec.get('action_id') or '',
            'action_id': rec.get('action_id') or '',
            'run_id': rec.get('run_id') or '',
            'step': rec.get('step') or 0,
            'name': rec.get('kind') or '',
            'desc': rec.get('desc') or '',
            'permKey': pinfo.get('key') or '',
            'permLabel': pinfo.get('label') or '',
            'rememberable': bool(pinfo.get('rememberable')),
        }, self._action_target(win, win_tag))

    def _action_desc(self, kind, args):
        if kind in self.FILE_CONFIRM:
            return self._learn_desc(kind, args)
        if kind in self.TOOL_CONFIRM:
            return self._tool_action_desc(kind, args)
        if kind in self.HOST_CONFIRM:
            return self._host_action_desc(kind, args)
        return self._learn_desc(kind, args)

    def _host_action_desc(self, kind, args):
        """v210：命令 / 后台任务 / 插件开关确认卡上的人话描述。"""
        args = args or {}
        if kind in ('shell_exec', 'proc_start'):
            cmd = str(args.get('command') or '').strip().replace('\r', ' ').replace('\n', ' ')
            cwd = str(args.get('cwd') or '').strip()
            head = '运行命令' if kind == 'shell_exec' else '启动长期任务'
            where = ('（目录 %s）' % cwd) if cwd else ''
            return '%s%s：%s' % (head, where, cmd[:160])
        if kind == 'jwgl_open':
            return '打开教务登录/课表抓取窗口（需要你本人登录或过滑块），查到课表后自动导入'
        if kind == 'plugin_admin':
            pid = str(args.get('pid') or '').strip()
            on = bool(args.get('on'))
            name = pid
            try:
                if PLUGIN_HOST is not None and pid in getattr(PLUGIN_HOST, 'meta', {}):
                    name = PLUGIN_HOST.meta[pid].get('name') or pid
            except Exception:
                pass
            return ('启用插件「%s」' % name) if on else ('停用插件「%s」' % name)
        return '执行本机动作：%s' % (kind or '未知')

    def _tool_action_desc(self, kind, args):
        args = args or {}
        name = str(args.get('name') or '').strip()
        inner = args.get('args') if isinstance(args.get('args'), dict) else {}
        if kind == 'plugin_tool':
            if name == 'app_open':
                return '打开 %s' % str(inner.get('target') or '一个程序/网址')[:80]
            if name == 'clip_set':
                return '把一段文字放进剪贴板：%s' % str(inner.get('text') or '')[:30]
            if name == 'code_run':
                return '在本机跑一段 Python：%s' % str(inner.get('code') or '')[:40]
            if name == 'fs_write':
                return '写文件：%s' % str(inner.get('path') or '')[:100]
            if name == 'fs_trash':
                return '把 %s 挪进回收站' % str(inner.get('path') or '')[:100]
            if name in ('qq_send', 'wx_send'):
                return '在 %s 上发给 %s' % ('QQ' if name == 'qq_send' else '微信',
                                             str(inner.get('to') or '')[:40])
            if name in ('qq_mute', 'px_qq_mute'):
                en = inner.get('enable', True)
                off = en is False or str(en).strip().lower() in ('0', 'false', 'no', 'off', '关', '关闭', '取消')
                if inner.get('all'):
                    tgt = '所有 QQ 群'
                else:
                    tgt = 'QQ 群 %s' % str(inner.get('group') or inner.get('id') or '?')[:40]
                return 'QQ 免打扰：%s%s' % ('取消 ' if off else '开启 ', tgt)
            return '执行插件工具：%s' % (name or '未知')
        if kind == 'ui_tool':
            if name == 'schedule_add':
                return '新增定时「%s」%s' % (str(inner.get('title') or '')[:30],
                                              (' ' + str(inner.get('time') or '')[:5]) if inner.get('time') else '')
            if name == 'schedule_update':
                return '修改定时规则：%s' % str(inner.get('keyword') or inner.get('title') or '')[:30]
            if name == 'schedule_delete':
                return '删掉定时规则：%s' % str(inner.get('keyword') or '')[:30]
            if name == 'memory_add':
                return '记一条长期记忆：%s' % str(inner.get('text') or '')[:40]
            if name == 'memory_delete':
                return '删掉一条长期记忆：%s' % str(inner.get('keyword') or inner.get('id') or '')[:40]
            if name == 'memory_update':
                return '改写一条长期记忆：%s -> %s' % (
                    str(inner.get('from') or '')[:24], str(inner.get('to') or '')[:30])
            if name == 'goal_add':
                return '记一个目标：%s' % str(inner.get('title') or '')[:40]
            if name == 'goal_update':
                return '更新目标：%s' % str(inner.get('keyword') or '')[:40]
            if name == 'todo_delete':
                return '删除待办：%s' % str(inner.get('keyword') or '')[:40]
            if name == 'todo_entry_add':
                return '给待办补一条进展：%s' % str(inner.get('text') or '')[:40]
            if name == 'todo_entry_toggle':
                return '勾选待办子项：%s' % str(inner.get('keyword') or inner.get('id') or '')[:40]
            if name == 'todo_entry_delete':
                return '删除待办子项：%s' % str(inner.get('keyword') or inner.get('id') or '')[:40]
            if name in ('due_add', 'due_update', 'due_delete'):
                return '%s：%s' % ({'due_add': '加一个倒数日', 'due_update': '改倒数日',
                                     'due_delete': '删倒数日'}[name],
                                    str(inner.get('name') or inner.get('keyword') or '')[:40])
            if name in ('course_add', 'course_update', 'course_delete'):
                return '%s：%s' % ({'course_add': '加一门课', 'course_update': '改课表',
                                     'course_delete': '删课'}[name],
                                    str(inner.get('name') or inner.get('keyword') or '')[:40])
            if name == 'checkin_mark':
                return '给打卡任务打卡：%s' % str(inner.get('keyword') or '')[:40]
            if name == 'checkin_add':
                return '加一个打卡任务：%s' % str(inner.get('name') or '')[:40]
            if name == 'mistake_add':
                return '记一道错题：%s' % str(inner.get('title') or inner.get('text') or '')[:40]
            if name == 'mistake_delete':
                return '删除错题：%s' % str(inner.get('keyword') or '')[:40]
            if name == 'persona_set':
                return '改一下' + TITLE + '的说话方式'
            if name == 'week_save':
                return '保存这周的周报'
            if name == 'inbox_ack':
                return '把信箱消息标成已读'
            return '执行页面动作：%s' % (name or '未知')
        return '执行动作：%s' % (name or kind)

    def _learn_guard_for(self, kind, args):
        '''给按 id 的 Agent 写入留一份提交时的待办状态，执行前再核对。'''
        if kind not in ('todo_update', 'todo_done', 'focus_start'):
            return None
        tid = str((args or {}).get('id') or '').strip()
        if not tid:
            return None
        try:
            snap = self.learn_snapshot() or {}
            row = next((x for x in (snap.get('todos') or []) if str(x.get('id') or '') == tid), None)
        except Exception:
            row = None
        if not row:
            return None
        one = {'id': tid, 'text': str(row.get('text') or ''), 'done': bool(row.get('done'))}
        if kind == 'todo_update':
            one['date'] = str(row.get('date') or '')
            one['at'] = str(row.get('at') or '')
        return {'todos': [one]}

    def action_propose(self, payload=None, win_tag=None, win=None):
        '''js_api：创建一个待确认动作。本地快捷入口、Agent 和两步流程共用。'''
        p = payload if isinstance(payload, dict) else {}
        kind = str(p.get('kind') or p.get('name') or '').strip()
        args = p.get('args')
        if not isinstance(args, dict):
            args = {k: v for k, v in p.items()
                    if k not in ('kind', 'name', 'desc', 'action_id', 'op_id', 'run_id', 'step', 'guard', 'emit')}
        if (kind not in self.LEARN_CONFIRM and kind not in self.FILE_CONFIRM
                and kind not in self.TOOL_CONFIRM and kind not in self.HOST_CONFIRM):
            return {'ok': False, 'err': '这个动作不用确认：%s' % (kind or '空')}
        if kind == 'file_write':
            target = under_roots(args.get('path'), files_cfg())
            if not target:
                return {'ok': False, 'err': '这个路径不在白名单里，写不了'}
        if kind == 'note_append' and not str(args.get('text') or '').strip():
            return {'ok': False, 'err': '笔记内容空着'}
        desc = str(p.get('desc') or '').strip() or self._action_desc(kind, args)
        guard = p.get('guard') if isinstance(p.get('guard'), dict) else None
        if not guard:
            guard = self._learn_guard_for(kind, args)
        rec = self._actions.propose(
            kind, args, desc=desc,
            run_id=str(p.get('run_id') or ''), step=int(p.get('step') or 0),
            action_id=str(p.get('action_id') or ''), op_id=str(p.get('op_id') or ''),
            guard=guard)
        if rec.get('ok') and rec.get('status') == 'pending' and self.approval_allows_everything():
            applied = self.action_apply(rec.get('action_id'), True)
            if isinstance(applied, dict):
                applied['autoApproved'] = True
                applied['approvalMode'] = 'all'
            return applied
        if rec.get('ok') and rec.get('created') and rec.get('status') == 'pending':
            emit = p.get('emit')
            if emit is None or str(emit).lower() not in ('0', 'false', 'no'):
                self._action_emit(rec, win, win_tag)
        if rec.get('ok') and not rec.get('summary') and rec.get('status') == 'pending':
            rec['summary'] = rec.get('desc') + '，等主人点头'
        return rec

    def action_flow(self, payload=None, win_tag=None, win=None):
        '''js_api：一次创建多个可分别确认的动作；共享 run_id。'''
        p = payload if isinstance(payload, dict) else {}
        run_id = str(p.get('run_id') or '') or _new_run_id()
        steps = p.get('steps') if isinstance(p.get('steps'), list) else []
        out = []
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                continue
            one = dict(step)
            one['run_id'] = run_id
            one['step'] = i
            if not one.get('action_id'):
                one['action_id'] = '%s:%d' % (run_id, i)
            out.append(self.action_propose(one, win_tag=win_tag, win=win))
        return {'ok': all(x.get('ok') for x in out) if out else False,
                'run_id': run_id, 'actions': out, 'count': len(out)}

    def _action_guard_error(self, guard):
        if not isinstance(guard, dict):
            return ''
        items = guard.get('todos') if isinstance(guard.get('todos'), list) else []
        if not items:
            return ''
        snap = self.learn_snapshot() or {}
        if snap.get('ok') is False:
            return '现在读不到待办，先等一下再确认。'
        rows = snap.get('todos') or []
        for want in items:
            if not isinstance(want, dict):
                continue
            tid = str(want.get('id') or '')
            got = next((x for x in rows if str(x.get('id') or '') == tid), None)
            if got is None:
                return '这条待办已经不在了，重新生成一次。'
            for key in ('text', 'date', 'at', 'done'):
                if key in want and str(got.get(key) if key != 'done' else bool(got.get(key))) != str(want.get(key) if key != 'done' else bool(want.get(key))):
                    return '这条待办在别的窗口已经改过了，先重新看一眼。'
        return ''

    def action_apply(self, action_id, yes=True):
        '''js_api：确认或取消一个动作；同一个 action_id 重放回原结果。'''
        aid = str(action_id or '').strip()
        rec = self._actions.record(aid)
        if rec is None:
            return {'ok': False, 'code': 'E_EXPIRED', 'err': '这条已经过期了',
                    'action_id': aid, 'status': 'expired'}
        guard = rec.get('guard') or {}
        def run(kind, args, op_id):
            bad = self._action_guard_error(guard)
            if bad:
                return {'ok': False, 'code': 'E_STALE', 'err': bad, 'summary': bad}
            return self._action_apply_op(kind, args, op_id)
        return self._actions.apply(aid, run, bool(yes))

    def action_cancel(self, action_id):
        return self._actions.cancel(str(action_id or ''))

    def action_status(self, action_id):
        return self._actions.status(str(action_id or ''))

    def action_execute(self, payload=None):
        '''js_api：执行一个已经由用户点过确认的动作（计划卡走这里）。'''
        p = payload if isinstance(payload, dict) else {}
        kind = str(p.get('kind') or p.get('name') or '').strip()
        args = p.get('args')
        if not isinstance(args, dict):
            args = {k: v for k, v in p.items()
                    if k not in ('kind', 'name', 'op_id', 'action_id', 'run_id', 'step', 'guard', 'desc', 'emit')}
        if not kind:
            return {'ok': False, 'err': '缺少动作类型'}
        rec = self._actions.execute(
            kind, args,
            lambda k, a, o: self._action_apply_op(k, a, o),
            op_id=str(p.get('op_id') or ''), action_id=str(p.get('action_id') or ''),
            run_id=str(p.get('run_id') or ''), step=int(p.get('step') or 0),
            desc=str(p.get('desc') or ''), guard=p.get('guard') if isinstance(p.get('guard'), dict) else None)
        return rec

    def learn_propose(self, name, args, win=None):
        '''兼容入口：把一次学习写入排成确认卡，返回令牌。'''
        return self.action_propose({
            'kind': str(name or ''), 'args': dict(args or {}),
            'desc': self._learn_desc(str(name or ''), dict(args or {})),
        }, win=win)


    def _action_apply_op(self, kind, args, oid):
        '''ActionCenter 的统一执行口：学习、文件、插件和 UI 动作都从这里落下。'''
        args = args or {}
        if kind in self.FILE_CONFIRM:
            return self._do_write(kind, args)
        if kind == 'shell_exec':
            return self._proc.run_sync(
                str(args.get('command') or ''),
                args.get('cwd') or None,
                float(args.get('timeout') or 20))
        if kind == 'proc_start':
            return self._proc.start(str(args.get('command') or ''), args.get('cwd') or None)
        if kind == 'plugin_admin':
            return self._plugin_admin_apply(args)
        if kind == 'jwgl_open':
            return self.jwgl_login_import()
        if kind == 'plugin_tool':
            return self._tool_router.execute_plugin(args.get('name'), args.get('args') or {})
        if kind == 'ui_tool':
            name = str(args.get('name') or '')
            # v188/v189：写入计算已搬进 Python 的工具（记忆 + 待办删/倒数日/课表/信箱），
            # Agent 不再回调网页 TOOL_IMPL，带全参数走 learn_apply 统一事务。
            if name in DOMAIN_PY_KINDS:
                op = {'op_id': oid, 'kind': name}
                a = args.get('args') or {}
                if isinstance(a, dict):
                    for k, v in a.items():
                        # 工具名占用 kind；定时任务自己的 daily/weekly 改叫 sched_kind，免得互相覆盖
                        if k == 'kind':
                            if name.startswith('schedule_'):
                                op['sched_kind'] = v
                            elif name.startswith('mistake_'):
                                op['item_kind'] = v
                            continue
                        if k == 'op_id':
                            continue
                        op[k] = v
                return self.learn_apply(op)
            return self._tool_router.execute_ui(name, args.get('args') or {}, self._window)
        return self._learn_apply_op(kind, args, oid)

    def _learn_apply_op(self, kind, args, oid):
        op = {'op_id': oid, 'kind': kind}
        if kind in ('mistake_add', 'mistake_update') and args.get('kind') not in (None, ''):
            op['item_kind'] = args.get('kind')
        for k in ('text', 'name', 'date', 'at', 'clear_at', 'keyword', 'id', 'entry_id', 'minutes',
                  'blocks', 'task', 'from', 'to', 'day', 'study_min', 'play_min', 'topics',
                  'mode', 'messages', 'source',
                  'title', 'start', 'end', 'daily', 'why', 'sid', 'active', 'done',
                  'subject', 'chapter', 'priority', 'items', 'category', 'tags', 'item_kind',
                  'plan_id', 'planId', 'stage_id', 'feedback', 'stages'):
            v = args.get(k)
            if v not in (None, ''):
                op[k] = v
        # sprint_day 的 plan/note 允许传空字符串清空，不能被通用空值过滤吞掉。
        for k in ('note', 'plan'):
            if k in args and args.get(k) is not None:
                op[k] = args.get(k)
        # 错题分类/标签允许用空串/空数组清空，同样不能被通用空值过滤吞掉。
        if kind in ('mistake_add', 'mistake_update'):
            for k in ('category', 'tags', 'item_kind'):
                if k in args and args.get(k) is not None:
                    op[k] = args.get(k)
        return self.learn_apply(op)

    def update_hitmask(self, m):
        '''js_api：前端量出角色实际像素后上报 64×64 透明度掩码。'''

        try:
            w, h = int(m.get('w') or 0), int(m.get('h') or 0)
            d = m.get('d') or []
            _dbg(f'[js] hitmask raw type={type(d).__name__!s} len={len(d) if hasattr(d, '__len__') else '?'!s} sample={repr(str(d)[:40])!s}')
            if w > 0:
                if h > 0:
                    if len(d) >= w * h:
                        def _bit(x):
                            try:
                                return 1 if int(x) else 0
                            except (TypeError, ValueError):
                                return 0

                        bits = bytes((_bit(x) for x in d[:w * h]))
                        new_mask = (w, h, bits)
                        if self.hit_mask != new_mask:
                            self.hit_mask = new_mask
                            self.hit_region_dirty = True
                        _dbg('[js] hitmask %dx%d opq=%d' % (w, h, sum(bits)))
                        return
                    return
                return
        except Exception:
            pass

    def update_rects(self, rects):
        """js_api：前端布局变化时上报可交互矩形列表。"""
        try:
            out = []
            for r in (rects or []):
                pad = r.get("pad")
                radius = r.get("radius")
                out.append((float(r.get("x", 0)), float(r.get("y", 0)),
                            float(r.get("w", 0)), float(r.get("h", 0)),
                            str(r.get("kind") or "ui"),
                            float(pad) if pad is not None else None,
                            float(radius) if radius is not None else None))
            if out != self.hit_rects:
                self.hit_rects = out
                self.hit_region_dirty = True
        except Exception:
            pass

    def log(self, msg):
        """js_api：前端可以在 debug.log 里留痕，方便排查交互问题。"""
        _dbg("[js] %s" % (msg,))
        return True

    @_bridge_guard
    def load_data(self):
        try:
            _rotate_backup()
        except Exception:
            pass
        # v196：统一判定「有效缓存」。不存在 / 读不到 / 空文件 / 非法 JSON /
        # 顶层不是对象，全部走 SQLite 恢复分支；不能把坏文本原样递给前端
        # （v195 验收：截断 JSON 时前端解析失败，主窗留在空档）。
        p = _app_dir() / 'data.json'
        data = None
        try:
            if p.exists():
                raw = p.read_text('utf-8-sig')
                if raw.strip():
                    obj = json.loads(raw)
                    if isinstance(obj, dict):
                        data = obj
                    else:
                        _dbg('[domain] data.json top-level %s, treat as corrupt' % type(obj).__name__)
                else:
                    _dbg('[domain] data.json empty, recover from store')
        except Exception as e:
            _dbg('[domain] data.json unreadable/corrupt: %r' % (e,))
            data = None
        if data is None:
            # 保留损坏证据：重建缓存前把坏文件原样留一份，便于事后排查。
            try:
                if p.exists():
                    import shutil as _sh
                    _sh.copy2(str(p), str(p.with_name('data.json.corrupt')))
                    _dbg('[domain] corrupt cache kept as data.json.corrupt')
            except Exception as e:
                _dbg('[domain] keep corrupt copy fail %r' % (e,))
            return self._recover_data_from_store()
        # 能解析为对象：按既有规则迁移未接管域，再用 SQLite 已提交值覆盖已接管域。
        if self._domain_store is not None:
            try:
                mig = self._domain_store.migrate(
                    data, backup_dir=_app_dir() / 'backups', source='data.json')
                if not mig.get('ok'):
                    _dbg('[domain] migrate partial: %r' % (mig,))
                load = self._domain_store.load_into(data)
                if load.get('ok'):
                    self._data_obj = data
                else:
                    _dbg('[domain] load_into not ok, fall back to cache text')
            except Exception as e:
                _dbg('[domain] boot fail %r' % (e,))
        return json.dumps(data, ensure_ascii=False)

    def _recover_data_from_store(self):
        """v195 P0：data.json 缺失/损坏时，以 domain.db 为权威重建界面数据。

        域库是分域事务的权威存储；若直接返回 ''，前端会按空档启动并把空列表
        经 web_commit 提交，在域版本缺失时覆盖 SQLite。这里复用
        DomainStore.load_into 按 DomainSpec 的键路径回填 data.json 结构。
        域库也不可用时才返回 ''。空库返回 '{}'，让前端走正常水合而不是失败分支。
        """
        store = getattr(self, '_domain_store', None)
        if store is None:
            return ''
        try:
            data = {}
            load = store.load_into(data)
            if not load.get('ok'):
                return ''
            domains = load.get('domains') or []
            self._data_obj = data if isinstance(data, dict) else {}
            _dbg('[domain] recover data.json from domain.db: %d domains' % len(domains))
            return json.dumps(self._data_obj, ensure_ascii=False)
        except Exception as e:
            _dbg('[domain] recover from domain.db fail %r' % (e,))
            return ''

    @_bridge_guard
    def save_data(self, text):
        """原子写存档：先写临时文件、校验可解析，再 os.replace 换上去。

        - 临时文件每次都用唯一名（mkstemp），并发写不会互相踩掉内容；
        - 任何一步失败都返回 {ok: False, err: ...}，原 data.json 保持上一份可读内容；
        - 成功替换前把旧文件留一份 data.json.prev，坏档也还有得救；
        - 返回值同时兼容老的 True/False 语义（ok 字段）。
        """
        import tempfile
        p = _app_dir() / "data.json"
        tmp = None
        try:
            data = str(text)
            if len(data) < 2:
                raise ValueError("存档内容为空")
            try:
                data_obj = json.loads(data)          # 只接受能解析的完整 JSON
            except Exception as ex:
                raise ValueError("存档不是合法 JSON（%r）" % (ex,))
            warn = ''
            stale = []
            revs = {}
            if self._domain_store is not None and isinstance(data_obj, dict):
                # v185：data.json 降级为界面缓存。域写入统一走 domain_commit 事务，
                # 这里不再做整份 sync_from_data；只读回当前域版本供界面对齐。
                try:
                    for name in DOMAIN_SPECS:
                        try:
                            revs[name] = int(self._domain_store.domain_version(name))
                        except Exception:
                            pass
                except Exception as e:
                    _dbg('[domain] save revs fail %r' % (e,))
                self._data_obj = data_obj
            fd, tmp = tempfile.mkstemp(dir=str(_app_dir()), prefix="data.", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(data)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except Exception:
                    pass
            if p.exists():
                try:
                    prev = _app_dir() / "data.json.prev"
                    prev.write_bytes(p.read_bytes())
                except Exception:
                    pass
            os.replace(tmp, p)
            tmp = None
            # 之前推不到主窗的域数据，趁窗口肯定还活着（刚保存过）补一次
            try:
                self._flush_pending_sync()
            except Exception:
                pass
            out = {"ok": True}
            if warn:
                out["warn"] = warn
            if stale:
                out["stale"] = stale
            if revs:
                out["revs"] = revs
            return out
        except Exception as e:
            _dbg("save_data failed: %r" % (e,))
            if tmp:
                try:
                    os.unlink(tmp)
                except Exception:
                    pass
            return {"ok": False, "err": "%s: %s" % (type(e).__name__, e)}

    # ---------- 聊天原文存储（v144 · 第 1 阶段第一步） ----------
    # data.json 是整份状态，两个窗口各自读进内存再整份写回，聊天只能靠合并猜。
    # 这里把聊天原文先落进 chat.db：写是追加一条，读是翻页/搜索，不再整份覆盖。
    def _chat_store(self):
        '''按存档目录取聊天库；第一次打开时把 data.json 里的 chat + chatOld 搬一次。'''

        st = getattr(self, '_chats', None)
        if st is None:
            import chat_store
            st = chat_store.ChatStore(_app_dir() / 'chat.db')
            self._chats = st
        return st

    def chat_boot(self):
        '''js_api：开库、必要时搬迁老档。返回现有条数、是否刚搬过、搬了几条。'''

        try:
            st = self._chat_store()
            added = 0
            if not st.migrated():
                chat, old = [], []
                p = _app_dir() / 'data.json'
                if p.exists():
                    try:
                        d = json.loads(p.read_text('utf-8-sig') or '{}')
                        if isinstance(d.get('chat'), list):
                            chat = d['chat']
                        if isinstance(d.get('chatOld'), list):
                            old = d['chatOld']
                    except Exception as e:
                        _dbg('[chatdb] data.json 读不动：%r' % (e,))
                r = st.migrate(chat, old)
                if not r.get('ok'):
                    return r
                added = r.get('added') or 0
                _dbg('[chatdb] 搬迁 chat=%d old=%d → added=%d total=%d'
                     % (len(chat), len(old), added, r.get('total') or 0))
            return {'ok': True, 'n': st.count()['n'], 'migrated': st.migrated(), 'added': added}
        except Exception as e:
            _dbg('[chatdb] boot fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    @_bridge_guard
    def chat_append(self, msgs):
        '''js_api：追加聊天原文。同 id 重发只留一条（重发不会变成两条）。'''

        try:
            return self._chat_store().append(msgs)
        except Exception as e:
            _dbg('[chatdb] append fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    def chat_page(self, limit=60, before_id=''):
        '''js_api：从最新往前取一页，带更早的游标。'''

        try:
            return self._chat_store().page(limit, before_id or None)
        except Exception as e:
            _dbg('[chatdb] page fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    @_bridge_guard
    def chat_search(self, q, limit=40):
        '''js_api：全文搜索（大小写不敏感，% 和 _ 按普通字符查）。'''

        try:
            return self._chat_store().search(q, limit)
        except Exception as e:
            _dbg('[chatdb] search fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    @_bridge_guard
    def chat_edit_branch(self, mid, msg):
        '''js_api：编辑上游，同一事务里撤旧分支并写入重发的用户消息。'''
        new_id = str((msg or {}).get('id') or '')[:18]
        t0 = time.time()
        _life('edit-begin', mid=str(mid or '')[:18], new=new_id,
              chat=getattr(self, '_chat_state', 'none'), quit=self._quit_stage)
        try:
            res = self._chat_store().replace_branch(mid, msg)
        except Exception as e:
            _dbg('[chatdb] edit_branch fail %r' % (e,))
            _life('edit-end', mid=str(mid or '')[:18], ok=False, ms=int((time.time() - t0) * 1000),
                  err=str(e)[:40], chat=getattr(self, '_chat_state', 'none'))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}
        _life('edit-end', mid=str(mid or '')[:18], new=new_id, ok=bool(res.get('ok')),
              ms=int((time.time() - t0) * 1000), code=str(res.get('code') or ''),
              chat=getattr(self, '_chat_state', 'none'), quit=self._quit_stage,
              err=str(res.get('err') or '')[:40])
        return res

    def chat_unhide(self, ids):
        '''js_api：回滚刚撤下的旧分支（写入失败时用）。'''
        try:
            return self._chat_store().unhide_ids(ids)
        except Exception as e:
            _dbg('[chatdb] unhide fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    def chat_hide(self, ids):
        '''js_api：按 id 撤下旧分支（隐藏，不物理删）。'''
        try:
            return self._chat_store().hide_ids(ids)
        except Exception as e:
            _dbg('[chatdb] hide fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    def chat_hide_after(self, mid):
        '''js_api：编辑上游后撤下该条和它之后的旧分支。'''
        try:
            return self._chat_store().hide_after(mid)
        except Exception as e:
            _dbg('[chatdb] hide_after fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    def chat_count(self):
        '''js_api：库里一共多少条。'''

        try:
            return self._chat_store().count()
        except Exception as e:
            _dbg('[chatdb] count fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    def chat_reset(self, at=''):
        '''js_api：清空聊天。不是删库，是把早于这个时间点的原文删掉，之后的留着。

        只写一个用于合并的 chatResetAt 挡不住搜索：库里还留着清掉的原文，
        「搜一下旧话」照样能翻出来。所以清空必须同时落到库上。
        '''

        try:
            st = self._chat_store()
            cut = str(at or '')
            n = st.reset_before(cut)
            return {'ok': True, 'deleted': n.get('deleted', 0), 'n': st.count()['n'], 'at': cut}
        except Exception as e:
            _dbg('[chatdb] reset fail %r' % (e,))
            return {'ok': False, 'err': str(e)[:200], 'code': 'E_DB'}

    # ---------- 后台任务的运行 ID / 尝试 ID（v147 · 第 2 阶段） ----------
    # 以前后台任务跑完只在页面里说一句：关掉窗口就不知道成没成，重发还会重复插一条。
    # 现在每次任务有个运行 ID，每次重发是一次尝试；结果落 bg_runs.json，
    # 前端重发同一个 ID 直接拿原结果，重启后还能查到「到底成了没有」。
    def _bg_runs_file(self):
        return _app_dir() / 'bg_runs.json'

    def _bg_load(self):
        if getattr(self, '_bg_cache', None) is not None:
            return self._bg_cache
        runs = []
        try:
            d = json.loads(self._bg_runs_file().read_text('utf-8'))
            if isinstance(d, list):
                runs = [r for r in d if isinstance(r, dict) and r.get('run_id')]
        except Exception:
            runs = []
        # 上次进程退出时还在跑：标成中断，否则重启后永远显示「在跑」
        now_ms = int(time.time() * 1000)
        dirty = False
        for r in runs:
            if r.get('status') == 'running':
                r['status'] = 'interrupted'
                r['note'] = '进程退出时还没跑完'
                r['ended'] = now_ms
                for a in (r.get('attempts') or []):
                    if a.get('status') == 'running':
                        a['status'] = 'interrupted'
                        a['ended'] = now_ms
                dirty = True
            # v215：强时效的主动建议隔了几小时/跨天再补跑只会说不合时宜的话，
            # 启动时直接收口为 expired，不再反复问「要我重跑吗」。
            if r.get('status') in ('interrupted', 'error') and self._bg_stale(r, now_ms):
                r['status'] = 'expired'
                r['note'] = '中断超过时效，启动时自动跳过，不再询问重跑'
                r['expiredAt'] = now_ms
                dirty = True
        self._bg_cache = runs
        if dirty:
            self._bg_save()
        return runs

    # 中断后还允许在启动时询问补跑的时间窗；主动关怀类内容过期即无意义。
    BG_BOOT_ASK_TTL_MS = 2 * 60 * 60 * 1000

    def _bg_stale(self, r, now_ms=None):
        """这条中断/失败记录是否已过期。

        强杀进程时 ended 是下一次启动兜底写入的当前时间，不能用来判断中断
        发生时刻；因此以 started/at（及尝试时间）为准。跨天同样视为过期。
        """
        now_ms = int(now_ms or time.time() * 1000)
        ref = 0
        for k in ('started', 'at'):
            try:
                ref = max(ref, int(r.get(k) or 0))
            except (TypeError, ValueError):
                pass
        for a in (r.get('attempts') or []):
            for k in ('started', 'at'):
                try:
                    ref = max(ref, int(a.get(k) or 0))
                except (TypeError, ValueError):
                    pass
        if not ref:
            return True
        if now_ms - ref > self.BG_BOOT_ASK_TTL_MS:
            return True
        try:
            lt = time.localtime(ref / 1000)
            nt = time.localtime(now_ms / 1000)
            if (lt.tm_year, lt.tm_yday) != (nt.tm_year, nt.tm_yday):
                return True
        except Exception:
            pass
        return False

    def _bg_save(self):
        runs = getattr(self, '_bg_cache', None) or []
        try:
            p = self._bg_runs_file()
            tmp = p.with_name('bg_runs.tmp')
            tmp.write_text(json.dumps(runs[-60:], ensure_ascii=False), 'utf-8')
            os.replace(tmp, p)
        except Exception as e:
            _dbg('[bg] save fail %r' % (e,))

    def _bg_record(self, run_id):
        rid = str(run_id or '').strip()
        if not rid:
            return None
        return next((r for r in self._bg_load() if r.get('run_id') == rid), None)

    def _bg_begin(self, run_id, title=''):
        runs = self._bg_load()
        rid = str(run_id or '').strip() or _new_run_id()
        rec = next((r for r in runs if r.get('run_id') == rid), None)
        if rec is None:
            rec = {'run_id': rid, 'at': int(time.time() * 1000), 'attempt': 0,
                   'status': 'new', 'title': str(title or '')[:60], 'attempts': []}
            runs.append(rec)
        elif title and not rec.get('title'):
            rec['title'] = str(title)[:60]
        return rid, rec

    def _bg_start(self, rec):
        n = int(rec.get('attempt') or 0) + 1
        rec.update(status='running', attempt=n, started=int(time.time() * 1000), ended=0, text='', err='')
        # v215：新一轮尝试开始，清掉上一轮的「启动已询问」标记；
        # 若这次又中断，才允许在之后的启动里再问一次。
        rec.pop('bootPromptedAt', None)
        att = rec.setdefault('attempts', [])
        att.append({'n': n, 'at': int(time.time() * 1000), 'status': 'running'})
        rec['attempts'] = att[-8:]
        self._bg_save()
        return n

    def _bg_finish(self, run_id, attempt, ok, text='', err=''):
        rec = self._bg_record(run_id)
        if not rec:
            return
        rec.update(status='done' if ok else 'error', ended=int(time.time() * 1000),
                   text=str(text or '')[:2000], err=str(err or '')[:400])
        for a in (rec.get('attempts') or []):
            if a.get('n') == attempt:
                a['status'] = 'done' if ok else 'error'
                a['ended'] = rec['ended']
        self._bg_save()

    def bg_run(self, run_id):
        '''js_api：按运行 ID 查一次任务（重发、重启后都靠它兜底）。'''

        rec = self._bg_record(run_id)
        if not rec:
            return {'ok': False, 'err': '没有这个运行 ID', 'code': 'E_NO_RUN', 'run_id': str(run_id or '')}
        return {'ok': True, 'run': rec}

    def bg_runs(self, limit=10):
        '''js_api：最近几次后台任务，最新的在前。'''

        runs = sorted(self._bg_load(), key=lambda r: r.get('at') or 0, reverse=True)
        return {'ok': True, 'rows': runs[:max(1, min(int(limit or 10), 40))]}

    def bg_boot_take(self, limit=3):
        '''js_api：启动时领取本次该问的「近期中断/失败」任务。

        与 bg_runs 不同：领取即给这些 run 写 bootPromptedAt 并落盘，同一中断
        只在启动时询问一次，不依赖前端聊天消息是否成功持久化。过期记录已在
        _bg_load 收口为 expired，不会出现在这里。
        '''

        runs = self._bg_load()
        pending = [r for r in runs
                   if r.get('status') in ('interrupted', 'error')
                   and not r.get('bootPromptedAt')]
        if not pending:
            return {'ok': True, 'rows': [], 'count': 0}
        pending.sort(key=lambda r: int(r.get('started') or r.get('at') or 0), reverse=True)
        shown = pending[:max(1, min(int(limit or 3), 5))]
        now_ms = int(time.time() * 1000)
        for r in shown:
            r['bootPromptedAt'] = now_ms
        self._bg_save()
        return {'ok': True, 'rows': shown, 'count': len(shown)}

    def _key_file(self):
        return _app_dir() / 'chatkey.bin'

    def set_key(self, key):
        '''js_api：把 API Key 用 DPAPI 加密后单独存盘，不进 data.json。

        data.json 是明文随时可看的，密钥放里面等于裸奔；这里只落一份
        当前用户可解的密文，换用户/换机器都解不开。
        '''

        key = str(key or '').strip()
        p = self._key_file()
        if not key:
            try:
                if p.exists():
                    p.unlink()
            except Exception:
                pass
            return {'ok': True, 'cleared': True}
        try:
            tmp = p.with_suffix('.tmp')
            tmp.write_bytes(_dpapi_protect(key.encode('utf-8')))
            os.replace(str(tmp), str(p))
        except Exception as e:
            _dbg(f'set_key failed: {e!r}')
            return {'ok': False, 'err': f'{type(e).__name__!s}: {e!s}'}
        return {'ok': True}

    def has_key(self):
        try:
            return {'ok': True, 'has': self._key_file().exists()}
        except Exception:
            return {'ok': True, 'has': False}

    def _secret_key(self):
        p = self._key_file()
        if not p.exists():
            return ''
        try:
            return _dpapi_unprotect(p.read_bytes()).decode('utf-8', 'replace').strip()
        except Exception as e:
            _dbg(f'chatkey decrypt failed: {e!r}')
            return ''

    def _saved_chat_cfg(self):
        '''读前端落盘的接口配置（base/model/临时 key），给不经过页面的后端调用用。'''
        try:
            p = _app_dir() / 'data.json'
            data = json.loads(p.read_text(encoding='utf-8'))
            cfg = data.get('chatCfg') if isinstance(data, dict) else None
            return dict(cfg) if isinstance(cfg, dict) else {}
        except Exception:
            return {}

    def vision(self, images, prompt='', max_tokens=900, cfg=None):
        '''用当前聊天模型识图：images 是本机图片路径（单个或列表）。

        返回 {'ok': True, 'text': ...} 或 {'ok': False, 'summary': ...}。
        供截图插件（ctx.vision）等后端能力复用；密钥不出主进程。
        '''
        import urllib.error
        merged = self._saved_chat_cfg()
        if isinstance(cfg, dict):
            merged.update(cfg)
        base = str(merged.get('base') or '').strip()
        key = str(merged.get('key') or '').strip() or self._secret_key()
        model = str(merged.get('model') or '').strip() or 'deepseek-flash'
        if not base:
            return {'ok': False, 'summary': '还没填接口地址'}
        if not key:
            return {'ok': False, 'summary': '还没填 API Key'}
        if isinstance(images, (str, os.PathLike)):
            paths = [images]
        elif isinstance(images, (list, tuple)):
            paths = list(images)
        else:
            paths = []
        blocks = []
        errs = []
        for p in paths[:VISION_MAX_IMAGES]:
            data_url, err = _vision_image_data_url(p)
            if err:
                errs.append(err)
                continue
            blocks.append({'type': 'image_url', 'image_url': {'url': data_url}})
        if not blocks:
            return {'ok': False, 'summary': '没有可读的图片：%s' % (errs[0] if errs else '没有给图片路径')}
        text_prompt = str(prompt or '').strip() or (
            '请仔细看这张图片：先概括画面内容；如果是截图，请说明是什么界面、有哪些关键信息，'
            '并把重要的文字和数字读出来。')
        url = base.rstrip('/')
        if not url.endswith('/chat/completions'):
            url = url + '/chat/completions'
        try:
            mt = max(64, min(4000, int(max_tokens or 900)))
        except Exception:
            mt = 900
        payload = {
            'model': model,
            'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': text_prompt}] + blocks}],
            'temperature': 0.2,
            'max_tokens': mt,
            'stream': False,
        }
        try:
            data = self._post_chat(url, key, payload, timeout=120)
        except urllib.error.HTTPError as e:
            detail = ''
            try:
                detail = e.read().decode('utf-8', 'replace')[:240]
            except Exception:
                pass
            hint = {400: '模型或接口不支持图片输入', 401: '密钥不对', 403: '没有权限',
                    404: '地址或模型名不对', 413: '图片太大', 429: '太频繁或额度用完了'}.get(e.code, '')
            _dbg('[vision] http %s %s' % (e.code, detail[:120]))
            return {'ok': False, 'summary': ('HTTP %s %s %s' % (e.code, hint, detail)).strip()[:300]}
        except Exception as e:
            _dbg('[vision] fail %r' % (e,))
            return {'ok': False, 'summary': '识图请求失败：%s' % str(e)[:160]}
        try:
            msg = (data.get('choices') or [{}])[0].get('message') or {}
            text = str(msg.get('content') or '').strip()
        except Exception:
            text = ''
        if not text:
            _dbg('[vision] empty content raw=%s' % str(data)[:160])
            return {'ok': False, 'summary': '视觉模型没返回内容'}
        try:
            _usage_record(data.get('usage'), model)
        except Exception:
            pass
        return {'ok': True, 'text': text, 'model': model, 'images': len(blocks)}

    def presence(self):
        """js_api：全局键鼠空闲状态，给前端判断「人在不在电脑前」。

        atDesk < 5 分钟；away 5–30 分钟；sleep > 30 分钟。
        锁屏时没有输入，空闲会继续增长，最终落到 sleep，不需要额外 API。
        """
        idle = _global_idle_seconds()
        if idle is None:
            return {"ok": False, "err": "idle-unavailable",
                    "idleSec": 0, "state": "unknown"}
        if idle < 300:
            state = "atDesk"
        elif idle < 1800:
            state = "away"
        else:
            state = "sleep"
        return {"ok": True, "idleSec": round(idle, 1), "state": state}

    def fg_app(self):
        '''前台窗口是哪个程序——只看进程名，不读窗口标题和内容。'''

        try:
            r = _fg_app()
        except Exception as e:
            return {'ok': False, 'err': str(e)[:80]}
        if not (r.get('ok') and r.get('exe')):
            return {'ok': False, 'err': r.get('err') or 'no-exe'}
        return r

    def calibrate(self):
        """取得「物理像素 / CSS 像素」的缩放比。

        源码运行时 init_dpi() 能拿到；exe 里因为自带 dpiAware 清单，
        SetProcessDpiAwareness 会失败，但 GetDeviceCaps 依然能读到正确 DPI。
        """
        try:
            self.ratio = get_dpi_scale()
        except Exception:
            self.ratio = SCALE
        _dbg("calibrate: ratio=%.3f" % self.ratio)
        return self.ratio

    def fit_window(self, css_w, css_h):
        """把窗口调成正好容纳 css_w × css_h 个 CSS 像素，并钳进屏幕。"""
        try:
            self.calibrate()
            w = int(round(css_w * self.ratio))
            h = int(round(css_h * self.ratio))
            self.cw, self.ch = w, h
            x, y = self._clamp(self.px, self.py, w, h)
            self.px, self.py = x, y
            _dbg("fit_window: %sx%s css -> %sx%s phys @ %s,%s" % (css_w, css_h, w, h, x, y))
            set_rect(w=w, h=h, x=x, y=y)
        except Exception as e:
            _dbg("fit_window error: %r" % (e,))

    @staticmethod
    def _clamp(x, y, w, h):
        """把窗口位置钳进屏幕，避免整块跑到屏幕外。"""
        try:
            scr_w = ctypes.windll.user32.GetSystemMetrics(0)
            scr_h = ctypes.windll.user32.GetSystemMetrics(1)
            x = max(0, min(int(x), scr_w - int(w)))
            y = max(0, min(int(y), scr_h - int(h)))
        except Exception:
            pass
        return x, y

    def nudge(self, dx, dy):
        try:
            self.px += int(round(float(dx) * self.ratio))
            self.py += int(round(float(dy) * self.ratio))
            set_rect(x=self.px, y=self.py)
        except Exception:
            pass

    def set_mode(self, mode):
        try:
            # 折叠状态一并写进状态文件，下次启动直接是上次的样子
            st = load_state()
            st["collapsed"] = (mode == "mini")
            save_state(st)
            if os.environ.get("WHALEPET_NO_WINOP"):
                self.desired_mini = (mode == "mini")
                return

            is_mini = (mode == "mini")
            self.desired_mini = is_mini
            self._last_mode_request = time.time()
            if is_mini:
                cw, ch = MINI_W, MINI_H
            else:
                # 记住用户拖边缘调出来的大小（展开态不许小于面板+角色两栏）
                cw = max(MIN_FULL_W, int(st.get("wcss") or FULL_W))
                ch = max(MIN_FULL_H, int(st.get("hcss") or FULL_H))
            self.calibrate()
            w, h = int(round(cw * self.ratio)), int(round(ch * self.ratio))
            # 与全屏避让线程串行，避免它用进入全屏前保存的旧矩形覆盖本次展开。
            with _FS_LOCK:
                # 尺寸已经对了就别再挪 —— 页面启动时会重复上报一次模式，
                # 每挪一次锚点都会累加偏移，窗口就跑出屏幕了（踩过）。
                hwnd = find_hwnd()
                actual = None
                if hwnd:
                    r0 = ctypes.wintypes.RECT()
                    _u32.GetWindowRect(hwnd, ctypes.byref(r0))
                    actual = (r0.right - r0.left, r0.bottom - r0.top)
                    if actual == (int(self.cw), int(self.ch)) and (int(self.cw), int(self.ch)) == (w, h):
                        self._last_mode_apply = time.time()
                        return
                self.px += self.cw - w
                self.py += self.ch - h
                self.cw, self.ch = w, h
                set_rect(w=w, h=h, x=self.px, y=self.py)
                # WinForms Size 与 SetWindowPos 在 WebView2 初始化/全屏还原竞态时可能被回退；
                # 短暂等待后按真实 HWND 尺寸补一次，避免保护线程 2 秒后才把小窗放大。
                time.sleep(0.12)
                hwnd = find_hwnd()
                if hwnd:
                    r1 = ctypes.wintypes.RECT()
                    _u32.GetWindowRect(hwnd, ctypes.byref(r1))
                    if (r1.right - r1.left, r1.bottom - r1.top) != (w, h):
                        _dbg('set_mode retry %s: actual=%s target=%sx%s' % (mode, actual, w, h))
                        set_rect(w=w, h=h, x=self.px, y=self.py)
                        time.sleep(0.12)
                # apply_size 是投递到 UI 线程的，等它落地再按真实尺寸钳一次
                time.sleep(0.12)
                clamp_to_screen()
                self._last_mode_apply = time.time()
                # 若避让线程仍认为全屏活跃，把保存矩形更新为新模式，防止退出全屏时还原旧尺寸。
                if _FS_WATCH.get('active'):
                    _FS_WATCH['saved'] = (self.px, self.py, w, h)
        except Exception:
            pass

    def glass_info(self):
        """给调试脚本用：一次性拿到透明链路的全部状态。

        backdrop 1/0 = 正常（无系统背板）；2/3/4 = 被系统背板盖住（会变灰）。
        """
        out = {"backdrop": glass_state()}
        try:
            f = self._window.native
            out["back_color"] = str(f.BackColor)
            out["shim"] = bool(getattr(f, "_whale_theme_shim", False))
            try:
                out["def_bg"] = str(f.browser.webview.DefaultBackgroundColor)
            except Exception:
                out["def_bg"] = "?"
        except Exception as e:
            out["err"] = repr(e)
        return out

    def get_collapsed(self):
        """页面启动时问一次收起状态，跟 Python 侧（也就是窗口实际尺寸）对齐。"""
        try:
            return bool(load_state().get("collapsed"))
        except Exception:
            return False

    def get_pin(self):
        """页面启动时问一次：以 Python 侧记住的状态为准（托盘可能改过）。"""
        return bool(getattr(self, "top", True))

    def set_top(self, on):
        if os.environ.get("WHALEPET_NO_WINOP"):
            return False
        on = bool(on)
        self.top = on
        # 记住偏好：重启后仍按这个状态置顶
        try:
            st = load_state()
            st["pin"] = on
            save_state(st)
        except Exception:
            pass
        return apply_topmost(on)

    def notify(self, title, message):
        try:
            self._window.evaluate_js(
                "window.__nativeNotify && window.__nativeNotify(%s, %s)"
                % (json.dumps(title, ensure_ascii=False), json.dumps(message, ensure_ascii=False))
            )
        except Exception:
            pass

    def toast(self, title, message):
        '''js_api：真正的系统通知。

        以前 notify 只是把话回抛给页面弹气泡，人不在电脑前就完全看不到。
        有托盘就用 Windows 气泡（pystray 的 Icon.notify）。
        没有托盘不再回抛气泡——前端在调 toast 之前已经按自己的文案弹过气泡了，
        再回抛一次会用通知正文把庆祝文案顶掉（v115 测试抓到的）。
        '''

        try:
            t = self._tray
            if t is not None:
                threading.Thread(target=(lambda: t.notify(str(message), str(title))), daemon=True).start()
                return {'ok': True, 'via': 'tray'}
        except Exception as e:
            _dbg(f'toast failed: {e!r}')
        return {'ok': False, 'via': 'none'}

    def tray_unread(self, counts):
        """js_api：前端上报外部消息未读计数，刷新托盘标签（v198）。"""
        agg = {}
        for k, v in (counts or {}).items():
            try:
                n = int(v)
            except (TypeError, ValueError):
                continue
            if n > 0:
                agg[str(k)] = n
        self._unread = agg
        self._refresh_tray_menu()
        return {"ok": True, "unread": self._unread}

    def _tray_unread_label(self):
        if not self._unread:
            return "消息"
        tags = {"qq": "QQ", "wx": "微信"}
        parts = [tags.get(k, k) + " " + str(v) + " 条" for k, v in self._unread.items()]
        return "未读：" + " / ".join(parts)

    _SOUNDS = {'focus': 'focus_done.wav', 'break': 'break_done.wav', 'warn5': 'warn_5min.wav', 'warn1': 'warn_1min.wav'}
    def sound(self, kind='focus'):
        '''js_api：播一下提示音（异步，不阻塞 UI）。

        wav 是自己合成的（tools/make_chime.py），两个一共 100KB 左右；
        文件万一丢了就退回 Windows 自带的 SystemNotification，不会静默。
        '''

        name = self._SOUNDS.get(str(kind), 'focus_done.wav')
        p = BASE / 'assets' / 'sound' / name
        try:
            import winsound
        except Exception as e:
            _dbg(f'sound: no winsound {e!r}')
            return {'ok': False, 'why': 'no winsound'}
        try:
            if p.exists():
                winsound.PlaySound(str(p), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
                return {'ok': True, 'file': name, 'bytes': p.stat().st_size}
            winsound.PlaySound('SystemNotification', winsound.SND_ALIAS | winsound.SND_ASYNC)
        except Exception as e:
            _dbg(f'sound failed: {e!r}')
            return {'ok': False, 'why': str(e)}
        return {'ok': True, 'file': 'SystemNotification'}

    def weather(self):
        """js_api：抓一次天气。走原生 urllib 而不是前端 fetch，
        一是躲开 CORS，二是 webview 里跨域总被拦。
        wttr.in 免费、不要 key；失败就返回 None，前端静默隐藏。"""
        try:
            import urllib.request
            req = urllib.request.Request(
                "https://wttr.in/?format=j1&lang=zh",
                headers={"User-Agent": "curl/8.0"},
            )
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            cur = (data.get("current_condition") or [{}])[0]
            area = ""
            try:
                area = ((data.get("nearest_area") or [{}])[0]
                        .get("areaName") or [{}])[0].get("value", "")
            except Exception:
                pass
            desc = ""
            for key in ("lang_zh", "weatherDesc"):
                try:
                    desc = (cur.get(key) or [{}])[0].get("value", "") or ""
                except Exception:
                    desc = ""
                if desc:
                    break
            out = {
                "temp": cur.get("temp_C"),
                "feels": cur.get("FeelsLikeC"),
                "code": int(cur.get("weatherCode") or 0),
                "desc": desc,
                "city": area,
            }
            try:                      # 日志本身别再拖垮功能：格式符写错也会被这里兜住
                _dbg("[weather] ok temp=%s C code=%s city=%s" % (out["temp"], out["code"], area))
            except Exception:
                pass
            return out
        except Exception as e:
            _dbg("[weather] fail %s" % (e,))
            return None

    def whu_bridge(self):
        """js_api：告诉前端接收口在哪个端口（用于提示与自查）。"""
        return {'ok': True, 'port': whu_bridge.port() or WHU_BRIDGE_PORT,
                'on': whu_bridge.running()}

    def whu_take(self):
        """js_api：取走待预览的武大课表（取一次就清空，避免重复弹预览）。"""
        if not _WHU_INBOX:
            return None
        data = dict(_WHU_INBOX)
        data['items'] = list(_WHU_INBOX.get('items') or [])
        _WHU_INBOX.clear()
        _dbg('[whu] take items=%d' % len(data.get('items') or []))
        return data

    def whu_parse(self, payload):
        """js_api：把浏览器读到的行归一化成课程（纯本地，不写盘）。"""
        try:
            if not whu_import:
                return {'ok': False, 'err': '武大课表模块没加载'}
            courses, rep = whu_import.normalize(payload)
            if not courses:
                return {'ok': False, 'err': '这一页没读到课程，去官网点「查询」确认课表已经显示',
                        'report': rep}
            return {'ok': True, 'courses': courses, 'report': rep}
        except Exception as e:
            _dbg('[whu] parse fail %r' % (e,))
            return {'ok': False, 'err': '解析出错：%s' % (e,)}

    def jwgl_login_import(self):
        """打开登录窗口并自动走完全程；进度用 jwgl_status 轮询。"""
        return start_jwgl_import(self, 'open')

    def jwgl_refresh(self):
        """窗口还开着时，换了学期/点了查询后重新读一遍当前页。"""
        return start_jwgl_import(self, 'refresh')

    def jwgl_status(self):
        return jwgl_import.status()

    def jwgl_close(self):
        return jwgl_import.close_window()

    def import_schedule(self, raw):
        """js_api：把 DevTools 复制来的 JSON / cURL / ICS 解析成课程列表。

        全程本地：cURL 里带的是用户自己复制的登录 Cookie，重放也只发生在
        她自己的机器上，不经过我们任何服务器。日志只记条数，不记内容。
        """
        try:
            if not schedule_import:
                return {"ok": False, "err": "导入模块没加载"}
            rows, err, rep = schedule_import.import_schedule(raw)
            if err:
                return {"ok": False, "err": err, "report": rep}
            _dbg("[schedule] imported %d courses, %d skipped"
                 % (len(rows), len(rep.get('skipped') or [])))
            return {"ok": True, "courses": rows, "report": rep}
        except Exception as e:
            _dbg("[schedule] fail %s" % (e,))
            return {"ok": False, "err": str(e)[:200]}

    def open_schedule_login(self):
        '''js_api：打开（或复用）智慧珞珈登录窗口。返回是否成功。'''
        try:
            import webview as _wv
            try:
                if _LOGIN_WINDOW is not None:
                    _LOGIN_WINDOW.show()
                    _LOGIN_WINDOW.restore()
                    return True
            except Exception:
                pass

            def _mk():
                w = _wv.create_window('智慧珞珈 · 登录后抓课表', ZHLJ_HOME,
                                      width=430, height=820, min_size=(360, 600),
                                      resizable=True, on_top=False)

                def _closed():
                    globals()['_LOGIN_WINDOW'] = None
                    _dbg('[zhlj] login window closed')

                try:
                    w.events.closed += _closed
                except Exception:
                    pass
                globals()['_LOGIN_WINDOW'] = w
                del _NET_REQS[:]
                self._hook_net(w)
                _dbg('[zhlj] login window opened')
                threading.Thread(target=self._watch_capture, args=(w,), daemon=True).start()

            th = threading.Thread(target=_mk, daemon=True)
            th.start()
            th.join(6)
            return _LOGIN_WINDOW is not None
        except Exception as e:
            _dbg(f'[zhlj] open fail {e!s}')
            return False

    def close_schedule_login(self):
        """js_api：抓完关掉登录窗口，避免一直挂着一个浏览器。"""
        global _LOGIN_WINDOW
        try:
            w = _LOGIN_WINDOW
            if w is not None:
                w.destroy()
            _LOGIN_WINDOW = None
            _dump_net_diag('close')
            return True
        except Exception:
            _LOGIN_WINDOW = None
            _dump_net_diag('close-fail')
            return False

    def _js(self, win, expr):
        """在登录窗口里执行 JS 并取回值；evaluate_js 返回的是已解析对象。"""
        try:
            v = win.evaluate_js(expr)
            return v
        except Exception as e:
            _dbg("[zhlj] js fail %s" % (e,))
            return None

    def _install_capture(self, win):
        """给登录窗口里的网页装上抓包钩子（幂等，重复注入无副作用）。"""
        try:
            return win.evaluate_js(CAPTURE_JS)
        except Exception:
            return None

    def _wait_tok(self, win, tok, key, seconds=45):
        """等到注入的 async IIFE 真的跑完。tok 防止读到上一次留下的 state='done'。"""
        for _ in range(seconds * 2):
            time.sleep(0.5)
            try:
                v = self._js(win, "JSON.stringify((function(){var x=window.%s;"
                                  "return x&&String(x.tok)===%s?x.state:null;})())"
                             % (key, json.dumps(tok)))
            except Exception:
                v = None
            if v == 'done':
                return True
        return False

    def _discover_apis(self, win):
        """从登录窗口自己的 JS / 页面源码里反查课表接口路径（不再猜地址）。"""
        tok = str(int(time.time() * 1000))
        try:
            win.evaluate_js(DISCOVER_JS % json.dumps(tok))
        except Exception as e:
            _dbg("[zhlj] discover inject fail %s" % (e,))
            return []
        if not self._wait_tok(win, tok, '__nbApis', 40):
            _dbg("[zhlj] discover timeout")
            return []
        paths = _as_list(self._js(win,
                                  "JSON.stringify(window.__nbApis&&window.__nbApis.paths||[])"))
        out = []
        for p in paths:
            if not isinstance(p, str) or not p.startswith('/'):
                continue
            p = p.split('?')[0].split('#')[0]
            if p not in out:
                out.append(p)
        _dbg("[zhlj] discovered api paths=%d %s" % (len(out), ','.join(out[:14])[:300]))
        return out[:80]

    def _probe_urls(self, win, jobs):
        """按给定配方逐个打一枪；每个响应都记样本，便于一次定位。"""
        jobs = [j for j in jobs if isinstance(j, dict) and j.get('u')][:24]
        if not jobs:
            return []
        tok = str(int(time.time() * 1000))
        try:
            win.evaluate_js(PROBE_JS % (json.dumps(tok), json.dumps(jobs)))
        except Exception as e:
            _dbg("[zhlj] probe inject fail %s" % (e,))
            return []
        if not self._wait_tok(win, tok, '__nbProbe', 70):
            _dbg("[zhlj] probe timeout")
            return []
        raw = _as_list(self._js(win, "JSON.stringify(window.__nbProbe&&window.__nbProbe.r||[])"))
        good = []
        for p in raw:
            if not isinstance(p, dict):
                continue
            body = str(p.get('b') or '')
            _dbg("[zhlj] probe %s %s st=%s len=%d sample=%s" % (
                p.get('m'), re.sub(r'([?&][^=]*=)[^&]*', r'\1***', str(p.get('u')))[:64],
                p.get('st'), len(body), body[:180].replace('\n', ' ')))
            if body and re.search(r'curriculumList|kbList|kcmc|courseName|fromClass|'
                                  r'classroom|xqj|zcd|课程名|任课|教师', body, re.I):
                good.append(p)
        _dbg("[zhlj] probe jobs=%d hit=%d" % (len(jobs), len(good)))
        return good

    def _watch_capture(self, win):
        """网页每跳一次，window 上的补丁就没了 —— 所以登录期间每秒补一次。"""
        time.sleep(1.2)
        for _ in range(1800):
            if _LOGIN_WINDOW is not win:
                return
            self._install_capture(win)
            time.sleep(1.0)

    def capture_status(self):
        """js_api：给前端显示「已经抓到几条课表请求」，让她知道该去点课表页了。"""
        win = _LOGIN_WINDOW
        if win is None:
            return {"ok": False, "n": 0, "logged_in": False}
        try:
            v = self._js(win, "JSON.stringify((function(){"
                              "var a=(window.__nbCap||[]),n=0,p=[];"
                              "for(var i=0;i<a.length;i++){"
                              "if(/curriculum|kbList|kcmc|courseName|xqj|zcd|fromClass|classroom/i.test(a[i].b||'')){n++;"
                              "p.push(String(a[i].u||'').split('?')[0].slice(0,80));}}"
                              "return {n:n, p:p, url:location.href};})())")
            d = v if isinstance(v, dict) else (json.loads(v) if isinstance(v, str) and v else {})
            if not isinstance(d, dict):
                d = {}
            url = str(d.get("url") or "")
            low = url.lower()
            return {"ok": True, "n": int(d.get("n") or 0),
                    "paths": [str(x) for x in (d.get("p") or [])][:3],
                    "logged_in": ("caslogin" not in low) and ("login" not in low)}
        except Exception:
            return {"ok": False, "n": 0, "logged_in": False}

    def _hook_net(self, win):
        '''挂在 WebView2 网络层：网页发什么请求，这里就记一条（含请求头）。

        比 JS 钩子可靠 —— 不依赖注入时机，网页脚本还没跑起来也能记到。
        '''

        try:
            def _on_req(req):
                _net_push(req)

            win.events.request_sent += _on_req
            _dbg('[zhlj] net hook attached')
            return True
        except Exception as e:
            _dbg(f'[zhlj] net hook fail {e!s}')
            return False

    def _rows_from_caps(self, caps, d0, nweeks):
        '''从抓到的响应体里解出课程。两种结构都试：
        curriculumList（周次靠 URL 的 date 推）和自带周次的行（kcmc/xqj/jc/zcd）。'''

        payload, plain = [], []
        for c in caps:
            if not isinstance(c, dict):
                continue
            try:
                body = json.loads(c.get('b') or '')
            except Exception:
                continue
            if schedule_import.zhlj_days(body):
                w = _week_of(c.get('u'), d0, nweeks)
                if w is None:
                    payload.extend(({'week': i + 1, 'data': body} for i in range(nweeks)))
                else:
                    payload.append({'week': w, 'data': body})
                continue
            rows2 = schedule_import.normalize(body)
            if not rows2:
                rows2 = schedule_import.deep_rows(body)
            if not rows2:
                continue
            plain.extend(rows2)
            continue
        rows = schedule_import.parse_zhlj_weeks(payload) if payload else []
        if not rows:
            if plain:
                seen, rows = set(), []
                for r in plain:
                    k = r['name'], r['day'], r['start'], r['end'], r['place'], r['teacher']
                    if k in seen:
                        continue
                    seen.add(k)
                    r = dict(r)
                    r['id'] = None
                    rows.append(r)
                rows.sort(key=(lambda r: (r['day'], r['start'], r['name'])))
        if rows:
            _dbg('[zhlj] capture-body hit caps=%d rows=%d plain=%d' % (len(caps), len(rows), len(plain)))
            return rows
        if caps:
            _dbg('[zhlj] body shape unknown caps=%d brief=%s' % (len(caps), _shape_brief(caps)))
        return rows

    def _rows_from_bodies(self, win, d0, nweeks):
        raw = self._js(win, "JSON.stringify((window.__nbCap||[]).filter(function(r){"
                            "return r.b && /curriculum|kbList|kcmc|courseName|xqj|zcd|fromClass|classroom/i.test(r.b);})"
                            ".map(function(r){return {u:r.u,m:r.m,h:r.h,st:r.st,"
                            "b:(r.b||'').slice(0,800000)};}))")
        return self._rows_from_caps(_as_list(raw), d0, nweeks)

    def _pick_recipe(self, win):
        """挑一条最像课表请求的配方：url + 请求头 + 方法（网络层优先）。"""
        cands = []
        for r in _as_list(self._js(win, "sessionStorage.getItem('__nbRecipe') || ''")):
            if isinstance(r, dict) and str(r.get('u') or ''):
                cands.append({'u': str(r['u']), 'h': r.get('h') or {}, 'm': 'GET', 'src': 'js'})
        for r in _net_candidates():
            cands.append({'u': r['u'], 'h': r['h'], 'm': r['m'], 'src': 'net'})
        best = None
        for c in cands:
            u = c['u']
            if 'homepageapi' in u:          # 已证明不认 PC 会话
                continue
            if re.search(r'logout|login|/code|captcha|password', u, re.I):
                continue
            score = 0
            # 实战命中：智慧珞珈 PC 版真正的课表接口就是 /pcapi/kb/list?date=
            if '/pcapi/kb' in u:
                score += 8
            elif '/pcapi/' in u:
                score += 1              # 别的 pcapi 只是「可能是接口」，别当课表
            if re.search(r'curriculum|kbList|kbcx|timetable|schedule|kebiao|kcb|course|kbtb|/kb/', u, re.I):
                score += 3
            if 'date=' in u:
                score += 2
            if c['src'] == 'net':
                score += 1
            if score and (best is None or score > best[0]):
                best = (score, c)
        if not best:
            return None
        c = best[1]
        return {'u': c['u'], 'h': _usable_headers(c['h']), 'm': c['m'], 'src': c['src']}

    def _nudge_page(self, win):
        """她还停在首页时，替她点一下「课表」入口；再不行刷新一次。
        只是触发页面自己的行为，不解析、不修改页面内容。"""
        click_js = (
            "(function(){try{"
            "var els=document.querySelectorAll('a,li,div,span,button');"
            "for(var i=0;i<els.length;i++){var t=(els[i].textContent||'').trim();"
            "if(t&&t.length<=8&&/\u8bfe\u8868|\u8bfe\u7a0b\u8868|\u6211\u7684\u8bfe\u8868/.test(t))"
            "{els[i].click();return 'clicked:'+t;}}"
            "return 'nolink';}catch(e){return 'err';}})()")
        try:
            _dbg("[zhlj] nudge click=%r" % (win.evaluate_js(click_js),))
        except Exception as e:
            _dbg("[zhlj] nudge click fail %s" % (e,))
        for _ in range(12):                     # 等 6 秒看有没有「像课表」的请求
            time.sleep(0.5)
            if self._pick_recipe(win):
                return True
        try:
            win.evaluate_js("location.reload()")
            _dbg("[zhlj] nudge reload")
        except Exception:
            pass
        for _ in range(16):                     # 再等 8 秒
            time.sleep(0.5)
            if self._pick_recipe(win):
                return True
        return False

    def _net_urls_brief(self):
        """日志用：最近请求的路径（去掉 query 值），方便照着适配。"""
        seen, out = set(), []
        for r in reversed(_NET_REQS):
            p = re.sub(r'^https?://[^/]+', '', str(r['u']).split('?')[0])
            if p in seen:
                continue
            seen.add(p)
            out.append('%s %s' % (r['m'], p[:64]))
            if len(out) >= 30:
                break
        return ' | '.join(out)[:900]

    def _replay(self, win, cand, d0, nweeks):
        """用网页自己的配方把整学期重放一遍（cookie 由浏览器带）。"""
        url = cand['u']
        hdrs = dict(cand.get('h') or {})
        hdrs['X-NB-Skip'] = '1'
        dates = [(d0 + datetime.timedelta(days=7 * i)).isoformat() for i in range(nweeks)]
        tok = str(int(time.time() * 1000))
        try:
            win.evaluate_js(REPLAY_JS % (json.dumps(tok), json.dumps(dates),
                                         json.dumps(url), json.dumps(hdrs),
                                         json.dumps(str(cand.get('m') or 'GET').upper())))
        except Exception as e:
            _dbg("[zhlj] replay inject fail %s" % (e,))
            return None
        # 等它真的跑完（认 tok，别把上一次的 'done' 当成这次的结果）
        last, st = -1, None
        for _ in range(200):                    # 最多 100 秒
            time.sleep(0.5)
            try:
                st = win.evaluate_js("JSON.stringify({t:window.__kbReplay&&window.__kbReplay.tok,"
                                     "s:window.__kbReplay&&window.__kbReplay.state,"
                                     "d:window.__kbReplay&&window.__kbReplay.done})")
            except Exception:
                st = None
            if isinstance(st, str):
                try:
                    st = json.loads(st)
                except Exception:
                    st = None
            if not isinstance(st, dict) or str(st.get('t')) != tok:
                continue
            if st.get('s') == 'done':
                break
            if int(st.get('d') or 0) != last:
                last = int(st.get('d') or 0)
                _dbg("[zhlj] replay progress %d/%d" % (last, len(dates)))
        rp = [p for p in _as_list(self._js(win, "JSON.stringify(window.__kbReplay&&window.__kbReplay.payload||[])"))
              if isinstance(p, dict)]
        good = [p for p in rp if isinstance(p.get('data'), dict)
                and schedule_import.zhlj_days(p.get('data'))]
        _dbg("[zhlj] replay src=%s url=%s hdrs=%s weeks=%d ok=%d" % (
            cand.get('src'), re.sub(r'([?&][^=]*=)[^&]*', r'\1***', url)[:90],
            ','.join(sorted(hdrs.keys()))[:120], len(rp), len(good)))
        if good:
            # 20 周里可能有一半是假期/没课，空响应不是错；只有一节课都没有才算失败。
            rows = schedule_import.parse_zhlj_weeks(good)
            if rows:
                # 「每份响应一字不差」不能当判据 —— 一周只上一门的课本来就每周一样。
                # 真正能说明「接口不看 date」的是：连暑假那几周都返回了课，
                # 也就是扫描窗口里**每一周**都有数据。真实学期不可能连续 33 周有课。
                flat = False
                try:
                    ws = {w for r in rows for w in (r.get('weeks') or [])}
                    flat = bool(ws) and len(ws) >= max(8, int(nweeks * 0.9)) and max(ws) >= nweeks
                except Exception:
                    pass
                if flat:
                    _dbg("[zhlj] every scanned week has class -> treat as date-ignored (flat)")
                return {"ok": True, "courses": rows, "weeks_ok": len(good),
                        "weeks_bad": len(rp) - len(good), "mode": "replay", "flat": flat}
        # 有些接口一次返回整学期：直接按单份响应的结构再试一遍
        caps = [{'u': str(p.get('date') or ''), 'b': json.dumps(p.get('data'))}
                for p in rp if isinstance(p, dict) and p.get('data') is not None]
        rows = self._rows_from_caps(caps, d0, nweeks)
        if rows:
            return {"ok": True, "courses": rows, "weeks_ok": 1, "weeks_bad": 0, "mode": "replay-flat"}
        if rp:
            _dbg("[zhlj] replay flat miss brief=%s" % (_shape_brief(caps),))
            try:
                _dbg("[zhlj] replay sample=%s" % (str(rp[0].get('data'))[:260],))
            except Exception:
                pass
        return None

    def _grab_from_capture(self, win, d0, nweeks):
        """三层取数：现成响应体 → 从网页自己挖接口并重放 → 兜底。"""
        self._install_capture(win)
        rows = self._rows_from_bodies(win, d0, nweeks)
        if rows:
            return {"ok": True, "courses": rows, "weeks_ok": 1, "weeks_bad": 0, "mode": "capture-body"}

        # 先看她有没有把课表页打开过（页面自己发过请求就最好办）
        cand = self._pick_recipe(win)
        if not cand:
            self._nudge_page(win)
            cand = self._pick_recipe(win)

        # ---- b=69：直接用诊断文件里确认过的接口，不再挖 JS ----
        # 2026-11-26 的 zhlj_net_diag.json 里明确有：
        #   GET  /whdxIndex/getCurriculum?date=
        #   POST /whdxSchedule/getScheduleData
        #   GET  /whdxSchedule/getNearSchoolTerm
        # b=67 挖 JS 两次各超时 40 秒，纯属浪费时间，先砍掉。
        probe_date = (d0 + datetime.timedelta(days=7 * 12)).isoformat()
        base = 'https://zhlj.whu.edu.cn'
        jobs = [
            {'u': base + '/whdxIndex/getCurriculum?date=' + probe_date, 'm': 'GET'},
            {'u': base + '/whdxIndex/getCurriculum?date=' + probe_date, 'm': 'POST',
             'b': 'date=' + probe_date},
            {'u': base + '/whdxSchedule/getScheduleData', 'm': 'POST', 'b': 'date=' + probe_date},
            {'u': base + '/whdxSchedule/getScheduleData', 'm': 'POST', 'b': ''},
            {'u': base + '/whdxSchedule/getScheduleData?date=' + probe_date, 'm': 'GET'},
            {'u': base + '/whdxSchedule/getNearSchoolTerm', 'm': 'GET'},
        ]
        for r in _net_candidates()[:60]:
            u = str(r.get('u') or '')
            if 'date=' in u and not u.startswith('data:'):
                jobs.append({'u': u, 'm': str(r.get('m') or 'GET').upper()})
        seen = set()
        jobs = [j for j in jobs if (j['u'], j['m'], j.get('b', '')) not in seen
                and not seen.add((j['u'], j['m'], j.get('b', '')))]
        hits = self._probe_urls(win, jobs)
        for h in hits:
            u = str(h.get('u') or '')
            if not u:
                continue
            hdrs = {}
            for r in _net_candidates():
                if str(r.get('u') or '').split('?')[0] == u.split('?')[0]:
                    hdrs = r.get('h') or {}
                    break
            res = self._replay(win, {'u': u, 'h': hdrs, 'm': str(h.get('m') or 'GET').upper(),
                                     'src': 'probe'}, d0, nweeks)
            if res:
                return res

        # 没有命中：把刚才那个「像课表」的网络配方整学期重放一次看看
        if cand:
            res = self._replay(win, cand, d0, nweeks)
            if res:
                return res
            rows = self._rows_from_bodies(win, d0, nweeks)
            if rows:
                return {"ok": True, "courses": rows, "weeks_ok": 1, "weeks_bad": 0, "mode": "capture-body2"}

        globals()['_GRAB_REASON'] = ('网页里没找到可用的课表接口。请在登录窗口点开「课表」'
                                     '页面等课程显示出来，再点抓取')
        _dbg("[zhlj] give up net=%d urls=%s" % (len(_NET_REQS), self._net_urls_brief()))
        return None

    def fetch_schedule_via_session(self, week1, nweeks=20):
        """js_api：在登录窗口会话里逐周抓 getCurriculumData，解析成课程表。

        week1: 'YYYY-MM-DD'，第 1 周周一；nweeks: 抓多少周（默认 20）。
        返回 {"ok":..,"courses":[..]} 或 {"ok":False,"err":..}。
        """
        import datetime
        if not schedule_import:
            return {"ok": False, "err": "导入模块没加载"}
        global _LOGIN_WINDOW
        win = _LOGIN_WINDOW
        if win is None:
            return {"ok": False, "err": "请先点『打开登录窗口』并登录"}
        # week1 可留空：从「今天往前 24 周的周一」一直扫到「今天往后 8 周」，
        # 再把「第一个有课的周」对齐成第 1 周、把对应日期回传给前端当 DB.week1。
        # 这样用户什么都不用填，寒暑假的空周也会被自动裁掉（开学那周之前本来就是空的）。
        if str(week1 or '')[:10]:
            auto = False
            try:
                d0 = datetime.datetime.strptime(str(week1)[:10], "%Y-%m-%d").date()
            except Exception:
                return {"ok": False, "err": "开学第一周周一的日期格式不对"}
            nweeks = max(1, min(int(nweeks or 20), 40))
        else:
            auto = True
            today = datetime.date.today()
            d0 = today - datetime.timedelta(days=today.weekday() + 7 * 24)
            nweeks = 33
        dates = [(d0 + datetime.timedelta(days=7 * i)).isoformat() for i in range(nweeks)]

        # 诊断：记登录窗口当前停在哪（只看 host，不记 query 里的任何票据）
        try:
            cur = win.get_current_url() or ''
            safe = re.sub(r'([?&][^=]*=)[^&]*', r'\1***', cur)[:160]
            _dbg("[zhlj] grab start current_url=%s" % safe)
        except Exception:
            pass

        # ---- 第一优先：从「网页自己发的请求」里拿课表 ----
        # 不猜 /mobile/homepageapi 要什么 header —— 她的 PC 版登录是通的，
        # 网页自己一定发过一条能用的课表请求，抄它就行。
        try:
            cap = self._grab_from_capture(win, d0, nweeks)
        except Exception as e:
            _dbg("[zhlj] capture fail %s" % (e,))
            cap = None
        finally:
            _dump_net_diag('grab')
        if isinstance(cap, dict) and cap.get("courses"):
            rows = cap["courses"]
            if auto and cap.get("flat"):
                # 接口不看 date：周次没有意义，就当每周都上，把「本周」定为第 1 周
                today = datetime.date.today()
                d0 = today - datetime.timedelta(days=today.weekday())
                for r in rows:
                    r['weeks'] = None
                    r['rawWeek'] = ''
            elif auto:
                d0 = _align_week1(rows, d0, nweeks)
            cap.pop("flat", None)
            cap["week1"] = d0.isoformat()
            return cap

        # 到这里说明抓包这条路没成功。原来那段「直接打移动接口」的探测从来没成功过
        # （PC 会话一律 8005），留着只会多等 2 秒并给出误导性提示，故已删除。
        return {"ok": False, "err": globals().get('_GRAB_REASON') or '没拿到课表数据，请重试'}

    def chat(self, messages, cfg=None):
        '''js_api：OpenAI 兼容的 /chat/completions 代理。

为什么不在前端直接 fetch：
  1) WebView2 里跨域会被 CORS 拦；
  2) 密钥不该出现在页面上下文 / 日志里。
返回 {"ok": True, "text": ...} 或 {"ok": False, "err": ...}，前端按 err 提示。
'''

        import urllib.request
        import urllib.error
        try:
            cfg = cfg or {}
            base = str(cfg.get('base') or '').strip()
            key = str(cfg.get('key') or '').strip() or self._secret_key()
            model = str(cfg.get('model') or '').strip() or 'gpt-4o-mini'
            if not base:
                return {'ok': False, 'err': '还没填接口地址'}
            if not key:
                return {'ok': False, 'err': '还没填 API Key'}
            url = base.rstrip('/')
            if not url.endswith('/chat/completions'):
                url = url + '/chat/completions'
            msgs = _expand_vision_messages(messages or [])
            max_tokens = int(cfg.get('max_tokens') or 2048)
            temp = float(cfg.get('temp') or 0.85)

            def record_usage(data):
                if not isinstance(data, dict) or not isinstance(data.get('usage'), dict) or not data.get('usage'):
                    return
                try:
                    summary = _usage_record(data.get('usage'), model)
                    try:
                        self._emit('window.__usageTick && window.__usageTick(%s)'
                                   % json.dumps(summary, ensure_ascii=False))
                    except Exception:
                        pass
                except Exception as _ue:  # noqa: BLE001
                    _dbg('[chat] usage record fail %r' % (_ue,))

            # v276：非流式请求（压缩/记忆整理等）也记账；空正文（常见于推理模型把 max_tokens 耗在
            # reasoning 上）放大预算重试一次，避免每轮都白烧一遍压缩请求。
            for attempt in range(2):
                payload = {'model': model, 'messages': msgs, 'temperature': temp,
                           'max_tokens': max_tokens, 'stream': False}
                req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), method='POST', headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
                try:
                    with urllib.request.urlopen(req, timeout=60) as r:
                        data = json.loads(r.read().decode('utf-8', 'replace'))
                except urllib.error.HTTPError as e:
                    detail = _http_error_text(e, 300)
                    _dbg(f'[chat] http {e.code!s} {detail!s}')
                    hint = {401: '密钥不对', 403: '没有权限', 404: '地址或模型名不对', 429: '太频繁或额度用完了'}.get(e.code, '')
                    return {'ok': False, 'err': f'HTTP {e.code!s} {hint!s} {detail!s}'.strip()[:300]}
                record_usage(data)
                msg = {}
                finish = ''
                text = ''
                try:
                    choice = (data.get('choices') or [{}])[0] or {}
                    msg = choice.get('message') or {}
                    finish = str(choice.get('finish_reason') or '')
                    text = str(msg.get('content') or '').strip()
                except Exception:
                    text = ''
                if text:
                    _dbg('[chat] ok model=%s len=%d' % (model, len(text)))
                    return {'ok': True, 'text': text}
                rc = str(msg.get('reasoning_content') or msg.get('reasoning') or '')
                _dbg('[chat] empty content attempt=%d/2 max_tokens=%d finish=%s reasoning=%d'
                     % (attempt + 1, max_tokens, finish, len(rc)))
                if attempt == 0 and (finish == 'length' or rc):
                    nxt = min(4096, max(max_tokens * 2, 1200))
                    if nxt > max_tokens:
                        max_tokens = nxt
                        continue
                return {'ok': False, 'err': '接口没返回内容'}
            return {'ok': False, 'err': '接口没返回内容'}
        except Exception as e:
            _dbg(f'[chat] fail {e!s}')
            return {'ok': False, 'err': str(e)[:200]}

    def chat_stream(self, messages, cfg=None, wtag=None, req_id=None):
        """wtag：哪个窗口问的（'chat' = 独立聊天窗口），回复就写回哪个窗口。

        req_id：这一轮的请求标识。停止、迟到的分片和完成都按它归属，
        不会把上一轮的回复写进下一轮。
        """

        cfg = cfg or {}
        base = str(cfg.get('base') or '').strip()
        key = str(cfg.get('key') or '').strip() or self._secret_key()
        model = str(cfg.get('model') or '').strip() or 'gpt-4o-mini'
        if not base:
            return {'ok': False, 'err': '还没填接口地址'}
        if not key:
            return {'ok': False, 'err': '还没填 API Key'}
        if getattr(self, '_stream_busy', False):
            return {'ok': False, 'err': '上一句还在收尾'}
        req_id = str(req_id or '')
        self._stream_req = req_id
        self._stream_stop = False
        self._stream_busy = True
        threading.Thread(target=self._stream_worker, args=(messages or [], base, key, model, cfg, self._win_of(wtag), req_id), daemon=True).start()
        return {'ok': True, 'req_id': req_id}

    def chat_cancel(self, req_id=None):
        cur = str(getattr(self, '_stream_req', '') or '')
        want = str(req_id or '')
        if want and cur and want != cur:
            return {'ok': False, 'err': '这一轮已经结束了', 'code': 'E_STALE'}
        self._stream_stop = True
        return {'ok': True}

    def _emit(self, js, win=None):
        '''往页面推一段 JS。默认推给桌宠主窗；独立聊天窗口发起的对话传 win 进来。

        v182：已经关掉的独立窗不再接收回调。流式回复是把窗口对象一路带着走的，
        窗口关掉之后那条线程还在跑，往死窗口 evaluate_js 正是原生崩溃的来源。
        '''

        win = win or self._window
        if win is None:
            return
        dead = getattr(self, '_chat_win_dead', None)
        if dead is not None and win is dead:
            _life('emit-drop', chat=getattr(self, '_chat_state', 'none'))
            return
        _eval_async(win, js)

    def _stream_worker(self, messages, base, key, model, cfg, win=None, req_id=''):
        import urllib.request
        import urllib.error
        url = base.rstrip('/')
        if not url.endswith('/chat/completions'):
            url = url + '/chat/completions'
        messages = _expand_vision_messages(messages or [])
        # v219：恒定的短能力声明前置（前缀缓存），避免学习/课表类对话被答成“没工具”。
        try:
            self._inject_system_prefix(messages, self._tool_catalog_brief())
        except Exception as _e:  # noqa: BLE001
            _dbg('[chat] tool catalog inject fail %r' % (_e,))
        # v216：纯流式闲聊轮也要知道 QQ 等插件的真实开关/连通口径；
        # v276：插件清单只在插件状态变化时变，放进稳定 system 尾部，避免每轮改旧 user 消息
        # 导致整段历史前缀在下一轮对不上。
        try:
            # v240：流式轮没有 tools，注入的插件说明不能点名 px_qq_* 工具
            self._inject_system_block(messages, self._plugin_briefing(no_tools=True))
        except Exception as _e:  # noqa: BLE001
            _dbg('[chat] plugin briefing inject fail %r' % (_e,))
        want_think = bool(cfg.get('think'))
        payload0 = {'model': model, 'messages': messages, 'temperature': float(cfg.get('temp') or 0.85), 'max_tokens': int(cfg.get('max_tokens') or 2048), 'stream': True,
                    # v217：让兼容端点在流式末包回整轮 usage，否则纯聊天轮完全不记账
                    'stream_options': {'include_usage': True}}
        full = []
        think_buf = []
        usage_holder = {}
        started = time.time()

        def play(th):
            '''th=True 时多带一个 reasoning_effort；网关不认就退回来重发一次。'''
            payload = dict(payload0)
            if th:
                payload['reasoning_effort'] = 'medium'
            req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), method='POST', headers={'Content-Type': 'application/json', 'Accept': 'text/event-stream', 'Authorization': 'Bearer ' + key})
            pending = []
            last_flush = [time.time()]

            def flush(force=False):
                if not pending:
                    return
                if not force:
                    if len(''.join(pending)) < 8 and time.time() - last_flush[0] < 0.12:
                        return
                text = ''.join(pending)
                pending.clear()
                last_flush[0] = time.time()
                self._emit('window.__chatChunk && window.__chatChunk(%s, %s)'
                           % (json.dumps(text), json.dumps(req_id or '')), win)

            with urllib.request.urlopen(req, timeout=120) as r:
                for raw in r:
                    if self._stream_stop:
                        break
                    line = raw.decode('utf-8', 'replace').strip()
                    if not line or not line.startswith('data:'):
                        continue
                    data = line[5:].strip()
                    if data == '[DONE]':
                        break
                    try:
                        obj = json.loads(data)
                        _merge_stream_usage(usage_holder, obj)
                        choices = obj.get('choices') or []
                        if not choices:
                            continue
                        d = choices[0].get('delta', {}) or {}
                        rc = d.get('reasoning_content') or d.get('reasoning') or ''
                        delta = d.get('content') or ''
                    except Exception:
                        continue
                    # 有的模型把思考单独发在 reasoning_content 里，正文为空也算数
                    if rc:
                        think_buf.append(str(rc))
                    if delta:
                        full.append(delta)
                        pending.append(delta)
                        flush()
            flush(True)

        plans = [True, False] if want_think else [False]
        err_text = ''
        ok = False
        for th in plans:
            try:
                play(th)
                ok = True
                break
            except urllib.error.HTTPError as e:
                detail = ''
                try:
                    detail = e.read().decode('utf-8', 'replace')[:200]
                except Exception:
                    pass
                hint = {401: '密钥不对', 403: '没有权限', 404: '地址或模型名不对', 429: '太频繁或额度用完了'}.get(e.code, '')
                err_text = f'HTTP {e.code!s} {hint!s} {detail!s}'.strip()[:240]
                if th and e.code in (400, 404, 422):
                    _dbg('[chat] think unsupported (%s), retry plain' % e.code)
                    full.clear()
                    think_buf.clear()
                    err_text = ''
                    continue
                break
            except Exception as e:
                err_text = str(e)[:200]
                break
        if usage_holder:
            # v217/v276：流式末包 usage 落账并刷新小牌；即使正文为空或中途失败也照实记账
            try:
                usage_summary = _usage_record(usage_holder, model)
                self._emit('window.__usageTick && window.__usageTick(%s)'
                           % json.dumps(usage_summary, ensure_ascii=False), win)
            except Exception as _ue:  # noqa: BLE001
                _dbg('[chat] stream usage record fail %r' % (_ue,))
        if not ok:
            self._stream_busy = False
            _dbg('[chat] stream fail %s' % err_text)
            self._emit('window.__chatErr && window.__chatErr(%s, %s)'
                       % (json.dumps(err_text), json.dumps(req_id or '')), win)
            return
        text = ''.join(full).strip()
        think = ''.join(think_buf).strip()
        secs = max(1, int(round(time.time() - started))) if think else 0
        self._stream_busy = False
        if not text:
            self._emit('window.__chatErr && window.__chatErr(%s, %s)'
                       % (json.dumps('接口没返回内容'), json.dumps(req_id or '')), win)
            return
        _dbg('[chat] stream ok model=%s len=%d think=%d' % (model, len(text), len(think)))
        self._emit('window.__chatDone && window.__chatDone(%s, %s, %s, %s)'
                   % (json.dumps(text), json.dumps(think), json.dumps(secs), json.dumps(req_id or '')), win)

    def agent_chat(self, messages, cfg=None, wtag=None, req_id=None):
        '''js_api：带工具的一轮对话。中间轮不流式，最后一轮按块吐给页面。'''

        cfg = cfg or {}
        base = str(cfg.get('base') or '').strip()
        key = str(cfg.get('key') or '').strip() or self._secret_key()
        model = str(cfg.get('model') or '').strip() or 'gpt-4o-mini'
        if not base:
            return {'ok': False, 'err': '还没填接口地址'}
        if not key:
            return {'ok': False, 'err': '还没填 API Key'}
        if getattr(self, '_agent_busy', False):
            return {'ok': False, 'err': '上一个任务还在跑'}
        if getattr(self, '_stream_busy', False):
            return {'ok': False, 'err': '上一句还在收尾'}
        req_id = str(req_id or '')
        self._agent_req = req_id
        self._agent_busy = True
        self._agent_cancel = False
        threading.Thread(target=self._agent_worker, args=(messages or [], base, key, model, cfg, False, None, self._win_of(wtag), req_id), daemon=True).start()
        return {'ok': True, 'req_id': req_id}

    def agent_cancel(self, req_id=None):
        cur = str(getattr(self, '_agent_req', '') or '')
        want = str(req_id or '')
        if want and cur and want != cur:
            return {'ok': False, 'err': '这一轮已经结束了', 'code': 'E_STALE'}
        self._agent_cancel = True
        return {'ok': True}

    def agent_bg(self, messages, cfg=None, meta=None, run_id=None):
        '''js_api：调度器点着的后台任务。结果走 __agentSay，不抢前台的流式气泡。

        run_id 由前端给（同一件事重发用同一个）：在跑就直接回「在跑」，跑完过就直接回原结果，
        都不再请求模型、也不再往聊天里插第二条。
        '''

        cfg = cfg or {}
        meta = meta or {}
        base = str(cfg.get('base') or '').strip()
        key = str(cfg.get('key') or '').strip() or self._secret_key()
        model = str(cfg.get('model') or '').strip() or 'gpt-4o-mini'
        if not base:
            return {'ok': False, 'err': '还没填接口地址'}
        if not key:
            return {'ok': False, 'err': '还没填 API Key'}
        rid, rec = self._bg_begin(run_id or meta.get('run_id'), meta.get('title') or '')
        if rec.get('status') == 'running':
            return {'ok': False, 'err': '这个任务已经在跑了', 'code': 'E_RUNNING',
                    'run_id': rid, 'attempt': rec.get('attempt')}
        if rec.get('status') in ('done', 'error') and not meta.get('retry'):
            # 重发同一个运行 ID：把原结果原样交回去（带 dedup 标记，前端据此不再插消息）
            return {'ok': True, 'dedup': True, 'run_id': rid, 'attempt': rec.get('attempt'),
                    'status': rec.get('status'), 'text': rec.get('text') or '',
                    'cache': rec.get('status') == 'done'}
        if getattr(self, '_bg_busy', False):
            return {'ok': False, 'err': '另一个定时任务还在跑', 'code': 'E_BUSY', 'run_id': rid}
        # 先占位再拖时间：慢响应期间同一个运行 ID 再来一次，看到的是「在跑」而不是又发一次
        attempt = self._bg_start(rec)
        meta2 = dict(meta)
        meta2['run_id'] = rid
        meta2['attempt'] = attempt
        self._bg_busy = True
        try:
            _slow = int(os.environ.get('WHALEPET_SLOW_BG_MS', '0') or 0)
        except Exception:
            _slow = 0
        if _slow > 0:           # 验收用：把这次后台调用拖住，模拟模型慢响应
            time.sleep(min(_slow, 5000) / 1000.0)
        threading.Thread(target=self._agent_worker, args=(messages or [], base, key, model, cfg, True, meta2), daemon=True).start()
        return {'ok': True, 'run_id': rid, 'attempt': attempt}

    @staticmethod
    def _chat_ssl_context():
        """兼容部分代理/老证书链的“certificate key too weak”，但仍校验证书。"""
        try:
            import ssl
            ctx = ssl.create_default_context()
            try:
                ctx.set_ciphers('DEFAULT@SECLEVEL=1')
            except ssl.SSLError:
                pass
            return ctx
        except Exception:
            return None

    def _post_chat(self, url, key, payload, timeout=90):
        '''Chat Completions 请求：对限流/5xx/网络超时做有限退避重试，其余错误原样抛出。'''
        import socket
        import urllib.error
        import urllib.request
        body = json.dumps(payload).encode('utf-8')
        ssl_ctx = self._chat_ssl_context() if str(url).lower().startswith('https://') else None
        attempts = 3
        last = None
        for attempt in range(attempts):
            req = urllib.request.Request(url, data=body, method='POST', headers={
                'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
            try:
                kwargs = {'timeout': timeout}
                if ssl_ctx is not None:
                    kwargs['context'] = ssl_ctx
                with urllib.request.urlopen(req, **kwargs) as r:
                    return json.loads(r.read().decode('utf-8', 'replace'))
            except urllib.error.HTTPError as e:
                last = e
                if e.code not in (429, 500, 502, 503, 504) or attempt >= attempts - 1:
                    raise
                ra = None
                try:
                    ra = e.headers.get('Retry-After') if e.headers else None
                except Exception:
                    ra = None
                delay = _chat_retry_delay(attempt, ra)
                _dbg('[chat] HTTP %s, retry in %.2fs (%d/%d)' % (e.code, delay, attempt + 1, attempts - 1))
                time.sleep(delay)
            except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, OSError) as e:
                last = e
                if attempt >= attempts - 1:
                    raise
                delay = _chat_retry_delay(attempt, None)
                _dbg('[chat] net %r, retry in %.2fs (%d/%d)' % (str(e)[:80], delay, attempt + 1, attempts - 1))
                time.sleep(delay)
        raise last if last is not None else RuntimeError('请求失败')

    def _run_tool(self, name, args, win=None):
        '''Agent 的统一工具入口：路由到 Python、插件、ActionCenter 或页面。'''
        if str(name or '') in PET_PLAN_WRITE_TOOLS:
            return {'ok': False,
                    'summary': '学习计划由外部 AI 或主人在学习平台编辑，桌宠只能查看和提醒，不能新增或修改学习计划。'}
        return self._tool_router.call(name, args, win)

    def tool_catalog(self):
        '''调试/诊断用：列出声明工具当前会落到哪一层。'''
        try:
            return {'ok': True, 'items': self._tool_router.catalog()}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160], 'items': []}

    def tool_route(self, name):
        '''调试/诊断用：单看一个工具的路由。'''
        try:
            return {'ok': True, **self._tool_router.describe(str(name or ''))}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160]}

    def study_open(self):
        '''v247：拉起独立学习平台窗口（同一个 exe 带 --study 参数，独立进程，共享 domain.db）。'''
        try:
            if getattr(sys, 'frozen', False):
                cmd = [sys.executable, '--study']
            else:
                cmd = [sys.executable, os.path.abspath(BASE / 'study_platform.py')]
            flags = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
            subprocess.Popen(cmd, creationflags=flags, close_fds=True)
            return {'ok': True, 'summary': '打开学习平台了'}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160]}

    def study_shortcut(self, create=True):
        '''v247：在桌面创建/删除「糯米 · 学习平台」快捷方式（指向 --study 模式）。'''

        try:
            lnk = desktop / ('%s · 学习平台.lnk' % TITLE)
            if not create:
                if lnk.exists():
                    lnk.unlink()
                return {'ok': True, 'created': False, 'path': str(lnk)}
            if getattr(sys, 'frozen', False):
                target, args, workdir = sys.executable, '--study', str(Path(sys.executable).parent)
            else:
                target, args, workdir = sys.executable, '"%s"' % str(BASE / 'study_platform.py'), str(BASE)
            ps = ('$s=(New-Object -ComObject WScript.Shell).CreateShortcut(\'%s\');'
                  '$s.TargetPath=\'%s\';$s.Arguments=\'%s\';$s.WorkingDirectory=\'%s\';'
                  '$s.IconLocation=\'%s,0\';$s.Save()') % (
                str(lnk).replace("'", "''"), target.replace("'", "''"),
                args.replace("'", "''"), workdir.replace("'", "''"), target.replace("'", "''"))
            subprocess.run(['powershell', '-NoProfile', '-Command', ps],
                           capture_output=True, timeout=10)
            return {'ok': True, 'created': True, 'path': str(lnk)}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160]}

    def study_api_info(self):
        '''v246：学习平台对外接口信息（本机地址、token、MCP 地址）。token 只给本机主窗看。'''
        hub = getattr(self, '_study_hub', None)
        if hub is None or self._domain_store is None:
            return {'ok': False, 'err': '学习平台接口未启用'}
        port = self._port or 18761
        base = 'http://127.0.0.1:%d' % port
        return {'ok': True, 'token': hub.token, 'port': port,
                'base': base, 'mcp': base + '/mcp',
                'snapshot': base + '/api/study/snapshot',
                'apply': base + '/api/study/apply',
                'export': base + '/api/study/export',
                'import': base + '/api/study/import',
                'tools': [t['name'] for t in study_hub.MCP_TOOLS]}

    def study_api_token_reset(self):
        '''v246：重置本机学习平台 token（旧的立即失效）。'''
        hub = getattr(self, '_study_hub', None)
        if hub is None:
            return {'ok': False, 'err': '学习平台接口未启用'}
        hub.token = study_hub.rotate_token(self._app_dir())
        return self.study_api_info()

    def study_plan_export(self):
        '''v246：导出学习计划 JSON（给外部 AI 参考或备份）。'''
        hub = getattr(self, '_study_hub', None)
        if hub is None:
            return {'ok': False, 'err': '学习平台接口未启用'}
        return {'ok': True, 'plan': hub.export_plan()}

    def study_plan_import(self, plan):
        '''v246：幂等合入一份学习计划 JSON（外部 AI 生成后由主窗一键导入）。'''
        hub = getattr(self, '_study_hub', None)
        if hub is None:
            return {'ok': False, 'err': '学习平台接口未启用'}
        return hub.import_plan(plan)

    def domain_status(self):
        '''调试/诊断用：看分域库每个域迁移了几条、数量是否对得上。'''
        try:
            if self._domain_store is None:
                return {'ok': False, 'err': '分域库未启用'}
            return self._domain_store.status()
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160]}

    def domain_query(self, domain, filters=None, limit=50):
        '''调试/诊断用：按字段查分域表（只做等值过滤）。'''
        try:
            if self._domain_store is None:
                return {'ok': False, 'err': '分域库未启用'}
            return self._domain_store.query(domain, filters or {}, limit)
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160]}

    def study_weekly(self, day=None):
        '''v218：供学习周报界面取任意周（传该周任意日期）的上课/自述/专注汇总。'''
        try:
            svc = self._domain_svc()
            if svc is None:
                return {'ok': False, 'err': '学习分域库未启用'}
            return svc.day_report(scope='week', day=day)
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160]}

    def sprint_detail(self, sid=None):
        '''§15.10：小窗单日编辑面板读取某个计划的完整日志。'''
        try:
            svc = self._domain_svc()
            if svc is None:
                return {'ok': False, 'err': '学习分域库未启用'}
            return svc.sprint_report(sid=sid)
        except Exception as e:
            return {'ok': False, 'err': str(e)[:160]}

    @staticmethod
    def _tool_catalog_brief():
        '''v219：闲聊轮只注入短能力声明 + 高频点名 + 分组折叠（tool_catalog.compact_catalog），
        不再逐工具罗列 67 行；完整参数只在 Agent 轮按需/全量下发。'''
        try:
            return tcatalog.compact_catalog(AGENT_TOOLS)
        except Exception:
            # 兜底：压缩模块异常时仍保留最关键的一句，不能让闲聊轮失去“有工具”的口径。
            return tcatalog.STABLE_CHAT_RULES

    def _agent_event(self, ev, win=None):
        self._emit('window.__agentEvent && window.__agentEvent(%s)' % json.dumps(ev, ensure_ascii=False), win)

    BACKEND_TOOLS = {'dir_list', 'file_read', 'file_write', 'web_search', 'web_fetch', 'note_append',
                     'pdf_text', 'docx_text', 'xlsx_text', 'attach_list',
                     # v210：插件自管理 + 命令/进程中心（写操作在 _tool_backend 内走确认门）
                     'plugin_list', 'plugin_set', 'shell_run', 'proc_start',
                     'proc_list', 'proc_log', 'proc_stop',
                     # v211：学习自述只读汇总；教务状态/刷新/关闭直跑，打开登录走确认门
                     'day_report', 'sprint_report',
                     # v250：复习计划只读汇总（督促学习）
                     'review_list',
                     'jwgl_open', 'jwgl_status', 'jwgl_refresh', 'jwgl_close',
                     # v234：LLBot 表情包（sticker_save 在 _tool_backend 内走确认卡）
                     'sticker_list', 'chat_sticker', 'sticker_save',
                     # v235：看图（本地 / dataUrl / http(s) 链接）
                     'image_see'}
    def _deepseek_search(self, query, n, read_n, cfg):
        """DeepSeek Search API 首选源。任何失败都返回 ([], 类别)，由旧搜索链静默兜底。"""
        import urllib.error
        import urllib.request
        cfg = cfg if isinstance(cfg, dict) else {}
        if cfg.get('deepseekSearch') is False:
            return [], 'disabled'
        key = str(cfg.get('searchKey') or '').strip()
        if not key:
            try:
                key = str(self._secret_key() or '').strip()
            except Exception:
                key = ''
        if not key:
            return [], 'no_key'
        base = str(cfg.get('searchBase') or 'https://api.deepseek.com').strip().rstrip('/')
        url = base + '/v1/tools/search'
        payload = json.dumps({
            'query': query[:10000],
            'count': max(1, min(50, int(n or 5))),
            'need_content': bool(read_n),
            'ori_question': query[:10000],
        }, ensure_ascii=False).encode('utf-8')
        req = urllib.request.Request(url, data=payload, method='POST', headers={
            'Authorization': 'Bearer ' + key,
            'Content-Type': 'application/json',
            'User-Agent': 'WhalePet/' + APP_VERSION,
        })
        try:
            with urllib.request.urlopen(req, timeout=14) as resp:
                raw = resp.read().decode('utf-8', 'replace')
            data = json.loads(raw)
        except urllib.error.HTTPError as e:
            category = 'deepseek_http_%s' % int(getattr(e, 'code', 0) or 0)
            _dbg('[search] deepseek fail %s qlen=%d' % (category, len(query)))
            return [], category
        except Exception as e:
            category = 'deepseek_' + type(e).__name__
            _dbg('[search] deepseek fail %s qlen=%d' % (category, len(query)))
            return [], category
        items = []
        for i, x in enumerate(data.get('results') or []):
            if not isinstance(x, dict):
                continue
            title = str(x.get('title') or '').strip()
            link = str(x.get('url') or '').strip()
            if not title or not link:
                continue
            snippet = str(x.get('summary') or x.get('snippet') or '').strip()
            item = {'title': title[:120], 'url': link[:300], 'snippet': snippet[:700]}
            if read_n and i < read_n:
                content = str(x.get('content') or '').strip()
                if content:
                    item['excerpt'] = content[:1200]
            items.append(item)
        return items[:n], ('ok' if items else 'empty')

    def _web_search(self, args, cfg):
        import urllib.parse
        import urllib.request
        q = str(args.get('query') or '').strip()
        if not q:
            return {'ok': False, 'summary': '搜什么？关键词空着'}
        n = max(1, min(8, int(args.get('n') or 5)))
        read_n = max(0, min(3, int(args.get('read') or 0)))
        base = str(cfg.get('searx') or '').strip().rstrip('/')
        items, why, src = [], '', ''
        ds_items, ds_status = self._deepseek_search(q, n, read_n, cfg)
        if ds_items:
            items, src = ds_items, 'deepseek'
        if not items and base:
            url = base + '/search?' + urllib.parse.urlencode({'q': q, 'format': 'json', 'language': 'zh-CN', 'safesearch': 1})
            req = urllib.request.Request(url, headers={'User-Agent': 'WhalePet/' + APP_VERSION})
            try:
                with urllib.request.urlopen(req, timeout=12) as r:
                    data = json.loads(r.read().decode('utf-8', 'replace'))
                for x in (data.get('results') or [])[:n]:
                    items.append({'title': str(x.get('title') or '')[:120], 'url': str(x.get('url') or '')[:300], 'snippet': str(x.get('content') or '')[:300]})
            except Exception as e:
                why = str(e)[:60]
                _dbg(f'[search] searx fail {e!r}')
        if not items:
            src = 'bing'
            try:
                items = _bing_search(q, n)
            except Exception as e:
                _dbg(f'[search] bing fail {e!r}')
            if not items:
                src = 'ddg'
                try:
                    items = _ddg_search(q, n)
                except Exception as e:
                    _dbg(f'[search] ddg fail {e!r}')
            if not items:
                if not base:
                    return {'ok': False, 'summary': '搜索没配：设置里填 SearXNG 地址，或检查网络'}
                return {'ok': False, 'summary': '搜不到：SearXNG 没连上（%s），备用搜索也失败' % why}
        elif not src:
            src = 'searx'
        items = [x for x in items if x.get('title') and x.get('url')]
        seen, uniq = set(), []
        for x in items:
            u = str(x.get('url') or '').strip()
            k = u.split('#')[0].rstrip('/').lower()
            if not k or k in seen:
                continue
            seen.add(k)
            uniq.append(x)
        items = uniq[:n]
        if not items:
            return {'ok': False, 'summary': '没搜到结果'}
        read_ok = 0
        for x in items[:read_n]:
            if x.get('excerpt'):
                read_ok += 1
                continue
            try:
                page = _fetch_url_text(x['url'], max_chars=1200, timeout=8)
                x['page_title'] = page.get('title') or ''
                x['excerpt'] = (page.get('text') or '')[:1200]
                read_ok += 1
            except Exception as e:
                x['read_err'] = str(e)[:80]
                _dbg(f'[search] read fail {x.get("url")!r} {e!r}')
        summary = '搜到 %d 条' % len(items)
        if read_ok:
            summary += '，读了 %d 条正文' % read_ok
        return {'ok': True, 'summary': summary,
                'data': {'query': q, 'items': items, 'src': src, 'read': read_ok}}

    def _web_fetch(self, args, cfg):
        url = str(args.get('url') or '').strip()
        if not url:
            return {'ok': False, 'summary': '要读哪个链接？'}
        try:
            page = _fetch_url_text(url, max_chars=max(1000, min(12000, int(args.get('max_chars') or 6000))))
        except Exception as e:
            return {'ok': False, 'summary': '这个链接没读成：%s' % str(e)[:120]}
        name = page.get('title') or page.get('url') or '网页'
        return {'ok': True, 'summary': '读了 %s（%d 字）' % (name[:40], page.get('chars') or len(page.get('text') or '')),
                'data': page}

    def attach_upload(self, name, b64data):
        '''js_api：拖进来 / 粘贴进来的文件。浏览器拿不到真实路径，只能把字节送过来落盘。'''

        if attach_store is None:
            return {'ok': False, 'err': '这个版本没带附件收件箱'}
        try:
            data = attach_store.decode_b64(b64data)
        except Exception as e:
            return {'ok': False, 'err': '文件内容没解开：%r' % (e,)}
        r = attach_store.save_bytes(name, data)
        _dbg('[attach] upload %s -> %r' % (str(name)[:60], (r.get('entry') or {}).get('path') if r.get('ok') else r.get('err')))
        return r

    def attach_pick(self):
        '''js_api：点回形针时弹系统文件对话框，选中后复制一份进收件箱。'''

        if attach_store is None:
            return {'ok': False, 'err': '这个版本没带附件收件箱'}
        win = getattr(self, '_window', None)
        if win is None:
            return {'ok': False, 'err': '窗口还没起来'}
        try:
            picked = win.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True)
        except Exception as e:
            _dbg('[attach] pick fail %r' % (e,))
            return {'ok': False, 'err': '打开文件对话框失败：%r' % (e,)}
        if not picked:
            return {'ok': True, 'entries': [], 'cancelled': True}
        out, errs = [], []
        for one in picked:
            r = attach_store.copy_in(one)
            if r.get('ok'):
                out.append(r['entry'])
            else:
                errs.append(r.get('err') or str(one))
        return {'ok': True, 'entries': out, 'errs': errs}

    def attach_open(self, path):
        '''js_api：用系统默认程序打开附件；给「点一下看看原文」用。'''

        p = Path(str(path or '')).expanduser()
        if not p.is_file():
            return {'ok': False, 'err': '文件不在了：%s' % p}
        try:
            os.startfile(str(p))          # noqa: S606  (Windows 专用)
        except Exception as e:
            return {'ok': False, 'err': '打不开：%r' % (e,)}
        return {'ok': True}

    def attach_reveal(self, path):
        '''js_api：在资源管理器里定位到这个附件。'''

        p = Path(str(path or '')).expanduser()
        if not p.exists():
            return {'ok': False, 'err': '文件不在了：%s' % p}
        try:
            subprocess.Popen(['explorer', '/select,%s' % str(p)])
        except Exception as e:
            return {'ok': False, 'err': '定位失败：%r' % (e,)}
        return {'ok': True}

    # ---- v234：LLBot 表情包（聊天输入框选表情 / 存表情）----
    def _sticker_conf(self):
        cfg = {}
        try:
            if PLUGIN_HOST is not None:
                q = PLUGIN_HOST.cfg_of('qq') or {}
                for k in ('stickerWebui', 'stickerToken'):
                    if q.get(k):
                        cfg[k] = q.get(k)
        except Exception:
            pass
        for ek, key in (('WHALEPET_LLBOT_WEBUI', 'stickerWebui'),
                        ('WHALEPET_LLBOT_TOKEN', 'stickerToken')):
            v = os.environ.get(ek)
            if v:
                cfg[key] = v
        return cfg

    def stickers_list(self, opts=None):
        '''js_api：列出/搜索 LLBot 表情包库（元数据，不带图；缩略图另取）。'''
        if sticker_hub is None:
            return {'ok': False, 'err': '这个版本没带表情包模块，重新装一下', 'items': []}
        if isinstance(opts, dict):
            q = str(opts.get('query') or opts.get('q') or '').strip()[:60]
            mood = str(opts.get('mood') or '').strip()[:24]
            try:
                lim = max(1, min(80, int(opts.get('limit') or 48)))
            except Exception:
                lim = 48
        else:
            q, mood, lim = str(opts or '').strip()[:60], '', 48
        try:
            got = sticker_hub.search_stickers(self._sticker_conf(), query=q, mood=mood, limit=lim)
            return {'ok': True, 'items': got.get('items') or [], 'total': got.get('total') or 0,
                    'moods': got.get('moods') or []}
        except sticker_hub.StickerError as e:
            return {'ok': False, 'err': str(e), 'items': [], 'total': 0, 'moods': []}
        except Exception as e:
            return {'ok': False, 'err': '读表情包列表失败：%s' % str(e)[:120],
                    'items': [], 'total': 0, 'moods': []}

    def stickers_thumb(self, sid):
        '''js_api：取一张表情包的小缩略图 dataUrl（聊天/选择面板显示用，带内存缓存）。'''
        sid = str(sid or '').strip()
        if not sid:
            return {'ok': False, 'err': '没给表情包 id'}
        cache = getattr(self, '_st_thumbs', None)
        if cache is None:
            cache = {}
            self._st_thumbs = cache
        if sid in cache:
            return {'ok': True, 'id': sid, 'dataUrl': cache[sid]}
        if sticker_hub is None:
            return {'ok': False, 'err': '这个版本没带表情包模块'}
        try:
            raw, mime = sticker_hub.get_sticker_bytes(sid, self._sticker_conf())
            thumb = sticker_hub.thumb_data_url(raw, mime)
        except sticker_hub.StickerError as e:
            return {'ok': False, 'err': str(e)}
        except Exception as e:
            return {'ok': False, 'err': '读表情包缩略图失败：%s' % str(e)[:100]}
        if not thumb:
            return {'ok': False, 'err': '这张表情包太大，缩略图压不出来'}
        if len(thumb) > 240000:
            return {'ok': False, 'err': '这张表情包太大，缩略图压不出来'}
        if len(cache) > 240:
            cache.clear()
        cache[sid] = thumb
        return {'ok': True, 'id': sid, 'dataUrl': thumb}

    def stickers_upload(self, payload=None):
        '''js_api：从聊天输入框把本地图片存进 LLBot 表情包库。'''
        if sticker_hub is None:
            return {'ok': False, 'err': '这个版本没带表情包模块，重新装一下'}
        p = payload if isinstance(payload, dict) else {}
        b64 = str(p.get('b64') or p.get('dataUrl') or p.get('data') or '').strip()
        if b64.startswith('data:'):
            if ',' not in b64:
                return {'ok': False, 'err': '图片内容不完整'}
            b64 = b64.split(',', 1)[1]
        try:
            raw = base64.b64decode(re.sub(r'\s+', '', b64))
        except Exception:
            return {'ok': False, 'err': '图片内容解不开，再试一次'}
        if not raw:
            return {'ok': False, 'err': '图片内容是空的'}
        if len(raw) > sticker_hub.MAX_BYTES:
            return {'ok': False, 'err': '图片超过 10 MB，表情包库存不下'}
        meta = {'name': p.get('name'), 'mood': p.get('mood'), 'tags': p.get('tags'),
                'caption': p.get('caption'), 'scene': p.get('scene'),
                'category': p.get('category')}
        filename = str(p.get('filename') or 'sticker.png')[:120]
        try:
            res = sticker_hub.upload_sticker_bytes(raw, filename, meta, self._sticker_conf())
        except sticker_hub.StickerError as e:
            return {'ok': False, 'err': str(e)}
        except Exception as e:
            return {'ok': False, 'err': '存表情包失败：%s' % str(e)[:120]}
        self._st_thumbs = {}
        return {'ok': True, 'duplicate': bool(res.get('duplicate')),
                'item': res.get('item') or {}, 'summary': res.get('message') or '存好了'}

    def export_all_data(self, run_async=False):
        '''js_api：全量导出（聊天原文 + 学习域 + 记忆 + data.json 快照），脱敏后打包 zip。

        包内不含 API Key / 本机绝对路径 / 插件 token；files.json / chatkey.bin /
        plugins.json 等敏感文件不进包。run_async=True 时后台线程跑，30 秒内等结果。
        '''

        import export_all
        app_dir = _app_dir()
        out_dir = app_dir / 'exports'
        ds = getattr(self, '_domain_store', None)
        cs = self._chat_store()

        def work():
            try:
                return export_all.build_export(app_dir, out_dir, APP_VERSION,
                                               domain_store=ds, chat_store=cs)
            except Exception as e:
                _dbg('[export] fail %r' % (e,))
                return {'ok': False, 'err': str(e)[:120]}

        if not run_async:
            return work()
        box = {}

        def runner():
            box['res'] = work()

        t = threading.Thread(target=runner, daemon=True)
        t.start()
        t.join(30)
        return box.get('res', {'ok': False, 'err': '导出超时，稍后再试'})

    def export_diagnostics(self, run_async=False):
        '''js_api：生成脱敏诊断包（版本/日志尾部/数据库计数/配置摘要）。

        不导出聊天正文、数据库业务内容或任何密钥。run_async=True 时后台线程跑。
        '''
        if diagnostics is None:
            return {'ok': False, 'err': '这个版本没带诊断包模块'}
        app_dir = _app_dir()
        out_dir = app_dir / 'diagnostics'

        def work():
            try:
                return diagnostics.build_diagnostics(
                    app_dir, install_dir=_install_dir(), out_dir=out_dir, version=APP_VERSION)
            except Exception as e:
                _dbg('[diagnostics] fail %r' % (e,))
                return {'ok': False, 'err': str(e)[:120]}

        if not run_async:
            return work()
        box = {}

        def runner():
            box['res'] = work()

        t = threading.Thread(target=runner, daemon=True)
        t.start()
        t.join(30)
        return box.get('res', {'ok': False, 'err': '生成诊断包超时，稍后再试'})

    def export_all_reveal(self, path):
        '''js_api：在资源管理器里打开导出包所在目录。'''

        p = Path(str(path or '')).expanduser()
        if not p.exists():
            return {'ok': False, 'err': '导出包不在了：%s' % p}
        try:
            subprocess.Popen(['explorer', '/select,%s' % str(p)])
        except Exception as e:
            return {'ok': False, 'err': '定位失败：%r' % (e,)}
        return {'ok': True}

    def doc_probe(self, path, max_chars=2000):
        '''调试/诊断用：不经过模型，直接看一份文档能取出多少字（打不开时把原因原样给出来）。'''

        if doc_read is None:
            return {'ok': False, 'err': '这个版本没带文档解析'}
        p = Path(str(path or '')).expanduser()
        if not p.is_file():
            return {'ok': False, 'err': '没有这个文件：%s' % p}
        got = doc_read.read_any(p, int(max_chars or 2000))
        if got.get('err'):
            return {'ok': False, 'err': got['err']}
        return {'ok': True, 'chars': got.get('chars') or 0, 'clipped': bool(got.get('clipped')),
                'text': (got.get('text') or '')[:400],
                'pages': got.get('pages'), 'rows': got.get('rows')}

    def _tool_backend(self, name, args, win=None):
        cfg = files_cfg()
        try:
            if name == 'web_search':
                return self._web_search(args, cfg)
            if name == 'web_fetch':
                return self._web_fetch(args, cfg)
            if name == 'file_read':
                p = under_roots(args.get('path'), cfg)
                if not p:
                    return {'ok': False, 'summary': '这个路径不在白名单里，先去设置里加目录'}
                if not p.exists() or p.is_dir():
                    return {'ok': False, 'summary': '没有这个文件：%s' % p.name}
                size = p.stat().st_size
                start = int(args.get('start') or 0)
                end = int(args.get('end') or 0)
                cap = max(1000, min(12000, int(args.get('max_chars') or 6000)))
                if size > 8 * 1024 * 1024:
                    return {'ok': False, 'summary': '文件太大（%d KB），先挑要读的一段' % (size // 1024)}
                if size > 409600 and not (start or end):
                    return {'ok': False, 'summary': ('文件 %d KB，太大不好整份读；用 start/end 指定行范围（比如 start=1, end=200）'
                                                     % (size // 1024))}
                if attach_store is not None and attach_store.is_binary(p.name):
                    return {'ok': False, 'summary': ('%s 是%s一类的东西，里面没有能读的文字；'
                                                     '图片直接看图，压缩包告诉我解压到哪我来解'
                                                     % (p.name, attach_store.kind_of(p.name)))}
                if p.suffix.lower() in ('.pdf', '.docx', '.xlsx'):
                    got = doc_read.read_any(p, cap, start or 1, end or 0) if doc_read else {'err': '这个版本没带文档解析'}
                    if got.get('err'):
                        return {'ok': False, 'summary': got['err']}
                    return {'ok': True, 'summary': '读了 %s（%d 字）' % (p.name, got.get('chars') or 0),
                            'data': {'path': str(p), 'text': got.get('text') or '',
                                     'chars': got.get('chars') or 0, 'clipped': bool(got.get('clipped'))}}
                if doc_read is not None:
                    got = doc_read.read_plain(p, 10 ** 9)
                    text = got.get('text') or ''
                else:
                    text = p.read_text(encoding='utf-8', errors='replace')
                lines = text.splitlines()
                total_lines = len(lines)
                a = start if start > 0 else 1
                b = end if end > 0 else total_lines
                a = max(1, min(a, max(1, total_lines)))
                b = max(a, min(b, total_lines))
                picked = '\n'.join(lines[a - 1:b])
                clipped = len(picked) > cap
                return {'ok': True,
                        'summary': '读了 %s 第 %d-%d 行（共 %d 行，%d 字）' % (p.name, a, b, total_lines, len(picked)),
                        'data': {'path': str(p), 'text': picked[:cap], 'lines': [a, b],
                                 'total_lines': total_lines, 'clipped': clipped}}
            if name in ('pdf_text', 'docx_text', 'xlsx_text'):
                if doc_read is None:
                    return {'ok': False, 'summary': '这个版本没带文档解析，重装一下'}
                raw = str(args.get('path') or '').strip()
                p = Path(raw).expanduser()
                if not p.is_absolute():
                    p = under_roots(raw, cfg) or p
                else:
                    p = under_roots(raw, cfg) or p      # 附件在白名单里；外部路径也放行，和 fs_read 一致
                if not p.is_file():
                    return {'ok': False, 'summary': '没有这个文件：%s' % p}
                cap = max(1000, min(20000, int(args.get('max_chars') or 12000)))
                if name == 'pdf_text':
                    got = doc_read.read_pdf(p, cap, int(args.get('start') or 1), int(args.get('end') or 0))
                elif name == 'docx_text':
                    got = doc_read.read_docx(p, cap)
                else:
                    got = doc_read.read_xlsx(p, cap, str(args.get('sheet') or ''),
                                             int(args.get('max_rows') or 200))
                if got.get('err'):
                    return {'ok': False, 'summary': got['err']}
                extra = ''
                if got.get('pages'):
                    extra = '，共 %d 页' % got['pages']
                elif got.get('rows'):
                    extra = '，%d 行' % got['rows']
                return {'ok': True, 'summary': '读了 %s（%d 字%s）' % (p.name, got.get('chars') or 0, extra),
                        'data': {'path': str(p), 'text': got.get('text') or '',
                                 'chars': got.get('chars') or 0, 'clipped': bool(got.get('clipped'))}}
            if name == 'attach_list':
                if attach_store is None:
                    return {'ok': False, 'summary': '这个版本没带附件收件箱'}
                root = attach_store.inbox_root()
                rows = []
                if root.is_dir():
                    files = sorted(root.rglob('*'), key=lambda x: x.stat().st_mtime, reverse=True)
                    for f in files:
                        if f.is_file():
                            rows.append(attach_store.entry_of(f))
                        if len(rows) >= max(1, min(30, int(args.get('limit') or 10))):
                            break
                if not rows:
                    return {'ok': True, 'summary': '收件箱还是空的', 'data': {'items': []}}
                return {'ok': True, 'summary': '收件箱里最近 %d 个文件' % len(rows),
                        'data': {'items': rows}}
            if name == 'dir_list':
                p = under_roots(args.get('path'), cfg)
                if not p:
                    return {'ok': False, 'summary': '这个路径不在白名单里'}
                if not (p.exists() and p.is_dir()):
                    return {'ok': False, 'summary': '没有这个目录：%s' % p.name}
                items = []
                for x in sorted(p.iterdir(), key=(lambda z: (not z.is_dir(), z.name.lower())))[:40]:
                    items.append({'name': x.name, 'dir': x.is_dir(), 'kb': 0 if x.is_dir() else max(1, x.stat().st_size // 1024)})
                return {'ok': True, 'summary': '%s 里 %d 项' % (p.name, len(items)), 'data': {'path': str(p), 'items': items}}
            if name in ('file_write', 'note_append'):
                if cfg.get('autoApprove') or self.approval_allows_everything():
                    return self._do_write(name, args, cfg)
                p = under_roots(args.get('path'), cfg) if name == 'file_write' else None
                if name == 'file_write' and not p:
                    return {'ok': False, 'summary': '这个路径不在白名单里，写不了'}
                desc = self._learn_desc(name, args)
                rec = self.action_propose({
                    'kind': name,
                    'args': args,
                    'desc': desc,
                }, win=win)
                if rec.get('ok'):
                    return {'ok': False, 'need_approve': True,
                            'token': rec.get('action_id') or '',
                            'action_id': rec.get('action_id') or '',
                            'summary': rec.get('summary') or (desc + '，等主人点头')}
                return rec

            # ---- v210：插件自管理 + 命令 / 进程中心 ----
            if name == 'plugin_list':
                return self._plugin_list_for_agent()
            if name == 'plugin_set':
                pid = str(args.get('pid') or '').strip()
                if not pid:
                    return {'ok': False, 'summary': '要启用/停用哪个插件？给我插件 id（plugin_list 可查）'}
                return self._host_confirm_or_run('plugin_admin', {
                    'pid': pid, 'on': bool(args.get('on', True))}, win, cfg)
            if name == 'shell_run':
                command = str(args.get('command') or '').strip()
                if not command:
                    return {'ok': False, 'summary': '要运行的命令是空的'}
                try:
                    timeout = max(1, min(120, int(args.get('timeout') or 20)))
                except Exception:
                    timeout = 20
                payload = {'command': command,
                           'cwd': str(args.get('cwd') or '').strip(),
                           'timeout': timeout}
                return self._host_confirm_or_run('shell_exec', payload, win, cfg)
            if name == 'proc_start':
                command = str(args.get('command') or '').strip()
                if not command:
                    return {'ok': False, 'summary': '要启动的命令是空的'}
                payload = {'command': command, 'cwd': str(args.get('cwd') or '').strip()}
                return self._host_confirm_or_run('proc_start', payload, win, cfg)
            if name == 'proc_list':
                return self._proc.list_tasks()
            if name == 'proc_log':
                return self._proc.logs(args.get('task_id'), args.get('lines') or 80)
            if name == 'proc_stop':
                tid = str(args.get('task_id') or '').strip()
                if not tid:
                    return {'ok': False, 'summary': '要停哪个任务？给我 task_id'}
                return self._proc.stop(tid)

            # ---- v211：学习自述汇总（day_log 写入走 learn_confirm） ----
            if name == 'day_report':
                svc = self._domain_svc()
                if svc is None:
                    return {'ok': False, 'summary': '学习分域库没打开，暂时读不到自述记录'}
                return svc.day_report(scope=str(args.get('scope') or 'week'),
                                      day=args.get('day'))

            if name == 'sprint_report':
                svc = self._domain_svc()
                if svc is None:
                    return {'ok': False, 'summary': '学习分域库没打开，暂时读不到小计划'}
                return svc.sprint_report(args.get('sid'), bool(args.get('active')))

            # ---- v250：复习计划读取（督促学习） ----
            if name == 'review_list':
                svc = self._domain_svc()
                if svc is None:
                    return {'ok': False, 'summary': '学习分域库没打开，暂时读不到复习计划'}
                rp = svc.review_plans()
                items = rp.get('items') or []
                tk = datetime.date.today().isoformat()
                bits = ['共 %d 条，今天该过 %d 条，逾期 %d 条，已完成 %d 条' % (
                    len(items), rp.get('dueCount') or 0, rp.get('overdueCount') or 0,
                    rp.get('doneCount') or 0)]
                for r in (rp.get('due') or [])[:8]:
                    label = ' · '.join(x for x in (r.get('subject'), r.get('chapter')) if x) or '复习'
                    late = '，已逾期' if r.get('date') and r['date'] < tk else ''
                    bits.append('- %s（%s%s）' % (label, r.get('date') or '未定日期', late))
                return {'ok': True, 'summary': '\n'.join(bits), 'data': rp}

            # ---- v211：教务课表 ----
            if name == 'jwgl_status':
                return self.jwgl_status()
            if name == 'jwgl_refresh':
                return self.jwgl_refresh()
            if name == 'jwgl_close':
                return self.jwgl_close()
            if name == 'jwgl_open':
                return self._host_confirm_or_run('jwgl_open', {}, win, cfg)
            # ---- v235：看图（本地路径 / 聊天 dataUrl / http(s) 链接）----
            if name == 'image_see':
                src = str(args.get('url') or args.get('path') or args.get('source') or '').strip()
                if not src:
                    return {'ok': False, 'summary': '要给我看哪张图？给图片链接、dataUrl 或本机路径'}
                data_url, err = _vision_image_data_url(src)
                if err:
                    return {'ok': False, 'summary': err}
                seen = self.vision([data_url], prompt=str(args.get('prompt') or ''), max_tokens=800)
                if not seen.get('ok'):
                    return seen
                text = str(seen.get('text') or '')
                show = args.get('show') is True or str(args.get('show') or '').lower() in ('1', 'true', 'yes')
                if show:
                    self._emit('window.__petImage && window.__petImage(%s)'
                               % json.dumps({'src': data_url, 'caption': '你让我看的这张图'},
                                            ensure_ascii=False), win)
                return {'ok': True, 'summary': text,
                        'data': {'description': text, 'shown': bool(show)}}
            # ---- v234：LLBot 表情包 ----
            if name == 'sticker_list':
                if sticker_hub is None:
                    return {'ok': False, 'summary': '这个版本没带表情包模块，重新装一下'}
                try:
                    lim = max(3, min(40, int(args.get('limit') or 12)))
                except Exception:
                    lim = 12
                try:
                    got = sticker_hub.search_stickers(
                        self._sticker_conf(),
                        query=str(args.get('query') or args.get('q') or ''),
                        mood=str(args.get('mood') or ''), limit=lim)
                except sticker_hub.StickerError as e:
                    return {'ok': False, 'summary': str(e)}
                return {'ok': True, 'summary': sticker_hub.list_summary(got, lim), 'data': got}
            if name == 'chat_sticker':
                if sticker_hub is None:
                    return {'ok': False, 'summary': '这个版本没带表情包模块，重新装一下'}
                try:
                    got = sticker_hub.pick_sticker(
                        self._sticker_conf(), sid=str(args.get('id') or ''),
                        query=str(args.get('query') or ''), mood=str(args.get('mood') or ''),
                        return_thumb=True)
                except sticker_hub.StickerError as e:
                    return {'ok': False, 'summary': str(e)}
                meta = got.get('meta') or {}
                st = {'id': str(meta.get('id') or '')[:40], 'name': str(meta.get('name') or '表情包')[:40],
                      'mood': str(meta.get('mood') or '')[:20],
                      'tags': [str(x)[:20] for x in (meta.get('tags') or [])][:6],
                      'thumb': str(got.get('thumb') or '')[:180000]}
                self._emit('window.__petSticker && window.__petSticker(%s)'
                           % json.dumps(st, ensure_ascii=False), win)
                return {'ok': True, 'summary': '已发出表情包「%s」' % st['name'],
                        'data': {'sticker': st}}
            if name == 'sticker_save':
                src = str(args.get('path') or args.get('url') or args.get('source') or '').strip()
                if not src:
                    return {'ok': False, 'summary': '要存哪张图？给我本地图片路径或 http(s) 图片链接'}
                if cfg.get('autoApprove') or self.approval_allows_everything():
                    return self._do_write('sticker_save', args, cfg)
                desc = self._learn_desc('sticker_save', args)
                rec = self.action_propose({
                    'kind': 'sticker_save',
                    'args': args,
                    'desc': desc,
                }, win=win)
                if rec.get('ok'):
                    return {'ok': False, 'need_approve': True,
                            'token': rec.get('action_id') or '',
                            'action_id': rec.get('action_id') or '',
                            'summary': rec.get('summary') or (desc + '，等主人点头')}
                return rec
        except Exception as e:
            _dbg(f'[tool] backend {name!s} fail {e!r}')
            return {'ok': False, 'summary': '工具出错：%s' % str(e)[:120]}
        return {'ok': False, 'summary': '没有这个工具：%s' % name}

    # ---------- v210：插件自管理 / 命令确认门 ----------
    def _plugin_briefing(self, no_tools=False):
        """注入系统提示的实时插件清单（含未启用），让模型不必先调工具也能回答
        「QQ 插件是什么/开没开/怎么连」。不含 token 等配置值。

        v240：no_tools=True 用于无工具流式轮——不能把插件工具名（如 px_qq_qzone）
        逐一点名，否则弱模型会照着输出 <tool name="px_..."> 伪调用当正文。
        """
        host = PLUGIN_HOST
        if host is None:
            return ''
        try:
            rows = self._plugin_rows_for_agent(host.status())
        except Exception:
            return ''
        if not rows:
            return ''
        lines = []
        for r in rows:
            desc = str(r.get('desc') or '').replace('\r', ' ').replace('\n', ' ').strip()
            if len(desc) > 84:
                desc = desc[:84] + '…'
            lines.append('- %s｜%s｜%s｜%s' % (
                r.get('id'), r.get('name'), '已启用' if r.get('on') else '未启用', desc))
        qq = next((r for r in rows if r.get('id') == 'qq'), None)
        extra = ''
        if qq and not qq.get('on'):
            extra = (
                '特别说明：qq「QQ 只读巡检」当前是关闭状态，但它已经安装、可以开启。'
                '它通过本机 NapCat（推荐用独立小号一键包，不碰主人常用 QQ）或 LLBot/LLOneBot '
                '提供的 OneBot HTTP 接口'
                '（接口默认 http://127.0.0.1:3000，事件上报默认 http://127.0.0.1:8720）'
                '拉取群/私聊消息、好友、群、聊天记录和 QQ 空间动态；默认只读不发送，'
                '关闭“只看不发”并经确认后才可代发，不代替登录；'
                'QQ 登录、扫码与风控验证必须由用户本人在 NapCat/LLBot 里完成。'
                '当用户问“QQ 插件是什么 / 能不能读 QQ 消息或空间 / 怎么开 / 能不能帮我发 QQ”时，'
                '按上面的用途、当前只读边界和本机前置如实解释，并在用户明确要打开时调用 '
                'plugin_set(pid="qq", on=true)（会先请用户确认）；'
                '不要回答“没有 QQ 功能”，也不要在未启用或协议端未连通时假装已经读到 QQ 数据。'
            )
        elif qq and qq.get('on'):
            extra = self._qq_runtime_brief(qq, host, no_tools=no_tools)
        if no_tools:
            head = (
                '【本机插件清单（实时状态）】\n'
                '这一轮是快速聊天轮：没有挂任何可调用工具，不能真的查询/写入或替人操作。'
                '只能依据下面的清单回答“插件是什么/开没开”；'
                '不要输出任何工具调用标签、函数调用语法或 JSON 参数，也不要假装已经查过 QQ、空间或任何实时数据。'
                '用户明确要你实际去查/去操作时，直接说“需要切到工具模式，我这就去试”，由系统转入带工具的一轮。\n'
            )
        else:
            head = (
                '【本机插件清单（实时状态）】\n'
                '下面是这台机器上已安装的插件及开关状态。用户问某个集成或插件（例如 QQ、微信、'
                'Git、文件、截图、剪贴板、联网、媒体等）“是什么 / 有没有 / 能不能做 / 怎么打开”，'
                '或要求启用、停用的时候：可以直接依据本清单回答；需要最新工具列表、连接地址或报错时再调 plugin_list；'
                '启用或停用调 plugin_set（写操作会先弹确认卡），插件启用后它自己的工具要下一轮才出现，'
                '不要在同一轮里假装已经调用了那些工具。\n'
            )
        return (
            head
            + '\n'.join(lines)
            + (('\n' + extra) if extra else '')
        )

    @staticmethod
    def _inject_system_block(msgs, block):
        """把一段后端实时上下文并进已有 system 消息；没有 system 就插到最前。

        msgs 元素已是浅拷贝的 dict，改 content 不会回写前端传入的历史。"""
        if not block:
            return
        for m in msgs:
            if isinstance(m, dict) and m.get('role') == 'system':
                m['content'] = str(m.get('content') or '') + '\n\n' + block
                return
        msgs.insert(0, {'role': 'system', 'content': block})

    @staticmethod
    def _inject_system_prefix(msgs, block):
        """把恒定的能力/规则块放到 system 最前面（v219 前缀缓存）。

        v276：插件清单只在状态变化时才变，和稳定的工具组提示一起放到 system 尾部，
        让跨轮消息历史保持逐字节一致；真正每轮都变的前端上下文由用户消息自身保存并重放，
        这样 DeepSeek 的自动前缀缓存才能一路命中到上一轮请求末尾。"""
        if not block:
            return
        for m in msgs:
            if isinstance(m, dict) and m.get('role') == 'system':
                m['content'] = str(block) + '\n\n' + str(m.get('content') or '')
                return
        msgs.insert(0, {'role': 'system', 'content': block})

    @staticmethod
    def _inject_tail_context(msgs, block):
        """v272：把易变上下文并到本轮最后一条 user 消息末尾，保持 system 和旧历史前缀稳定；
        只有 system 的后台任务（无 user 消息）退回追加到 system。"""
        if not block:
            return
        for m in reversed(msgs):
            if isinstance(m, dict) and m.get('role') == 'user':
                m['content'] = str(m.get('content') or '') + '\n\n' + block
                return
        Api._inject_system_block(msgs, block)

    def _plugin_rows_for_agent(self, status):
        rows = []
        for r in (status or {}).get('items') or []:
            rows.append({k: r.get(k) for k in (
                'id', 'name', 'desc', 'version', 'kind', 'on', 'loaded',
                'valid', 'error', 'tools', 'ports')})
        return rows

    def _qq_runtime_brief(self, qq, host, no_tools=False):
        """qq 已启用时，按真实 cfg 告诉模型当前能不能发、会不会自动回、观察范围。
        只取行为开关与地址，显式跳过 token。

        v240：无工具流式轮不列具体工具名（px_qq_*），只说明能力边界，
        避免模型把工具名仿写成 <tool ...> 文本泄漏到聊天。
        """
        cfg = {}
        try:
            cfg = host.cfg_of('qq') or {}
        except Exception:  # noqa: BLE001
            cfg = {}
        ro = bool(cfg.get('readOnly', True))
        auto_reply = bool(cfg.get('autoReply', False)) and not ro
        allow = str(cfg.get('allow') or '').strip()
        scope = ('白名单 QQ/群：%s' % allow[:80]) if allow else '未设白名单，所有私聊和群消息都会进信箱'
        api = str(cfg.get('api') or 'http://127.0.0.1:3000').strip()
        port = cfg.get('port') or 8720
        if no_tools:
            return (
                'QQ 插件当前已启用，但这一轮是快速聊天轮，QQ 查询/发送工具没有接入，不能真的拉消息、'
                '看空间或代发，也不能假装已经查到；也不要输出任何工具调用标签或 JSON 参数。'
                '用户明确要查 QQ/空间或代发时，直接说需要转入带工具的一轮，由系统接管。'
                '当前%s；消息范围：%s；OneBot 接口 %s。登录/扫码由用户本人在 LLBot 完成。'
                % ('为只读模式' if ro else '允许按确认发送', scope, api)
            )
        tools = '、'.join(qq.get('tools') or []) or '工具尚未注册（刚启用时下一轮才出现）'
        parts = [
            'QQ 插件当前已启用（工具：%s）。消息范围：%s；事件上报口 %s，OneBot 接口 %s。'
            % (tools, scope, port, api),
        ]
        if ro:
            parts.append(
                '当前为只读模式：没有 px_qq_send 工具、不会自动回话；主人要求代发 QQ 时，'
                '说明需先在 QQ 插件设置关闭“只看不发”，不要假装已经发出。'
            )
        else:
            parts.append(
                '当前允许发送：主人本轮明确要求，或最近对话仍在承接同一个发送/重试/确认意图时，'
                '都应直接发起 px_qq_send（插件工具的真实名字带 px_ 前缀，参数 to/text/group），'
                '不要要求主人必须换固定关键词；群号或联系人不明确时先查群/联系人工具。'
                'px_qq_send 是写操作，默认会由 ActionCenter 弹发送确认卡（主人开启自动批准时除外）；'
                '只有工具真实返回 need_approve/action_id 后才能说确认卡已出现，'
                '主人没让发的内容不要主动发，群里不主动插话、不替主人做社交决定。'
            )
        if auto_reply:
            parts.append(
                'autoReply 已开启：来信可能被自动送入对话并产生回复，群聊需克制频率，'
                '避免被协议端风控或被当成骚扰。'
            )
        else:
            parts.append('“收到就自动回”关闭：群/私聊来信只进信箱与记录，不会自动替主人回话。')
        parts.append(
            '要改 QQ 群免打扰时调用 px_qq_mute（group=群号或群名，enable=true 开 / false 关；'
            'all=true 是全群开关；bypass_at_all 控制 @全体成员 是否提醒）。它是写配置，'
            '会先弹确认卡：只有工具真实返回 need_approve/action_id 后才说确认卡已出现，'
            '别只口头说“我去设置”或假装已完成。看好友最近空间动态用 px_qq_qzone_friends；'
            '看指定人或自己的空间用 px_qq_qzone。'
        )
        parts.append(
            '若 qq_status 报连不上，多为本机 NapCat/LLBot 未启动、未登录或端口与上面不一致；'
            '扫码、登录与风控由用户本人处理，协议端未连通时不要声称已读到实时消息或空间。'
        )
        return ' '.join(parts)

    def _plugin_list_for_agent(self):
        if PLUGIN_HOST is None:
            return {'ok': False, 'summary': '插件宿主没起来', 'items': []}
        st = PLUGIN_HOST.status()
        rows = self._plugin_rows_for_agent(st)
        on = [r['id'] for r in rows if r.get('on')]
        return {
            'ok': True,
            'summary': '已启用：%s；共 %d 个插件、%d 个在运行'
                       % ('、'.join(on) or '无', len(rows), st.get('loadedCount') or 0),
            'items': rows,
        }

    def _plugin_admin_apply(self, args):
        if PLUGIN_HOST is None:
            return {'ok': False, 'summary': '插件宿主没起来'}
        pid = str((args or {}).get('pid') or '').strip()
        on = bool((args or {}).get('on'))
        if not pid:
            return {'ok': False, 'summary': '缺少插件 id'}
        if pid not in getattr(PLUGIN_HOST, 'meta', {}):
            return {'ok': False, 'summary': '没有这个插件：%s（先用 plugin_list 看 id）' % pid}
        try:
            st = PLUGIN_HOST.set_enabled(pid, on)
        except Exception as e:  # noqa: BLE001
            return {'ok': False, 'summary': '切换插件失败：%s' % str(e)[:160]}
        row = next((r for r in st.get('items', []) if r.get('id') == pid), {})
        name = row.get('name') or pid
        if on and not row.get('loaded'):
            return {'ok': False,
                    'summary': '%s 已勾选启用但加载失败：%s' % (name, row.get('error') or '未知错误')}
        tools = '、'.join(row.get('tools') or []) or '无注册工具'
        if pid == 'qq' and on:
            try:
                qcfg = PLUGIN_HOST.cfg_of('qq') or {}
            except Exception:  # noqa: BLE001
                qcfg = {}
            mode = '已关闭只看，发送经确认卡后可用' if not qcfg.get('readOnly', True) else '当前只读不发'
            return {'ok': True, 'summary': (
                '「%s」已启用并加载（%s；工具：%s）。消息/空间/发送还需要本机 NapCat 或 LLBot '
                '提供 OneBot HTTP 接口（默认 http://127.0.0.1:3000，事件上报 8720）；'
                '连不上时调 qq_status 看具体原因，自动回复需另开 autoReply。'
                % (name, mode, tools))}
        return {'ok': True, 'summary': '%s已%s（%s）' % (name, '启用' if on else '停用', tools)}

    def _wait_action_result(self, aid, desc='', wait_timeout=180):
        '''等确认卡进入终态，并把批准/拒绝/取消/超时统一成模型可见的工具结果。'''
        actions = getattr(self, '_actions', None)
        if actions is None or not hasattr(actions, 'wait_for'):
            return {'ok': False, 'need_approve': True, 'action_id': str(aid or ''),
                    'summary': '等你点头：%s' % (desc or aid)}
        cancelled = lambda: bool(getattr(self, '_agent_cancel', False))
        try:
            final = actions.wait_for(aid, wait_timeout, cancel_check=cancelled) or {}
        except TypeError:
            # 兼容没有 cancel_check 参数的旧 ActionCenter / 测试桩
            final = actions.wait_for(aid, wait_timeout) or {}
        status = final.get('status')
        if status == 'cancelled':
            return {'ok': False, 'cancelled': True, 'status': 'cancelled',
                    'summary': '主人取消了，没有执行'}
        if status == 'expired':
            return {'ok': False, 'status': 'expired', 'summary': '确认超时，动作已过期'}
        if status in ('done', 'failed'):
            result = final.get('result')
            if isinstance(result, dict):
                return result
            return {'ok': status == 'done', 'summary': str(final.get('summary') or '')[:400]}
        if getattr(self, '_agent_cancel', False):
            try:
                actions.cancel(aid, '主人停下了')
            except Exception:
                pass
            return {'ok': False, 'cancelled': True, 'status': 'cancelled', 'summary': '主人停下了'}
        if status == 'executing':
            return {'ok': False, 'need_approve': True, 'status': 'executing', 'action_id': aid,
                    'summary': '动作还在执行：%s' % (desc or '')}
        return {'ok': False, 'need_approve': True, 'status': 'pending', 'action_id': aid,
                'summary': '还在等主人确认：%s' % (desc or '')}

    def _host_confirm_or_run(self, kind, payload, win, cfg=None, wait_timeout=180):
        """需确认的本机动作：出确认卡并等主人处理，批准后由 action_apply 执行，
        结果经 ActionCenter 回传给正在等待的同一轮 Agent 工具调用。

        autoApprove（与文件写入同一开关）打开时不打断，直接执行。
        """
        if cfg is None:
            cfg = files_cfg()
        if cfg.get('autoApprove') or self.approval_allows_everything():
            return self._action_apply_op(kind, payload, 'auto:%s' % kind)
        desc = self._host_action_desc(kind, payload)
        rec = self.action_propose({'kind': kind, 'args': payload, 'desc': desc}, win=win)
        aid = str((rec or {}).get('action_id') or '')
        if not aid:
            return rec if isinstance(rec, dict) else {'ok': False, 'summary': '没能创建确认卡'}
        if rec.get('status') in ('done', 'failed', 'cancelled', 'expired'):
            return rec
        return self._wait_action_result(aid, desc=desc, wait_timeout=wait_timeout)

    def _do_write(self, name, args, cfg=None):
        cfg = cfg or files_cfg()
        if name == 'file_write':
            p = under_roots(args.get('path'), cfg)
            if not p:
                return {'ok': False, 'summary': '这个路径不在白名单里，写不了'}
            text = str(args.get('text') or '')
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                shutil.copyfile(p, p.with_name(p.name + '.prev'))
            p.write_text(text, encoding='utf-8')
            return {'ok': True, 'summary': '写好了 %s（%d 字）' % (p.name, len(text)), 'data': {'path': str(p)}}
        if name == 'note_append':
            text = str(args.get('text') or '').strip()
            if not text:
                return {'ok': False, 'summary': '笔记内容空着'}
            base = Path(cfg.get('vault') or Path(cfg['roots'][0]) / 'notes').expanduser()
            base.mkdir(parents=True, exist_ok=True)
            p = base / ('inbox-%s.md' % time.strftime('%Y-%m'))
            title = str(args.get('title') or '').strip()
            block = f'\n## {time.strftime('%m-%d %H:%M')!s}{' ' + title if title else ''!s}\n\n{text!s}\n'
            with p.open('a', encoding='utf-8') as f:
                f.write(block)
            return {'ok': True, 'summary': '记进笔记收件箱了：%s' % p.name, 'data': {'path': str(p)}}
        if name == 'sticker_save':
            if sticker_hub is None:
                return {'ok': False, 'summary': '这个版本没带表情包模块，重新装一下'}
            src = str(args.get('path') or args.get('url') or args.get('source') or '').strip()
            if not src:
                return {'ok': False, 'summary': '没给图片：要本地图片路径或 http(s) 图片链接'}
            meta = {'name': args.get('name'), 'mood': args.get('mood'), 'tags': args.get('tags'),
                    'caption': args.get('caption'), 'scene': args.get('scene'),
                    'category': args.get('category')}
            try:
                buf, filename = sticker_hub.load_image_source(src)
                res = sticker_hub.upload_sticker_bytes(buf, filename, meta, self._sticker_conf())
            except sticker_hub.StickerError as e:
                return {'ok': False, 'summary': str(e)}
            item = res.get('item') or {}
            return {'ok': True, 'summary': res.get('message') or '存进表情包库了',
                    'data': {'sticker': item, 'duplicate': bool(res.get('duplicate'))}}
        return {'ok': False, 'summary': '没有这个写操作'}

    def approve(self, token):
        token = str(token or '')
        rec = self._actions.record(token)
        if rec is not None:
            return self.action_apply(token, True)
        item = PENDING.pop(token, None)
        if not item:
            return {'ok': False, 'err': '这条已经过期了'}
        if time.time() - item['at'] > APPROVE_TTL:
            return {'ok': False, 'err': '等太久了，重新让它写一次'}
        if item.get('learn'):
            res = self._learn_apply_op(item['name'], item.get('args') or {}, 'lk:' + str(token))
            ok = bool(res.get('ok'))
            # 不再额外推一条 note：卡片那边点完本来就会落一行「允许了：…」，免得同一件事说两遍
            return {'ok': ok, 'summary': res.get('summary') or res.get('err') or ''}
        res = self._do_write(item['name'], item['args'])
        self._agent_event({'type': 'note', 'text': ('· ' if res.get('ok') else '· 没写成：') + str(res.get('summary') or '')})
        return {'ok': bool(res.get('ok')), 'summary': res.get('summary') or ''}

    def reject(self, token):
        token = str(token or '')
        if self._actions.record(token) is not None:
            return self.action_cancel(token)
        item = PENDING.pop(token, None)
        if not item:
            return {'ok': False, 'err': '这条已经过期了'}
        self._agent_event({'type': 'note', 'text': '· 好，这次不写了'})
        return {'ok': True}

    def pending_list(self):
        now = time.time()
        for k in [k for k, v in list(PENDING.items()) if now - v['at'] > APPROVE_TTL]:
            PENDING.pop(k, None)
        items = []
        for rec in self._actions.pending():
            items.append({'token': rec['action_id'], 'action_id': rec['action_id'],
                          'run_id': rec.get('run_id') or '', 'step': rec.get('step') or 0,
                          'name': rec.get('kind') or '', 'desc': rec.get('desc') or '',
                          'at': int(rec.get('at') or 0)})
        items += [{'token': k, 'name': v['name'], 'desc': v['desc'], 'at': int(v['at'])} for k, v in PENDING.items()]
        return {'ok': True, 'items': items}


    def files_get(self):
        return {'ok': True, 'cfg': files_cfg(), 'path': str(FILE_CFG)}

    def files_save(self, patch):
        return save_files_cfg(patch)

    def files_open(self):
        try:
            FILE_CFG.parent.mkdir(parents=True, exist_ok=True)
            if not FILE_CFG.exists():
                save_files_cfg({})
            if sys.platform.startswith('win'):
                os.startfile(str(FILE_CFG))
            return {'ok': True, 'path': str(FILE_CFG)}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150]}

    def _agent_say(self, text, win=None, req_id='', think='', secs=0):
        '''把最终答复按块吐给页面，复用流式那套回调。'''

        text = _strip_textual_tool_calls(str(text or '')).strip()
        if not text:
            self._emit('window.__chatErr && window.__chatErr(%s, %s)'
                       % (json.dumps('接口没返回内容'), json.dumps(req_id or '')), win)
            return
        think_text = str(think or '').strip()[:4000]
        if think_text and not secs:
            secs = 1
        i = 0
        while i < len(text):
            if self._agent_cancel:
                break
            piece = text[i:i + 24]
            i += 24
            self._emit('window.__chatChunk && window.__chatChunk(%s, %s)'
                       % (json.dumps(piece), json.dumps(req_id or '')), win)
            time.sleep(0.02)
        self._emit('window.__chatDone && window.__chatDone(%s, %s, %s, %s)'
                   % (json.dumps(text), json.dumps(think_text), json.dumps(int(secs) if think_text else 0),
                      json.dumps(req_id or '')), win)

    def _agent_bg_say(self, text, meta=None, win=None, ok=True):
        '''后台任务的结果：不走 typing/流式，直接落一条宠物消息 + 气泡。

        先把最终状态写进台账再发页面：页面没开也能查到这次到底成了没有。'''

        text = _strip_textual_tool_calls(str(text or '')).strip()
        meta = meta or {}
        if meta.get('run_id'):
            self._bg_finish(meta['run_id'], meta.get('attempt'), ok,
                            text if ok else '', '' if ok else text)
        if not text:
            return
        self._emit(f'window.__agentSay && window.__agentSay({json.dumps(text, ensure_ascii=False)!s}, {json.dumps(meta or {}, ensure_ascii=False)!s})', win)

    def _agent_worker(self, messages, base, key, model, cfg, bg=False, meta=None, target=None, req_id=''):
        url = base.rstrip('/')
        if not url.endswith('/chat/completions'):
            url = url + '/chat/completions'
        msgs = _expand_vision_messages([dict(m) for m in messages])
        # v276：工具清单不再按每轮 tool_tag 裁剪、也不再在单轮中途把 activated 工具塞进 tools——
        # 这两件事都会改变请求里的工具 schema 前缀，让 DeepSeek 的上下文缓存整段失效。
        # 固定全量基表 + 固定首轮渐进集（低频工具通过 tool_describe 在工具结果里拿 schema）。
        base_filtered = list(AGENT_TOOLS)
        # v279：后台任务可按 meta.tools 白名单只下发需要的工具（空列表=完全不给工具）；
        # meta.discover=True 时额外挂 tool_describe，让模型按需取回未展示工具的参数说明。
        bg_restrict = False
        bg_discover = False
        bg_allow = None
        if bg and isinstance(meta, dict) and 'tools' in meta:
            raw_allow = meta.get('tools')
            bg_allow = ({str(n).strip() for n in raw_allow if str(n).strip()}
                        if isinstance(raw_allow, (list, tuple, set)) else set())
            bg_restrict = True
            bg_discover = bool(meta.get('discover'))
            base_filtered = [s for s in base_filtered
                             if tcatalog.tool_name(s) in bg_allow]
        no_tool_task = bg_restrict and not bg_allow and not bg_discover
        progressive = (not bg) and len(base_filtered) > tcatalog.PROGRESSIVE_THRESHOLD
        try:
            if not no_tool_task:
                self._inject_system_prefix(msgs, tcatalog.STABLE_AGENT_RULES)
        except Exception as _e:  # noqa: BLE001
            _dbg('[agent] stable rules inject fail %r' % (_e,))
        stable_blocks = []
        if progressive or bg_discover:
            try:
                # 后台只暴露 tool_describe 时，也给出工具组提示，模型才知道能 describe 什么
                hint_pool = base_filtered if progressive else list(AGENT_TOOLS)
                hint = tcatalog.pool_hint(hint_pool)
                if hint:
                    stable_blocks.append(hint)
            except Exception as _e:  # noqa: BLE001
                _dbg('[agent] pool hint fail %r' % (_e,))
        try:
            if not no_tool_task:
                pb = self._plugin_briefing()
                if pb:
                    stable_blocks.append(pb)
        except Exception as _e:
            _dbg('[agent] plugin briefing inject fail %r' % (_e,))
        if stable_blocks:
            # 这些内容只在插件状态变化时变，放稳定 system 尾部；放本轮 user 尾部会让
            # 下一轮重放时旧 user 消息缺少这段，前缀直接断在上一轮消息末尾。
            self._inject_system_block(msgs, '\n\n'.join(stable_blocks))
        temp = float(cfg.get('temp') or 0.7)
        no_tools = False
        tools_used = False
        want_think = bool(cfg.get('think'))
        agent_think = []
        agent_started = time.time()
        max_tokens_cur = int(cfg.get('max_tokens') or 2048)
        length_retries = 0
        # v219：渐进披露已激活的工具名（仅本 worker 生命周期累积）。
        activated = set() if bg_restrict else (set(tcatalog.CORE_AGENT) | TOOL_ALWAYS)
        # v276：每轮开始时定死本 worker 的工具 schema 列表，整轮请求保持一致；插件工具也只取一次。
        visible_fixed = tcatalog.select_agent_tools(
            base_filtered, activated, progressive=True,
            core=tcatalog.CORE_AGENT | TOOL_ALWAYS) if progressive else list(base_filtered)
        try:
            extra_all = list(PLUGIN_HOST.tool_specs()) if PLUGIN_HOST else []
        except Exception:
            extra_all = []
        extra_fixed = [s for s in extra_all
                       if not bg_restrict or tcatalog.tool_name(s) in bg_allow]
        want_describe = progressive or bg_discover
        fixed_tools = list(visible_fixed) + list(extra_fixed) + (
            [tcatalog.describe_tool_spec()] if want_describe else [])
        if bg_restrict and not fixed_tools:
            no_tools = True
        promise_nudges = 0
        if bg:
            say = lambda t, think='', secs=0: self._agent_bg_say(t, meta, target)
        else:
            def say(t, think='', secs=0):
                # 兼容只接受 (text, target, req_id) 的调用方/测试桩
                if think or secs:
                    return self._agent_say(t, target, req_id, think, secs)
                return self._agent_say(t, target, req_id)
        ev = lambda e: self._agent_event(e, target)
        try:
            for step in range(AGENT_MAX_STEPS):
                if not bg and self._agent_cancel:
                    self._emit('window.__chatErr && window.__chatErr(%s, %s)'
                               % (json.dumps('停下了'), json.dumps(req_id or '')), target)
                    return
                payload = {'model': model, 'messages': msgs, 'temperature': temp,
                           'max_tokens': max_tokens_cur, 'stream': False}
                if not no_tools:
                    payload['tools'] = list(fixed_tools)
                    payload['tool_choice'] = 'auto'
                # 本轮实际允许调用的工具范围（含未激活但属于全量基表的工具）：
                # 文本伪调用即使没出现在渐进首轮 schema 里，只要是允许工具就照常执行并激活。
                allowed_names = set()
                if bg_restrict:
                    # 后台白名单：只允许已下发的工具 + 已通过 tool_describe 取回说明的工具
                    allowed_names = set(tcatalog.names_of(fixed_tools)) | set(activated)
                else:
                    for spec in list(base_filtered) + list(extra_fixed) + [tcatalog.describe_tool_spec()]:
                        nm = ((spec or {}).get('function') or {}).get('name')
                        if nm:
                            allowed_names.add(str(nm))
                try:
                    if bg:
                        _dbg('[agent] bg POST %s run=%s' % (url, (meta or {}).get('run_id')))
                    if want_think:
                        # v278：思考模式会消耗推理 token（按输出计费），由用户显式开关
                        think_payload = dict(payload)
                        think_payload['reasoning_effort'] = 'medium'
                        try:
                            data = self._post_chat(url, key, think_payload)
                        except Exception as te:
                            import urllib.error
                            if isinstance(te, urllib.error.HTTPError) and te.code in (400, 422):
                                _dbg('[agent] reasoning_effort unsupported (%s), retry plain' % te.code)
                                want_think = False
                                data = self._post_chat(url, key, payload)
                            else:
                                raise
                    else:
                        data = self._post_chat(url, key, payload)
                    if bg:
                        _dbg('[agent] bg resp %d' % len(json.dumps(data, ensure_ascii=False)))
                except Exception as e:
                    import urllib.error
                    if isinstance(e, urllib.error.HTTPError) and e.code in (400, 413, 422):
                        kind = _classify_chat_http_error(e)
                        if kind == 'context':
                            raise RuntimeError('聊天上下文太长了，先把旧聊天压缩一下再试') from None
                        # v280：只有首轮、还没成功跑过工具、且服务端明确说「不支持工具」时
                        # 才降级成纯聊天；其它 400/422 原样抛出，避免误报“只能聊天”。
                        if (not no_tools and not tools_used and step == 0
                                and e.code in (400, 422) and kind == 'no_tools'):
                            _dbg('[agent] model rejected tools (%s): %s' % (
                                e.code, _http_error_text(e, 160)))
                            no_tools = True
                            ev({'type': 'note', 'text': '这个模型不支持工具调用，只能聊天'})
                            msgs = [{'role': 'system',
                                     'content': '你没有工具权限，只能用已知信息回答，别假装查过数据。'}] + msgs
                            continue
                    raise
                # v200 F6-2：解析 usage，按日累计本地计数（不落正文），推一张 token/费用小牌。
                usage_today = _usage_record(data.get('usage'), model)
                self._emit('window.__usageTick && window.__usageTick(%s)'
                           % json.dumps(usage_today, ensure_ascii=False), target)
                choice = (data.get('choices') or [{}])[0] or {}
                finish_reason = str(choice.get('finish_reason') or '')
                if finish_reason == 'length':
                    nxt = min(4096, max(max_tokens_cur * 2, max_tokens_cur + 512))
                    if length_retries < 1 and nxt > max_tokens_cur:
                        length_retries += 1
                        max_tokens_cur = nxt
                        _dbg('[agent] finish=length, retry with max_tokens=%d' % max_tokens_cur)
                        continue
                    say('模型回复被长度上限截断了，我把单次输出调大了一些，你再发一次我接着弄。')
                    return
                msg = choice.get('message') or {}
                rc = str(msg.get('reasoning_content') or msg.get('reasoning') or '').strip()
                if rc:
                    agent_think.append(rc)
                calls = list(msg.get('tool_calls') or [])
                # 兼容老式单函数调用格式（部分 OpenAI 兼容端点仍返回 function_call）。
                if not calls and isinstance(msg.get('function_call'), dict):
                    fc = msg.get('function_call') or {}
                    if fc.get('name'):
                        calls = [{'id': 'fc%d' % step, 'type': 'function',
                                  'function': {'name': fc.get('name'),
                                               'arguments': fc.get('arguments') or '{}'}}]
                content = msg.get('content') or ''
                if content and '<' in content:
                    content = _strip_textual_tool_calls(content)
                if not calls and '<' in (msg.get('content') or ''):
                    # v240：模型把工具调用写成 <tool name="px_...">{...}</tool> 正文时，
                    # 解析成真实调用继续跑；工具不在允许范围或解析失败则至少剥掉标签。
                    cleaned, pseudo = _textual_tool_calls(msg.get('content') or '')
                    if pseudo:
                        usable = [c for c in pseudo
                                  if c.get('valid') and c.get('name') in allowed_names]
                        _dbg('[agent] textual tool calls %s usable=%d/%d' % (
                            ','.join(c.get('name', '') for c in pseudo),
                            len(usable), len(pseudo)))
                        content = cleaned
                        if usable:
                            calls = [{
                                'id': 'txt%d_%d' % (step, i), 'type': 'function',
                                'function': {'name': c['name'],
                                             'arguments': json.dumps(c.get('args') or {},
                                                                      ensure_ascii=False)}}
                                for i, c in enumerate(usable)]
                if not calls:
                    # v242：只承诺“我去查/让我看看”却停住时，续推 1-2 轮要求真正调用工具。
                    if content and _looks_like_tool_promise(content):
                        if no_tools:
                            say('这个模型这轮没法调用工具，我没法真的去查；可以在设置里换一个支持工具调用的模型再试。')
                            return
                        if promise_nudges < 2:
                            promise_nudges += 1
                            _dbg('[agent] promise without tool call, nudge %d: %r' % (
                                promise_nudges, content[:80]))
                            msgs.append({'role': 'assistant', 'content': content})
                            msgs.append({'role': 'user', 'content': _tool_promise_nudge(progressive or bg_discover)})
                            continue
                        say('这一步我没真正调起工具，先不让你干等；可以再发一次，我马上重试。')
                        return
                    final_think = '\n\n'.join(agent_think).strip()[-4000:]
                    final_secs = max(1, int(round(time.time() - agent_started))) if final_think else 0
                    say(content or '这一步没调起来，我换个方式再试。', final_think, final_secs)
                    return
                msgs.append({'role': 'assistant', 'content': content,
                             'tool_calls': calls})
                tools_used = True
                for call in calls:
                    if not isinstance(call, dict):
                        continue
                    if not bg and self._agent_cancel:
                        break
                    fn = call.get('function') or {}
                    name = str(fn.get('name') or '').strip()
                    cid = call.get('id') or name or ('call%d' % step)
                    raw = fn.get('arguments')
                    if raw is None or raw == '':
                        raw = '{}'
                    parse_err = ''
                    if isinstance(raw, dict):
                        args = raw
                    elif isinstance(raw, str):
                        try:
                            args = json.loads(raw)
                        except Exception as ex:
                            args = None
                            parse_err = '参数不是合法 JSON（%s）' % str(ex)[:60]
                        if not parse_err and not isinstance(args, dict):
                            args = None
                            parse_err = '参数必须是 JSON 对象'
                    else:
                        args = None
                        parse_err = '参数格式不正确'
                    # 提示词里插件工具常省略 px_ 前缀：模型按提示词调用时帮着补回前缀
                    if name and name not in allowed_names and ('px_' + name) in allowed_names:
                        name = 'px_' + name
                    if not name or name not in allowed_names:
                        bad_args = args if isinstance(args, dict) else {}
                        res = {'ok': False, 'code': 'E_TOOL_UNKNOWN',
                               'summary': '工具「%s」这一轮不可用，没有执行。%s' % (
                                   name or '空',
                                   '可先调用 tool_describe 取回它的参数说明。' if bg_discover else '')}
                        ev({'type': 'tool_start', 'id': cid, 'name': name, 'args': bad_args})
                        ev({'type': 'tool_result', 'id': cid, 'name': name,
                            'ok': False, 'summary': res['summary'][:120]})
                        msgs.append({'role': 'tool', 'tool_call_id': cid,
                                     'content': _tool_result_content(res)})
                        continue
                    if parse_err:
                        res = {'ok': False, 'code': 'E_BAD_ARGS',
                               'summary': '没有执行：%s。请按工具 schema 重新生成参数后再调用。' % parse_err}
                        ev({'type': 'tool_start', 'id': cid, 'name': name, 'args': {}})
                        ev({'type': 'tool_result', 'id': cid, 'name': name,
                            'ok': False, 'summary': res['summary'][:120]})
                        msgs.append({'role': 'tool', 'tool_call_id': cid,
                                     'content': _tool_result_content(res)})
                        continue
                    # v219：tool_describe 是元工具，只回 schema 并激活，不走业务路由/确认/前端动作卡。
                    if name == tcatalog.DESCRIBE_TOOL_NAME:
                        # 后台白名单模式下连同插件工具一起检索，取回后可解锁调用
                        pool = (list(AGENT_TOOLS) + list(extra_all)) if bg_restrict else AGENT_TOOLS
                        dres = tcatalog.describe_result(
                            pool, args.get('names'), str(args.get('query') or ''))
                        for an in (dres.get('activated') or []):
                            activated.add(str(an))
                        msgs.append({'role': 'tool', 'tool_call_id': cid,
                                     'content': _tool_result_content(dres)})
                        continue
                    # 兜底：模型若直接发起了未预激活的真实调用，照常执行，并在后续轮保留其 schema。
                    activated.add(name)
                    ev({'type': 'tool_start', 'id': cid, 'name': name, 'args': args})
                    try:
                        res = self._run_tool(name, args, target)
                    except Exception as ex:
                        _dbg('[agent] tool %s raised %r' % (name, ex))
                        res = {'ok': False, 'code': 'E_TOOL_EXC',
                               'summary': '工具执行出错：%s' % str(ex)[:160]}
                    if not isinstance(res, dict):
                        res = {'ok': bool(res), 'summary': str(res)[:200]}
                    ev({'type': 'tool_result', 'id': cid, 'name': name,
                        'ok': bool(res.get('ok')), 'summary': str(res.get('summary') or '')[:120]})
                    msgs.append({'role': 'tool', 'tool_call_id': cid,
                                 'content': _tool_result_content(res)})
            say('这一步有点绕，我先停一下。你告诉我先做哪件，我再接着弄。')
        except Exception as e:
            import urllib.error
            if isinstance(e, urllib.error.HTTPError):
                detail = _http_error_text(e, 200)
                hint = {401: '密钥不对', 403: '没有权限', 404: '地址或模型名不对',
                        429: '太频繁或额度用完了'}.get(e.code, '')
                msg = f'HTTP {e.code!s} {hint!s} {detail!s}'.strip()[:240]
            else:
                msg = str(e)[:200]
            _dbg(f'[agent] fail {msg!r}')
            if bg:
                m2 = dict(meta or {})
                m2['failed'] = 1
                m2['err'] = msg[:120]
                self._agent_bg_say('（定时任务没跑成：%s）' % msg[:80], m2, ok=False)
            else:
                self._emit('window.__chatErr && window.__chatErr(%s, %s)'
                           % (json.dumps(msg), json.dumps(req_id or '')), target)
        finally:
            if bg:
                self._bg_busy = False
            else:
                self._agent_busy = False

    def usage_summary(self):
        """v200 F6-2：今日 token/估算费用 + 近 30 天逐日明细；只含计数，无对话正文。"""
        return {'ok': True, **_usage_summary()}

    def mem_read(self):
        try:
            text = MEM_FILE.read_text(encoding='utf-8') if MEM_FILE.exists() else ''
            return {'ok': True, 'text': text, 'path': str(MEM_FILE)}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150], 'path': str(MEM_FILE)}

    def mem_write(self, text):
        try:
            with MEM_WRITE_LOCK:
                MEM_FILE.parent.mkdir(parents=True, exist_ok=True)
                if MEM_FILE.exists():
                    shutil.copyfile(MEM_FILE, MEM_FILE.with_suffix('.md.prev'))
                tmp = MEM_FILE.with_suffix('.md.tmp')
                tmp.write_text(str(text or ''), encoding='utf-8')
                os.replace(tmp, MEM_FILE)
            return {'ok': True, 'path': str(MEM_FILE), 'size': MEM_FILE.stat().st_size}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150]}

    def mem_open(self):
        '''用系统默认编辑器打开 memory.md（记事本也行，改完下次启动生效）。'''

        try:
            MEM_FILE.parent.mkdir(parents=True, exist_ok=True)
            if not MEM_FILE.exists():
                MEM_FILE.write_text('', encoding='utf-8')
            if sys.platform.startswith('win'):
                os.startfile(str(MEM_FILE))
            else:
                subprocess.Popen(['xdg-open', str(MEM_FILE)])
            return {'ok': True, 'path': str(MEM_FILE)}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150]}

    def goals_read(self):
        try:
            raw = GOAL_FILE.read_text(encoding='utf-8') if GOAL_FILE.exists() else ''
            goals = json.loads(raw) if raw.strip() else []
            if not isinstance(goals, list):
                goals = []
            return {'ok': True, 'goals': goals, 'path': str(GOAL_FILE)}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150], 'goals': [], 'path': str(GOAL_FILE)}

    def goals_write(self, goals):
        try:
            if isinstance(goals, str):
                goals = json.loads(goals or '[]')
            if not isinstance(goals, list):
                return {'ok': False, 'err': '目标是数组'}
            GOAL_FILE.parent.mkdir(parents=True, exist_ok=True)
            if GOAL_FILE.exists():
                shutil.copyfile(GOAL_FILE, GOAL_FILE.with_suffix('.json.prev'))
            tmp = GOAL_FILE.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(goals, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(tmp, GOAL_FILE)
            return {'ok': True, 'path': str(GOAL_FILE), 'n': len(goals)}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150]}

    def _settle_before_exit(self, timeout=1.5):
        '''退出前给在途写入一个收尾窗口，并记下等到的结果。'''

        t0 = time.time()
        settled = False
        try:
            settled = self._learn_lock.acquire(timeout=timeout)
            if settled:
                self._learn_lock.release()
        except Exception:
            settled = False
        # v183：等正在往主窗推数据的 evaluate_js 收尾，销毁前不能有它在飞
        push_wait = 0.0
        deadline = time.time() + 1.5
        while time.time() < deadline and int(getattr(self, '_pushing', 0)) > 0:
            time.sleep(0.02)
            push_wait = round(time.time() - t0, 3)
        if int(getattr(self, '_pushing', 0)) > 0:
            _dbg('[life] settle: 仍有 domain-sync 在飞，放弃等待')
        # 桥接调用也必须落地：销毁窗口时还有回执没写回去，WebView2 直接抛 CLR 异常
        bridge_wait = 0.0
        deadline = time.time() + 1.5
        while time.time() < deadline and int(getattr(self, '_in_bridge', 0)) > 0:
            time.sleep(0.02)
            bridge_wait = round(time.time() - t0, 3)
        if int(getattr(self, '_in_bridge', 0)) > 0:
            _dbg('[life] settle: 仍有桥接调用在飞，放弃等待')
        self._quit_stage = 'exit'
        _life('exit', waited=round(time.time() - t0, 3), push=push_wait, bridge=bridge_wait,
              settled=bool(settled), ops=len(getattr(self, '_learn_ops', {})),
              chat=getattr(self, '_chat_state', 'none'))
        if not settled:
            _dbg('[life] settle timeout: 还有写入没排空，交给 SQLite 回执恢复')
        return settled

    def quit(self, from_closed=False):
        '''退出：托盘/按钮/关窗三条路都走这里，只跑一次。

        v140 修：以前关窗事件里再 destroy 一次会偶发崩（窗口已经被销毁，
        再调 destroy 在 pywebview 里可能直接触发进程异常）；托盘退出又会让
        closed 事件再进来一遍。用 _quitting 挡住重入，关窗路径直接收尾。

        v182：销毁同样推迟到这次桥接调用返回之后，并在退出前给在途写入留
        收尾时间；硬退出分支超时会记下卡在哪个阶段，退出码不再掩盖它。'''
        global _QUITTING
        if getattr(self, '_quitting', False):
            _life('quit-reentry', at=self._quit_stage)
            return
        self._quitting = True
        _QUITTING = True
        ev = getattr(self, '_focus_watch_stop', None)
        if ev is not None:
            try:
                ev.set()
            except Exception:
                pass
        self._quit_stage = 'tray'
        _life('quit-begin', from_closed=from_closed)
        try:
            if self._tray:
                self._tray.stop()
        except Exception:
            pass
        if from_closed:
            self._settle_before_exit()
            os._exit(0)
        self._quit_stage = 'windows'
        with self._win_lock:
            cw = getattr(self, '_chat_win', None)
            self._chat_win = None
            if cw is not None:
                self._chat_state = 'closing'
        main_win = self._window

        def _teardown():
            # 先等在途回执落地，再拆窗口：顺序反了就是 0xE0434352
            self._quit_stage = 'settle'
            self._settle_before_exit()
            if cw is not None:
                try:
                    if self._destroy_window(cw, tag='quit-chat'):
                        _life('quit-chat-destroyed')
                except Exception as e:
                    _dbg('[quit] chat destroy fail %r' % (e,))
            self._quit_stage = 'main'
            try:
                if self._destroy_window(main_win, tag='quit-main'):
                    _life('quit-main-destroyed')
            except Exception:
                _life('quit-main-destroy-fail')
                os._exit(0)

        def _hard_exit():
            _dbg('[quit] hard exit at stage=%s' % (self._quit_stage,))
            os._exit(0)

        t = threading.Timer(0.2, _teardown)
        t.daemon = True
        t.start()
        t2 = threading.Timer(3.0, _hard_exit)
        t2.daemon = True
        t2.start()

    def toggle_show(self):
        try:
            if self._window.hidden:
                self._window.show()
            else:
                self._window.hide()
        except Exception:
            pass

    def toggle_top(self):
        self.top = not getattr(self, "top", True)
        apply_topmost(self.top)
        # 同步到页面上的 ◎ 按钮，避免两边状态不一致
        try:
            st = load_state()
            st["pin"] = self.top
            save_state(st)
        except Exception:
            pass
        _eval_async(self._window,
                    "window.__setPinUI && window.__setPinUI(%s)" % ("true" if self.top else "false"))

    def app_info(self):
        frozen = bool(getattr(sys, 'frozen', False))
        return {'version': APP_VERSION, 'dir': str(_install_dir()), 'data': str(_app_dir()), 'frozen': frozen, 'exe': str(Path(sys.executable)) if frozen else ''}

    def update_pick(self):
        '''弹系统选择框挑一个更新包，返回路径（取消返回空串）。'''

        w = self._window
        if not w:
            return ''
        try:
            r = w.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=False, file_types=('更新包 (*.zip)', '所有文件 (*.*)'))
        except Exception as e:
            _dbg(f'[upd] dialog fail {e!r}')
            return ''
        if not r:
            return ''
        if isinstance(r, (list, tuple)):
            return r[0]
        return str(r)

    def update_stage(self, path):
        '''校验 + 解压更新包，暂存到 %APPDATA%\\WhalePet\\update\\staging。'''

        d = _stage_pkg(Path(str(path or '')))
        _dbg(f'[upd] stage {path!r} -> { {k: v for k, v in d.items() if k != 'root'}!r}')
        if d.get('ok'):
            self._upd_root = d['root']
        return d

    def update_apply(self):
        '''拉起独立更新脚本，然后自己退出；脚本等退出后覆盖文件并重启。'''

        root = Path(str(getattr(self, '_upd_root', '') or ''))
        if not root or not root.exists():
            return {'ok': False, 'err': '还没有暂存好的更新包'}
        r = _apply_update(root)
        _dbg(f'[upd] apply root={root!s} -> {r!r}')
        if r.get('ok'):
            threading.Timer(0.9, self.quit).start()
        return r

    def plugins_list(self):
        try:
            if PLUGIN_HOST:
                return PLUGIN_HOST.status()
            return {'ok': False, 'items': []}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150], 'items': []}

    def plugin_toggle(self, pid, on):
        if not PLUGIN_HOST:
            return {'ok': False, 'err': '插件宿主没起来'}
        PLUGIN_HOST.set_enabled(str(pid), bool(on))
        return PLUGIN_HOST.status()

    def plugin_cfg(self, pid, cfg):
        if not PLUGIN_HOST:
            return {'ok': False, 'err': '插件宿主没起来'}
        PLUGIN_HOST.save_cfg(str(pid), cfg or {})
        return PLUGIN_HOST.status()

    # ---------- v238：LLBot / QQ 登录助手 ----------
    def _llbot_conf(self):
        ''' QQ 插件配置 + 环境变量，给 WebUI 地址与可选的 LLBot 启动路径。 '''
        cfg = {}
        try:
            if PLUGIN_HOST is not None:
                q = PLUGIN_HOST.cfg_of('qq') or {}
                for k in ('stickerWebui', 'stickerToken', 'llbotExe'):
                    if q.get(k):
                        cfg[k] = q.get(k)
        except Exception:
            pass
        for ek, key in (('WHALEPET_LLBOT_WEBUI', 'stickerWebui'),
                        ('WHALEPET_LLBOT_TOKEN', 'stickerToken'),
                        ('WHALEPET_LLBOT_EXE', 'llbotExe')):
            v = os.environ.get(ek)
            if v:
                cfg[key] = v
        return cfg

    def llbot_login_status(self):
        ''' 只查状态，不启动进程、不碰登录凭据。 '''
        if not PLUGIN_HOST:
            return {'ok': False, 'loggedIn': False, 'msg': '插件宿主没起来'}
        try:
            one = next((x for x in (PLUGIN_HOST.status().get('items') or [])
                        if x.get('id') == 'qq'), None)
            if not one or not one.get('loaded'):
                return {'ok': False, 'loggedIn': False,
                        'msg': 'QQ 插件还没加载：先在插件面板打开开关，再检查登录状态'}
            r = PLUGIN_HOST.call_tool('qq_status', {}) or {}
        except Exception as e:
            return {'ok': False, 'loggedIn': False,
                    'msg': '检查失败：%s' % str(e)[:120]}
        text = str(r.get('summary') or r.get('err') or r.get('msg') or '没拿到状态')
        ok = bool(r.get('ok'))
        return {'ok': ok, 'loggedIn': ok and ('登录的是' in text), 'msg': text}

    def llbot_open(self):
        ''' 用户点按钮时：按配置启动 LLBot（可选）+ 打开 WebUI + 回报登录态。

        登录/扫码仍由用户本人在 LLBot 窗口完成；QQ 已登录时会直接复用登录态，
        不会要求重新扫码。只有配置了 llbotExe 且当前未登录才会启动进程。
        '''
        conf = self._llbot_conf()
        try:
            webui = sticker_hub.webui_base(conf)
        except Exception:
            webui = 'http://127.0.0.1:3080'
        status = self.llbot_login_status()
        started = False
        exe = str(conf.get('llbotExe') or '').strip().strip('"')
        if exe and not status.get('loggedIn'):
            p = Path(exe).expanduser()
            if not p.is_file():
                return {'ok': False, 'msg': 'LLBot 路径不存在：%s' % p,
                        'webui': webui, 'started': False, 'loggedIn': False}
            try:
                flags = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | \
                        getattr(subprocess, 'DETACHED_PROCESS', 0)
                subprocess.Popen([str(p)], cwd=str(p.parent),
                                 creationflags=flags, close_fds=True)
                started = True
            except Exception as e:
                return {'ok': False, 'msg': '启动 LLBot 失败：%s' % str(e)[:120],
                        'webui': webui, 'started': False, 'loggedIn': False}
        opened = False
        try:
            webbrowser.open(webui)
            opened = True
        except Exception:
            try:
                os.startfile(webui)
                opened = True
            except Exception:
                pass
        if status.get('loggedIn'):
            msg = 'QQ 已经登录：%s；已打开 LLBot WebUI' % status.get('msg')
        elif started:
            msg = ('已启动 LLBot 并打开 WebUI（%s）。请在窗口里扫码/登录；'
                   '完成后点「检查登录状态」。' % webui)
        else:
            msg = ('已打开 LLBot WebUI（%s）。请确认 LLBot 已启动并登录；'
                   '完成后点「检查登录状态」。想让桌宠自动启动，'
                   '可在插件配置里填 LLBot 可执行文件路径。' % webui)
        return {'ok': opened or started, 'msg': msg, 'webui': webui,
                'started': started, 'opened': opened,
                'loggedIn': bool(status.get('loggedIn'))}

    def plugin_reload(self):
        '''改完插件文件后重扫一遍：先全停，再按勾选加载。'''

        if not PLUGIN_HOST:
            return {'ok': False, 'err': '插件宿主没起来'}
        for pid in list(PLUGIN_HOST.loaded):
            PLUGIN_HOST.unload(pid)
        PLUGIN_HOST.discover()
        PLUGIN_HOST.load_enabled()
        return PLUGIN_HOST.status()

    def plugin_ready(self):
        '''页面初始化完成信号（v241）：让插件跑每日首次启动任务。

        幂等；插件 on_ready 回调应自行起后台线程，立刻返回，不卡页面。'''
        if not PLUGIN_HOST:
            return {'ok': False, 'err': '插件宿主没起来'}
        try:
            n = PLUGIN_HOST.mark_ui_ready()
            return {'ok': True, 'notified': n}
        except Exception as e:      # noqa: BLE001
            return {'ok': False, 'err': str(e)[:160]}

    def plugin_call(self, name, args=None):
        '''调试口：直接调一个插件工具，不走模型。

        只在 WHALEPET_DEV=1 时可用（验收脚本要验证「插件在打包后也能跑」），
        正常启动时返回拒绝，避免被页面里的脚本滥用。
        '''

        if os.environ.get('WHALEPET_DEV') != '1':
            return {'ok': False, 'summary': '仅调试模式可用'}
        if not PLUGIN_HOST:
            return {'ok': False, 'summary': '插件宿主没起来'}
        return PLUGIN_HOST.call_tool(str(name), args or {})

    # ---------- v210：进程中心只读/控制口（设置面板与验收脚本用） ----------
    def proc_list(self):
        try:
            return self._proc.list_tasks()
        except Exception as e:  # noqa: BLE001
            return {'ok': False, 'err': str(e)[:160], 'items': []}

    def proc_log(self, task_id, lines=80):
        try:
            return self._proc.logs(task_id, lines)
        except Exception as e:  # noqa: BLE001
            return {'ok': False, 'err': str(e)[:160]}

    def proc_stop(self, task_id):
        try:
            return self._proc.stop(task_id)
        except Exception as e:  # noqa: BLE001
            return {'ok': False, 'err': str(e)[:160]}

    def bridge_reply(self, src, to, text):
        '''页面把鲸鱼娘说出口的话交回来，由对应插件按自己的协议发出去。'''

        if not PLUGIN_HOST:
            return {'ok': False, 'err': '插件宿主没起来'}
        ok = PLUGIN_HOST.reply(str(src), to, str(text or ''))
        return {'ok': bool(ok)}

    def update_probe(self, url=''):
        '''只读清单比版本，不下载包——给每天的静默检查用。

        本机到 github 的 TLS 会间歇性断流（SSLEOFError），所以同一个清单准备了两条路：
        raw.githubusercontent.com 和 jsDelivr 的镜像，谁通用谁；都不通才报错。'''

        url = (url or '').strip()
        if not url:
            return {'ok': False, 'err': '还没填更新清单地址'}
        data, via, last_err = None, '', ''
        for cand in _url_mirrors(url):
            try:
                if cand.startswith('file:'):
                    p = Path(urllib.request.url2pathname(cand[5:]))
                    data = json.loads(p.read_text(encoding='utf-8'))
                elif re.match('^[a-zA-Z]:[\\\\/]', cand):
                    data = json.loads(Path(cand).read_text(encoding='utf-8'))
                else:
                    req = urllib.request.Request(cand + ('&' if '?' in cand else '?') + 'p=%d' % int(time.time()), headers={'User-Agent': 'WhalePet/' + APP_VERSION})
                    with urllib.request.urlopen(req, timeout=15) as r:
                        data = json.loads(r.read().decode('utf-8', 'ignore'))
                via = cand
            except Exception as e:
                last_err = f'{e!r}'
                _dbg(f'[upd] probe 失败 {cand[:80]!s}: {last_err!s}')
            if data is not None:
                break      # 读到才停；这条不通就换下一条镜像（v139 修：原来第一轮无条件 break）
        if data is None:
            return {'ok': False, 'err': '清单没读到：%s' % last_err}
        ver = str(data.get('version') or '')
        if not ver:
            return {'ok': False, 'err': '清单里没有 version 字段'}
        newer = _ver_key(ver) > _ver_key(APP_VERSION)
        out = {'ok': True, 'upToDate': not newer, 'version': ver, 'newer': newer, 'notes': str(data.get('notes') or '')[:120], 'size': int(data.get('size') or 0)}
        out['src'] = 'jsdelivr' if 'jsdelivr' in via else 'raw' if 'githubusercontent' in via else 'url'
        return out

    def update_manifest(self, url=''):
        '''按更新清单检查：{"version","url","sha256"(可选)}。支持 http(s) 与本地文件。'''

        url = (url or '').strip()
        if not url:
            return {'ok': False, 'err': '还没填更新清单地址'}
        data, last_err = None, ''
        for cand in _url_mirrors(url):
            try:
                if cand.startswith('file:'):
                    p = Path(urllib.request.url2pathname(cand[5:]))
                    data = json.loads(p.read_text(encoding='utf-8'))
                elif re.match('^[a-zA-Z]:[\\\\/]', cand):
                    data = json.loads(Path(cand).read_text(encoding='utf-8'))
                else:
                    req = urllib.request.Request(cand, headers={'User-Agent': 'WhalePet/' + APP_VERSION})
                    with urllib.request.urlopen(req, timeout=20) as r:
                        data = json.loads(r.read().decode('utf-8', 'ignore'))
            except Exception as e:
                last_err = f'{e!r}'
                _dbg(f'[upd] manifest 失败 {cand[:80]!s}: {last_err!s}')
            if data is not None:
                break      # 同上：不通就试下一个镜像
        if data is None:
            return {'ok': False, 'err': '清单没读到：%s' % last_err}
        ver = str(data.get('version') or '')
        if not ver:
            return {'ok': False, 'err': '清单里没有 version 字段'}
        if _ver_key(ver) <= _ver_key(APP_VERSION):
            return {'ok': True, 'upToDate': True, 'version': ver}
        pkg_url = str(data.get('url') or '')
        if not pkg_url:
            return {'ok': False, 'err': '清单里没有 url 字段'}
        UPD_DIR.mkdir(parents=True, exist_ok=True)
        dst = UPD_DIR / 'pkg.zip'
        try:
            req = urllib.request.Request(pkg_url, headers={'User-Agent': 'WhalePet/' + APP_VERSION})
            with urllib.request.urlopen(req, timeout=120) as r:
                with open(dst, 'wb') as f:
                    shutil.copyfileobj(r, f, 262144)
        except Exception as e:
            return {'ok': False, 'err': f'下载失败：{e!r}'}
        want = str(data.get('sha256') or '').lower()
        if want:
            got = hashlib.sha256(dst.read_bytes()).hexdigest()
            if got != want:
                try:
                    dst.unlink()
                except Exception:
                    pass
                return {'ok': False, 'err': '包的 sha256 与清单不符，已删掉（可能没下全）'}
        d = _stage_pkg(dst)
        if d.get('ok'):
            self._upd_root = d['root']
            d['manifestVersion'] = ver
        _dbg(f'[upd] manifest {url!s} -> { {k: v for k, v in d.items() if k != 'root'}!r}')
        return d

    def update_last(self):
        '''上次更新的结果（更新脚本写的），读到就清掉。'''

        log = UPD_DIR / 'last_result.txt'
        try:
            if log.exists():
                s = log.read_text(encoding='utf-8-sig', errors='ignore').strip()
                log.unlink()
                return s
        except Exception:
            pass
        return ''

    def get_autostart(self):
        """js_api：读当前用户真实的自启设置（HKCU Run），不写任何东西。"""
        try:
            return {"ok": True, "on": bool(autostart_enabled())}
        except Exception as e:
            _dbg("[autostart] get fail %r" % (e,))
            return {"ok": False, "on": False, "err": str(e)}

    def set_autostart_state(self, on):
        """js_api：写自启后立刻回读校验；不一致就回滚到原值并返回 ok=False，
        让前端把开关退回原状（避免界面显示「开」而注册表其实没写进去）。"""
        want = bool(on)
        before = autostart_enabled()
        try:
            set_autostart(want)
            now = autostart_enabled()
            if now == want:
                self._refresh_tray_menu()
                return {"ok": True, "on": now}
            if now != before:
                set_autostart(before)
            _dbg("[autostart] verify failed want=%s now=%s" % (want, now))
            self._refresh_tray_menu()
            return {"ok": False, "on": autostart_enabled(), "err": "verify_failed"}
        except Exception as e:
            _dbg("[autostart] set fail %r" % (e,))
            try:
                if autostart_enabled() != before:
                    set_autostart(before)
            except Exception:
                pass
            self._refresh_tray_menu()
            return {"ok": False, "on": autostart_enabled(), "err": str(e)}

    def _refresh_tray_menu(self):
        """面板改了自启之后让托盘的勾选状态立刻跟上（托盘不可用时静默）。"""
        try:
            t = getattr(self, "_tray", None)
            if t:
                t.update_menu()
        except Exception:
            pass


def glass_state():
    """读回当前系统背板类型。

    0/1 = 无背板（我们想要的，DWM 只按像素 alpha 合成）；
    2 = Mica、3 = Acrylic、4 = Tabbed —— 这三个都是「不透明/半透明材质」，
    铺上就把逐像素透明盖住，表现为整窗变灰。
    """
    try:
        hwnd = find_hwnd()
        if not hwnd:
            return None
        v = ctypes.c_int(-1)
        hr = _dwm.DwmGetWindowAttribute(ctypes.wintypes.HWND(hwnd),
                                        DWMWA_SYSTEMBACKDROP_TYPE,
                                        ctypes.byref(v), ctypes.sizeof(v))
        return v.value if hr == 0 else None
    except Exception:
        return None

def _reassert_glass_async(win=None):
    '''尺寸/位置变化后异步补一次玻璃板（不能同步 Invoke：调用方可能就在 UI 线程）。

    节流 1 秒：拖动边缘时尺寸每秒变几十次，没必要每次都重设 DWM。
    '''

    now = time.time()
    if now - _glass_ts[0] < 1.0:
        return
    _glass_ts[0] = now
    def _run():
        try:
            w = win or _WINDOW
            if w is not None:
                fix_form_transparency(w)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()

_glass_ts = [0.0]
_SINGLE_MUTEX = None

def single_instance_guard():
    """同名_mutex_ 已存在说明还有一只鱼在跑：唤起旧窗、本进程退出。

    没有这把锁时二次启动会出第二只鱼（端口回退让两份实例各自开服）。
    """
    global _SINGLE_MUTEX
    try:
        k = ctypes.windll.kernel32
        k.CreateMutexW.restype = ctypes.wintypes.HANDLE
        k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.wintypes.BOOL, ctypes.wintypes.LPCWSTR]
        _SINGLE_MUTEX = k.CreateMutexW(None, False, os.environ.get('WHALEPET_MUTEX', 'Global\\WhalePet_Single'))
        if k.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            h = find_hwnd()
            if h:
                _u32.SetForegroundWindow(h)
            _dbg("second instance -> focus existing, exit")
            return False
    except Exception as e:
        _dbg("mutex guard failed: %r" % (e,))
    return True

def watch_process_failed(win):
    '''WebView2 渲染/GPU 进程崩溃后宿主必须自己恢复（官方要求）。

不订阅的话崩溃后就是白屏错误页，只能重启。这里：
  BrowserProcessExited / RenderProcessExited → 立即 Reload；
  RenderProcessUnresponsive → 连续 3 次才 Reload（事件会每几秒重复发）；
  FrameRenderProcessExited → 忽略（本页没有子框架）。
Reload 之后补一次玻璃板，避免恢复出来的窗口带灰底。
'''

    try:
        from System import Func, Type
        holder = {'ok': False}
        def _apply():
            try:
                core = win.native.browser.webview.CoreWebView2
                if core is None:
                    return
                state = {'unresponsive': 0}
                def _on_failed(sender, args):
                    try:
                        if _QUITTING:
                            return          # 退出时 WebView2 进程正常收尾，别当成崩溃去 Reload
                        kind = int(args.ProcessFailedKind)
                        _dbg('webview process failed kind=%s' % kind)
                        if kind in (0, 1):
                            state['unresponsive'] = 0
                            core.Reload()
                            _reassert_glass_async(win)
                            return
                        if kind == 2:
                            state['unresponsive'] += 1
                            if state['unresponsive'] >= 3:
                                state['unresponsive'] = 0
                                core.Reload()
                                _reassert_glass_async(win)
                                return
                            return
                        state['unresponsive'] = 0
                        return
                    except Exception as e:
                        _dbg(f'processfailed handler: {e!r}')

                core.ProcessFailed += _on_failed
                holder['ok'] = True
                _dbg('processfailed watcher installed')
                return
            except Exception as e:
                _dbg(f'processfailed watcher inner: {e!r}')

        if win.native.InvokeRequired:
            win.native.Invoke(Func[Type](_apply))
        else:
            _apply()
        return holder['ok']
    except Exception as e:
        _dbg(f'processfailed watcher failed: {e!r}')
        return False

def set_mem_level_async(low):
    '''空闲时把 WebView2 内存目标调 Low（丢缓存/换页），交互恢复 Normal。

    CoreWebView2 的成员必须在 UI 线程调，所以投递过去；只在档位切换时调一次。
    不用 TrySuspend：它要求 IsVisible=false，与常驻桌宠冲突（官方文档）。
    '''

    def _run():
        try:
            from System import Action
            w = _WINDOW
            if w is None:
                return
            def _apply():
                try:
                    from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as L
                    core = w.native.browser.webview.CoreWebView2
                    core.MemoryUsageTargetLevel = L.Low if low else L.Normal
                    _dbg('mem level -> %s' % ('Low' if low else 'Normal'))
                    return
                except Exception as e:
                    _dbg(f'mem level failed: {e!r}')

            if w.native.InvokeRequired:
                w.native.Invoke(Action(_apply))
                return
            _apply()
            return
        except Exception:
            return

    threading.Thread(target=_run, daemon=True).start()

def fix_form_transparency(win):
    '''逐像素透明（黑底 + DWM 玻璃板）。

参考 zeekk0/OpenAmika 的 pet.py（同为 pywebview + Live2D 桌宠）：
pywebview 的 transparent=True 只把 WebView2 自己的底设成透明，
宿主 WinForms 窗体仍然是不透明的一块；而且 6.2.1 在暗色主题下会
主动给窗口加 Mica（DwmSetWindowAttribute 38=2），那就是我们看到的
#202020 深色底。

可行组合（缺一不可）：
  1) 窗体 BackColor 涂黑 —— 黑是「全透明」的 alpha；
  2) DwmSetWindowAttribute(38=DWMSBT_NONE) 关掉 Mica；
  3) DwmExtendFrameIntoClientArea(margin 全 -1) 把 DWM 边框扩满客户区，
     由 DWM 按像素 alpha 合成 —— 这才是真正的逐像素透明。
不要用 TransparencyKey / WS_EX_LAYERED / --disable-gpu：三者都会让
逐像素合成失效（颜色键在 WebView2 子窗口上根本不生效）。

还要堵住 pywebview 自己的「主题回调」：6.2.1 winforms.py 在窗体构造时
订阅了 SystemEvents.UserPreferenceChanged，每次系统偏好变化都调
update_title_bar_theme() —— 暗色主题写 DwmSetWindowAttribute(38, 2)
（Mica = 不透明材质），正好把我们设的 38=1(NONE) 覆盖掉，整窗变灰。
on_system_theme_changed 里是 `self.update_title_bar_theme()` 动态查找，
所以遮掉实例属性就能把这次「篡改」变成一次自愈。
'''

    try:
        from System import Func, Type
        from System.Drawing import Color
        def _apply():
            f = win.native
            f.BackColor = Color.Black
            try:
                hwnd = ctypes.wintypes.HWND(f.Handle.ToInt64())
            except Exception:
                hwnd = ctypes.wintypes.HWND(int(f.Handle))
            val = ctypes.c_int(DWMSBT_NONE)
            try:
                _dwm.DwmSetWindowAttribute(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, ctypes.byref(val), ctypes.sizeof(val))
            except Exception as e:
                _dbg(f'  mica off failed: {e!r}')
            m = _MARGINS(-1, -1, -1, -1)
            hr = _dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(m))
            _dbg(f'see_through hwnd={hwnd.value!s} hr={hr!s}')
            try:
                if not getattr(f, '_whale_theme_shim', False):
                    f.update_title_bar_theme = lambda *a, **k: fix_form_transparency(win)
                    f._whale_theme_shim = True
                    _dbg('theme shim installed')
            except Exception as e:
                _dbg(f'  theme shim failed: {e!r}')
                try:
                    from Microsoft.Win32 import SystemEvents
                    SystemEvents.UserPreferenceChanged -= f.on_system_theme_changed
                    _dbg('  theme event unsubscribed instead')
                except Exception as e2:
                    _dbg(f'  theme unsubscribe failed: {e2!r}')
            try:
                if getattr(f, 'browser', None) is not None:
                    f.browser.webview.DefaultBackgroundColor = Color.Transparent
            except Exception:
                pass
            f.Invalidate(True)

        if win.native.InvokeRequired:
            win.native.Invoke(Func[Type](_apply))
        else:
            _apply()
        _dbg('transparency: dwm glass applied')
        return
    except Exception as e:
        _dbg(f'transparency failed: {e!r}')

def follow_loop(app_api):
    '''视线跟随 + 置顶自愈。

    - 每 120ms 把「光标相对窗口中心的方向」推给页面（-1~1），角色视线跟着鼠标走；
    - 每 5s 重刷一次置顶：窗口最小化/恢复后 TopMost 会丢（实测）。
    '''

    user32 = ctypes.windll.user32
    class POINT(ctypes.Structure):
        _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]

    last = (9.9, 9.9)
    last_top = 0.0
    last_clamp = 0.0
    last_mode = 0.0
    last_glass = 0.0
    last_wh = (0, 0)
    bad_size_since = 0.0
    poll = 0.12
    last_pt = None
    last_gaze_push = time.time()
    mem_low = False
    mem_idle_s = float(os.environ.get('WHALEPET_MEM_IDLE', '300'))
    while True:
        time.sleep(poll)
        try:
            hwnd = find_hwnd()
            if not hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                poll = 0.3
                continue
            r = ctypes.wintypes.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            pt = POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            moved = last_pt is None or abs(pt.x - last_pt[0]) + abs(pt.y - last_pt[1]) > 1
            last_pt = pt.x, pt.y
            dragging = bool(user32.GetAsyncKeyState(1) & 32768)
            poll = 0.12 if moved or dragging else 0.3
            cx, cy = (r.left + r.right) / 2.0, (r.top + r.bottom) / 2.0
            gx = max(-1.0, min(1.0, (pt.x - cx) / max(1.0, (r.right - r.left) / 2.0)))
            gy = max(-1.0, min(1.0, (pt.y - cy) / max(1.0, (r.bottom - r.top) / 2.0)))
            now = time.time()
            if not abs(gx - last[0]) > 0.25:
                if abs(gy - last[1]) > 0.25 or dragging and now - last_gaze_push > 0.8:
                    _eval_async(app_api._window, 'window.__gaze && window.__gaze(%.3f, %.3f)' % (gx, gy), drop_if_busy=True)
                    last = gx, gy
                    last_gaze_push = now
            if now - last_mode > 2:
                last_mode = now
                try:
                    want_mini = bool(load_state().get('collapsed'))
                    actual_mini = r.right - r.left <= int(MINI_W * (app_api.ratio or 1)) + 12
                    if want_mini != actual_mini:
                        _dbg(f'mode mismatch: state={want_mini!s} window={actual_mini!s} -> sync page')
                        _eval_async(app_api._window, 'window.__forceMode && window.__forceMode(%s)' % ('true' if want_mini else 'false'))
                except Exception as e:
                    _dbg(f'mode sync failed: {e!r}')
            ratio = app_api.ratio or 1.0
            wpx, hpx = r.right - r.left, r.bottom - r.top
            want_mini_now = bool(load_state().get('collapsed'))
            floor_w = int((MINI_W if want_mini_now else MIN_FULL_W) * ratio)
            floor_h = int((MINI_H if want_mini_now else MIN_FULL_H) * ratio)
            recent_mode_toggle = now - float(getattr(app_api, '_last_mode_request', 0.0) or 0.0) < 5.0
            if not dragging and (wpx < floor_w or hpx < floor_h):
                if is_topmost(hwnd) and user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TRANSPARENT:
                    set_clickthrough(hwnd, False)
                if not bad_size_since:
                    bad_size_since = now
                else:
                    # 正常拖拽/布局异常仍观察 2 秒；刚点“展开面板”时快速补正，避免先小后大。
                    grace = 0.45 if recent_mode_toggle else 2.0
                    if now - bad_size_since > grace:
                        try:
                            state_now = load_state()
                            if want_mini_now:
                                fix_w, fix_h = MINI_W, MINI_H
                            else:
                                fix_w = max(MIN_FULL_W, int(state_now.get('wcss') or FULL_W))
                                fix_h = max(MIN_FULL_H, int(state_now.get('hcss') or FULL_H))
                        except Exception:
                            fix_w, fix_h = (MINI_W, MINI_H) if want_mini_now else (FULL_W, FULL_H)
                        _dbg(f'bad size {wpx!s}x{hpx!s} (floor {floor_w!s}x{floor_h!s}) -> restore {fix_w}x{fix_h}')
                        app_api.fit_window(fix_w, fix_h)
                        app_api._last_mode_apply = now
                        bad_size_since = 0.0
            else:
                bad_size_since = 0.0
            if now - last_clamp > 2 and not dragging:
                last_clamp = now
                clamp_to_screen()
            if now - last_glass > 2 and not os.environ.get('WHALEPET_OPAQUE'):
                last_glass = now
                bs = glass_state()
                if bs is not None and bs != DWMSBT_NONE:
                    _dbg(f'backdrop drift {bs!s} -> {DWMSBT_NONE!s}, re-apply glass')
                    try:
                        fix_form_transparency(app_api._window)
                    except Exception as e:
                        _dbg(f'glass re-apply failed: {e!r}')
            wh = r.right - r.left, r.bottom - r.top
            size_changed = wh != last_wh
            if size_changed:
                if last_wh[0]:
                    _dbg('window size %sx%s -> %sx%s, re-apply glass' % (last_wh + wh))
                    _reassert_glass_async(app_api._window)
                last_wh = wh
            active = dragging or now - last_gaze_push < 3 or size_changed
            if mem_low and active:
                mem_low = False
                set_mem_level_async(False)
            elif not mem_low and not active and now - last_gaze_push > mem_idle_s:
                mem_low = True
                set_mem_level_async(True)
            if now - last_top > 2:
                last_top = now
                want = bool(getattr(app_api, 'top', True))
                if bool(is_topmost(hwnd)) != want:
                    apply_topmost(want, hwnd)
        except Exception:
            pass

AUTOSTART_RUN_KEY = 'WhalePet'

def _run_cmd():
    """开机自启要执行的命令：打包后是 exe 本身，源码态是 python + main.py。"""
    if getattr(sys, "frozen", False):
        return '"%s"' % sys.executable
    return '"%s" "%s"' % (sys.executable, os.path.abspath(__file__))

def autostart_enabled():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run",
                            0, winreg.KEY_READ) as k:
            winreg.QueryValueEx(k, AUTOSTART_RUN_KEY)
        return True
    except Exception:
        return False

def set_autostart(on):
    """只写 HKCU Run，不需要管理员；默认关闭，由托盘菜单 / 面板开关显式开启。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run",
                            0, winreg.KEY_WRITE) as k:
            if on:
                winreg.SetValueEx(k, AUTOSTART_RUN_KEY, 0, winreg.REG_SZ, _run_cmd())
            else:
                try:
                    winreg.DeleteValue(k, AUTOSTART_RUN_KEY)
                except FileNotFoundError:
                    pass
        _dbg("[autostart] %s" % ("on" if on else "off"))
        return True
    except Exception as e:
        _dbg("[autostart] fail %s" % (e,))
        return False

def run_tray(app_api, win):
    try:
        import pystray
        from PIL import Image
    except Exception:
        return
    def show(icon, item):
        try:
            win.show()
            win.restore()
        except Exception:
            pass

    def toggle(icon, item):
        app_api.toggle_top()

    def open_messages(icon, item):
        """点未读菜单：打开独立聊天窗（v198）。"""
        try:
            app_api.open_chat()
        except Exception as e:
            _dbg("[tray] open_messages fail %s" % (e,))

    def quick_note(icon, item):
        """托盘进随手记：先把窗口叫出来（收起状态要先展开，不然面板是 display:none，
        跳了页也看不见），再让前端跳页聚焦输入框。"""
        try:
            if bool(load_state().get("collapsed")):
                app_api.set_mode("full")
            win.show()
            win.restore()
            win.evaluate_js("window.__quickNote && window.__quickNote()")
        except Exception as e:
            _dbg("[tray] quick_note fail %s" % (e,))

    def quit_(icon, item):
        icon.stop()
        app_api.quit()

    def toggle_autostart(icon, item):
        set_autostart(not autostart_enabled())

    image = None
    try:
        image = Image.open(ICON)
    except Exception:
        image = Image.new('RGBA', (64, 64), (92, 159, 191, 255))
    menu = pystray.Menu(
        pystray.MenuItem('显示', show, default=True),
        pystray.MenuItem(lambda item: app_api._tray_unread_label(), open_messages),
        pystray.MenuItem('随手记', quick_note),
        pystray.MenuItem('切换置顶', toggle),
        pystray.MenuItem('开机自启', toggle_autostart, checked=(lambda item: autostart_enabled())),
        pystray.MenuItem('退出', quit_))
    app_api._tray = pystray.Icon('whalepet', image, TITLE, menu)
    app_api._tray.run()

def main():
    global SCALE, PLUGIN_HOST, _WINDOW
    _dbg('=== main start ===')
    if not single_instance_guard():
        return
    _dbg('schedule importer available=%s' % bool(schedule_import))
    if not os.environ.get('WHALEPET_NO_DPI'):
        init_dpi()
    else:
        SCALE = get_dpi_scale()
    _dbg('init_dpi SCALE=%s' % SCALE)
    st = load_state()
    _dbg(f'state={st!r}')
    app_api = Api()
    if PluginHost:
        try:
            PLUGIN_HOST = PluginHost([_app_dir() / 'plugins', BASE / 'plugins'], _app_dir() / 'plugins.json', pet_eval=(lambda js: _eval_async(_WINDOW, js)), log=_dbg, vision=app_api.vision)
            PLUGIN_HOST.seed(BASE / 'plugins')
            PLUGIN_HOST.discover()
            PLUGIN_HOST.apply_defaults()
            PLUGIN_HOST.load_enabled()
            _dbg('[plugins] 发现 %d 个，启用 %d 个' % (len(PLUGIN_HOST.meta), len(PLUGIN_HOST.loaded)))
        except Exception as e:
            _dbg(f'[plugins] 宿主初始化失败 {e!r}')
            PLUGIN_HOST = None
    if app_api._dsvc is not None:
        try:
            app_api._study_hub = study_hub.StudyHub(app_api._dsvc, _app_dir())
            _dbg('[study] 学习平台 API / MCP 已挂载')
        except Exception as e:
            _dbg('[study] 学习平台接口初始化失败 %r' % (e,))
    port = static_server.start_local_server(BASE, logger=_dbg,
        api_handler=(getattr(app_api, '_study_hub', None).handle
                     if getattr(app_api, '_study_hub', None) is not None else None))
    app_api._port = port
    _dbg('http server on 127.0.0.1:%d  BASE=%s' % (port, BASE))
    mini0 = bool(st.get('collapsed'))
    if mini0:
        w0, h0 = MINI_W, MINI_H
    else:
        w0 = st.get('wcss') or FULL_W
        h0 = st.get('hcss') or FULL_H
    app_api.cw, app_api.ch = px(w0), px(h0)
    x0 = int(int(st.get('x', px(1180))) / SCALE)
    y0 = int(int(st.get('y', px(220))) / SCALE)
    _dbg(f'create_window: logical {w0!s}x{h0!s} @ {x0!s},{y0!s}')
    win = webview.create_window(TITLE, url='http://127.0.0.1:%d/index.html?v=%d' % (port, int(time.time())), js_api=app_api, width=w0, height=h0, x=x0, y=y0, frameless=True, easy_drag=False, transparent=True, shadow=False, background_color='#000000', on_top=True, resizable=True, min_size=(MINI_W, MINI_H))
    app_api._window = win
    _WINDOW = win
    app_api._state = st
    try:
        app_api._bridge_port = start_whu_bridge(app_api, logger=_dbg)
    except Exception as e:
        _dbg(f'[whu] bridge start fail {e!r}')
        app_api._bridge_port = 0
    def on_closed():
        st2 = load_state()
        st2.update({"x": app_api.px, "y": app_api.py})
        save_state(st2)
        app_api.quit(from_closed=True)

    win.events.closed += on_closed
    if not os.environ.get('WHALEPET_NO_TRAY'):
        threading.Thread(target=run_tray, args=(app_api, win), daemon=True).start()
    else:
        _dbg('tray disabled by env')
    def on_start():
        '''窗口建好后：把位置钳进屏幕内 + 置顶。

        实测（pywebview 6.2.1 winforms.py L209/L217）：create_window 的
        x/y/width/height 是逻辑像素，内部会 ×GetDpiForWindow()/96，
        所以创建时必须传逻辑值（上面 main() 已处理）。
        这里只兜底：GetWindowRect 拿到的是物理像素，若上次存的位置
        加宽度超出屏幕右边界（多屏/改缩放后很常见），就拉回屏幕内。
        '''

        _dbg('on_start: enter')
        for _ in range(40):
            time.sleep(0.25)
            hwnd = find_hwnd()
            if hwnd:
                break
        else:
            _dbg('on_start: window never appeared')
            return
        r = ctypes.wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        _dbg(f'on_start: hwnd={hwnd!s} size={w!s}x{h!s} pos={r.left!s},{r.top!s}')
        scr_w = ctypes.windll.user32.GetSystemMetrics(0)
        scr_h = ctypes.windll.user32.GetSystemMetrics(1)
        _dbg(f'on_start: screen={scr_w!s}x{scr_h!s}')
        tw = app_api.cw or w
        th = app_api.ch or h
        x, y = app_api.px, app_api.py
        if os.environ.get('WHALEPET_OFFSCREEN'):
            x, y = -(tw + 60), 60
            _dbg(f'on_start: offscreen {x!s},{y!s}')
        else:
            x = max(0, min(x, scr_w - tw))
            y = max(0, min(y, scr_h - th))
        app_api.px, app_api.py = x, y
        _dbg(f'on_start: clamped to {x!s},{y!s} target={tw!s}x{th!s}')
        if not os.environ.get('WHALEPET_NO_FIT'):
            set_rect(w=tw, h=th, x=x, y=y)
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
            w2, h2 = r.right - r.left, r.bottom - r.top
            if os.environ.get('WHALEPET_OFFSCREEN'):
                _dbg('on_start: recheck skipped (offscreen)')
            else:
                x2 = max(0, min(app_api.px, scr_w - w2))
                y2 = max(0, min(app_api.py, scr_h - h2))
                if (w2, h2, x2, y2) != (tw, th, x, y):
                    _dbg(f'on_start: recheck {w2!s}x{h2!s} @ {x2!s},{y2!s}')
                    app_api.px, app_api.py = x2, y2
                    set_rect(w=tw, h=th, x=x2, y=y2)
        if not (os.environ.get('WHALEPET_OPAQUE') or os.environ.get('WHALEPET_NO_FORMTRANS')):
            for attempt in range(30):
                try:
                    import System
                    if getattr(win, 'native', None) is not None:
                        break
                except Exception:
                    pass
                time.sleep(0.15)
            else:
                _dbg('WinForms native/System not ready after 4.5s')
            fix_form_transparency(win)
        else:
            _dbg('opaque mode: skin 用页面自己的背景')
        time.sleep(0.3)
        if not os.environ.get('WHALEPET_NO_TOP'):
            apply_topmost(bool(getattr(app_api, 'top', True)))
        time.sleep(1.2)
        clamp_to_screen()
        if os.environ.get('WHALEPET_TRANSPARENT', '1') != '0':
            try:
                fix_form_transparency(win)
            except Exception as e:
                _dbg(f'transparency retry failed: {e!r}')
        time.sleep(1.0)
        for _ in range(20):
            if watch_process_failed(win):
                break
            time.sleep(0.3)
        _eval_async(win, 'window.__calState && window.__calState()')
        _dbg('on_start: done')

    threading.Thread(target=on_start, daemon=True).start()
    app_api._start_focus_watch()
    if not os.environ.get('WHALEPET_NO_CT'):
        threading.Thread(target=clickthrough_loop, args=(app_api,), daemon=True).start()
    else:
        _dbg('clickthrough disabled by env')
    threading.Thread(target=fullscreen_watch_loop, daemon=True).start()
    threading.Thread(target=follow_loop, args=(app_api,), daemon=True).start()
    webview.start(debug=False, gui='edgechromium', private_mode=False, storage_path=str(WV2_PROFILE))

if __name__ == '__main__':
    if '--study' in sys.argv:
        import study_platform
        study_platform.main()
    else:
        main()

