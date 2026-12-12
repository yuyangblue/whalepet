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

import ctypes
import ctypes.wintypes
import datetime
import hashlib
import html.parser
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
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
    from plugins import PluginHost
except Exception:
    PluginHost = None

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
GOAL_FILE = _app_dir() / 'goals.json'
FILE_CFG = _app_dir() / 'files.json'
PENDING = {}
APPROVE_TTL = 900

def files_cfg():
    d = {'roots': [], 'vault': '', 'searx': 'http://127.0.0.1:8080', 'autoApprove': False}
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
    d['searx'] = str(d.get('searx') or 'http://127.0.0.1:8080').strip()
    d['vault'] = str(d.get('vault') or '').strip()
    return d

def save_files_cfg(patch):
    d = files_cfg()
    if isinstance(patch, dict):
        for k in ('roots', 'vault', 'searx', 'autoApprove'):
            if k in patch:
                d[k] = patch[k]
    try:
        FILE_CFG.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE_CFG.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding='utf-8')
        os.replace(tmp, FILE_CFG)
        return {'ok': True, 'cfg': d, 'path': str(FILE_CFG)}
    except Exception as e:
        return {'ok': False, 'err': str(e)[:150], 'cfg': d}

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

APP_VERSION = 'v165'
_QUITTING = False       # 正在退出：WebView2 的 ProcessFailed 回调要安静，别再去 Reload
AGENT_MAX_STEPS = 8
PLUGIN_HOST = None
AGENT_TOOLS = [{'type': 'function', 'function': {'name': 'todo_add', 'description': '新增一条待办。用户说「记一下/别忘了/帮我记」时用。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '待办内容，保留用户原话里的关键信息'}, 'date': {'type': 'string', 'description': '日期 YYYY-MM-DD；用户说今天/明天要换算好，没提到就不填'}, 'at': {'type': 'string', 'description': '要几点响就填 HH:MM（配 date），不需要到点提醒就不填'}}, 'required': ['text']}}}, {'type': 'function', 'function': {'name': 'todo_list', 'description': '查看待办。用户问「我还有什么事/今天要做什么」时用。', 'parameters': {'type': 'object', 'properties': {'scope': {'type': 'string', 'enum': ['today', 'undone', 'all'], 'description': 'today 只看今天，undone 看所有没做完的，all 看全部'}}}}}, {'type': 'function', 'function': {'name': 'todo_done', 'description': '把某条待办标记完成。用户说「做完了/搞定/划掉」时用，按关键词匹配。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string', 'description': '待办里的关键词，能定位到唯一一条'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'todo_delete', 'description': '删掉某条待办。只有用户明确说「删掉/不用了」才用，别自己删。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'due_add', 'description': '加一个倒数日（考试、ddl、生日这种）。', 'parameters': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'date': {'type': 'string', 'description': 'YYYY-MM-DD'}}, 'required': ['name', 'date']}}}, {'type': 'function', 'function': {'name': 'day_brief', 'description': '汇总今天：待办、倒数日、课表、打卡完成情况。用户问今天安排时先调这个。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'checkin_list', 'description': '看有哪些打卡任务、今天打卡了没有。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'checkin_mark', 'description': '给某个打卡任务打今天的卡。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string', 'description': '打卡任务名里的关键词'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'focus_start', 'description': '开始一轮专注（番茄钟）。用户说「开始专注/我要学 25 分钟/先一起写实验」时用；能对上待办就把任务名填进 task。', 'parameters': {'type': 'object', 'properties': {'minutes': {'type': 'number', 'description': '分钟数，默认 25'}, 'task': {'type': 'string', 'description': '要一起做的那条待办名（用户原话里的关键部分）'}}}}}, {'type': 'function', 'function': {'name': 'pet_state', 'description': '看它自己的状态：心情、好感、用户是否在电脑前、当前专注是否在跑。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'schedule_add', 'description': '加一条定时规则（到点它自己去做这件事）。用户说「每天/每周几点提醒我/帮我看看」时用。daily 只填 time；weekly 填 days+time；once 填 date+time；interval 填 every 分钟。', 'parameters': {'type': 'object', 'properties': {'title': {'type': 'string', 'description': '规则名字，短一点，比如「晚上复盘」'}, 'kind': {'type': 'string', 'enum': ['daily', 'weekly', 'once', 'interval']}, 'time': {'type': 'string', 'description': 'HH:MM，24 小时制'}, 'date': {'type': 'string', 'description': 'kind=once 时的日期 YYYY-MM-DD'}, 'days': {'type': 'array', 'items': {'type': 'integer'}, 'description': 'kind=weekly 时用，1=周一 … 7=周日'}, 'every': {'type': 'integer', 'description': 'kind=interval 时的分钟间隔，最少 15'}, 'prompt': {'type': 'string', 'description': '到点要它做什么，一句话写清楚'}}, 'required': ['title', 'kind']}}}, {'type': 'function', 'function': {'name': 'schedule_list', 'description': '看现在有哪些定时规则。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'schedule_delete', 'description': '删掉一条定时规则，按名字关键词匹配。只有用户明确说「别提醒了/删掉」才用。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'memory_add', 'description': '把关于用户的一条长期事实写进记忆文件（memory.md）。只在用户讲了值得长期记住的事时用：习惯、偏好、身份、正在做的项目、明确要求你记住的事。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '一句话，写成陈述句，比如「周三下午有组会」'}}, 'required': ['text']}}}, {'type': 'function', 'function': {'name': 'memory_list', 'description': '看记忆文件里现在写了什么。回答涉及用户过往偏好时先查。', 'parameters': {'type': 'object', 'properties': {}}}}, {'type': 'function', 'function': {'name': 'goal_add', 'description': '记一个用户想达成的目标（长期一点的，比如「十二月把大英赛真题刷完」）。', 'parameters': {'type': 'object', 'properties': {'title': {'type': 'string'}, 'why': {'type': 'string', 'description': '为什么要做，用户原话里的动机'}, 'steps': {'type': 'array', 'items': {'type': 'string'}, 'description': '能拆出来的第一步、第二步'}}, 'required': ['title']}}}, {'type': 'function', 'function': {'name': 'goal_list', 'description': '看现在有哪些目标、各自进展到哪。', 'parameters': {'type': 'object', 'properties': {'status': {'type': 'string', 'enum': ['active', 'done', 'all']}}}}}, {'type': 'function', 'function': {'name': 'goal_update', 'description': '更新一个目标：标记某一步做完了、加一步、或者整条标成完成/暂停。按标题关键词匹配。', 'parameters': {'type': 'object', 'properties': {'keyword': {'type': 'string'}, 'status': {'type': 'string', 'enum': ['active', 'done', 'paused']}, 'done_step': {'type': 'string', 'description': '把哪一步划掉，给步骤关键词'}, 'add_step': {'type': 'string', 'description': '再加一步'}}, 'required': ['keyword']}}}, {'type': 'function', 'function': {'name': 'web_search', 'description': '上网搜（走本机自建的 SearXNG）。讲最新的、不确定的、要查资料的才用；自己的知识够就别搜。', 'parameters': {'type': 'object', 'properties': {'query': {'type': 'string'}, 'n': {'type': 'integer', 'description': '要几条，默认 5，最多 8'}}, 'required': ['query']}}}, {'type': 'function', 'function': {'name': 'file_read', 'description': '读白名单目录里的文本文件（txt/md/py/json 这种）。', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string', 'description': '绝对路径，或相对笔记库的路径'}}, 'required': ['path']}}}, {'type': 'function', 'function': {'name': 'dir_list', 'description': '看白名单目录里有哪文件。', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}}, 'required': ['path']}}}, {'type': 'function', 'function': {'name': 'file_write', 'description': '写一个文本文件（会覆盖）。只有用户明确让你写才调；执行前主人要点头。', 'parameters': {'type': 'object', 'properties': {'path': {'type': 'string'}, 'text': {'type': 'string'}}, 'required': ['path', 'text']}}}, {'type': 'function', 'function': {'name': 'note_append', 'description': '往 Obsidian 笔记库的收件箱里追加一条笔记（不覆盖原文件，先要主人点头）。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '要记的内容，markdown'}, 'title': {'type': 'string', 'description': '标题日期之外的短名，可空'}}, 'required': ['text']}}}, {'type': 'function', 'function': {'name': 'focus_recall', 'description': '把用户刚说的「这轮学会了什么」写进最近一轮专注的回顾。只有用户明确讲学到了/想记下这轮收获时才用。', 'parameters': {'type': 'object', 'properties': {'text': {'type': 'string', 'description': '用户原话里的收获，一两句'}}, 'required': ['text']}}}]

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
    {'type': 'function', 'function': {
        'name': 'inbox_read',
        'description': '看信箱里还没处理的 QQ 等外部消息（带 id、来源、时间、连发条数）。',
        'parameters': {'type': 'object', 'properties': {}}}},
    {'type': 'function', 'function': {
        'name': 'inbox_ack',
        'description': ('把判断过的消息从信箱里收起来，避免同一条反复判断。'
                        '处理完必须调，不 ack 会一直在信箱里。'),
        'parameters': {'type': 'object', 'properties': {
            'ids': {'type': 'array', 'items': {'type': 'string'},
                    'description': 'inbox_read 或值班清单里给出的 id'},
        }, 'required': ['ids']}}},
]

# v136：性格可调。用户说「以后叫我老板 / 别撒娇了 / 说话正经点」时，她调这个改自己的人设。
# 只改称呼、语气、撒娇程度、自定义设定这四项；身份和【情绪】标签格式仍写死（表情联动靠它）。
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
]

# v153：错题本——记一道、看今天该过哪几道、过一遍往后排
AGENT_TOOLS += [
    {'type': 'function', 'function': {
        'name': 'mistake_add',
        'description': ('把一道错题记进错题本。用户说「这题我又错了」「记下来」时用；'
                        '之后按 1/3/7/15/30 天自动排复习。'),
        'parameters': {'type': 'object', 'properties': {
            'subject': {'type': 'string', 'description': '科目，比如 离散数学 / 线代'},
            'text': {'type': 'string', 'description': '哪道题、错在哪，一句话说清'},
            'why': {'type': 'string', 'description': '错因（可选），比如 同余关系方向搞反'}},
            'required': ['text']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_list',
        'description': ('看错题本：一共几道、今天该过几道、记住几道。用户问「错题本里有什么」'
                        '「今天该复习什么」时用；due=true 只看今天该过的。'),
        'parameters': {'type': 'object', 'properties': {
            'due': {'type': 'boolean', 'description': '只要今天该过的'},
            'subject': {'type': 'string', 'description': '按科目筛，可空'}}}}},
    {'type': 'function', 'function': {
        'name': 'mistake_review',
        'description': ('用户过完一道错题就调这个，推进到下一档间隔；翻满五遍自动归到「记住了」。'
                        'id 从 mistake_list 里拿。'),
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '错题 id'}}, 'required': ['id']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_delete',
        'description': '把一道错题从错题本里删掉（记错了、题不考了）。',
        'parameters': {'type': 'object', 'properties': {
            'id': {'type': 'string', 'description': '错题 id'}}, 'required': ['id']}}},
    {'type': 'function', 'function': {
        'name': 'mistake_quiz',
        'description': ('按科目从错题本抽几道出来做小测（默认 3 道，最多 8）。抽到手后一道一道问用户，'
                        '别一次把答案倒出来；答完一道用 mistake_review 记。'),
        'parameters': {'type': 'object', 'properties': {
            'subject': {'type': 'string', 'description': '科目，比如 离散数学；不填就全体'},
            'count': {'type': 'integer', 'description': '抽几道，默认 3'}}}}},
]

UPD_DIR = _app_dir() / 'update'
UPD_STAGE = UPD_DIR / 'staging'

def _install_dir() -> Path:
    '''程序目录（exe 所在）；源码运行时是 main.py 所在目录。'''

    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent

def _ver_key(v):
    '''把 v108 / 108 / 1.2.3 统一成可比较的元组。'''

    nums = re.findall('\\d+', str(v or ''))
    if nums:
        return tuple((int(x) for x in nums[:3]))
    return (0,)

def _url_mirrors(url: str) -> list:
    '''同一个清单的两条路：raw.githubusercontent.com ↔ jsDelivr 镜像。

    本机到 GitHub 的 TLS 偶发 SSLEOFError（下载和 API 都会中招），
    每天静默查版本不能因为一条路断了就永远查不到，所以两边互相兜。
    本地文件、自定义地址原样返回。'''

    u = str(url or '').strip()
    cands = [u]
    try:
        m = re.match('https?://raw\\.githubusercontent\\.com/([^/]+)/([^/]+)/([^/]+)/(.+)', u)
        if m:
            cands.append(f'https://cdn.jsdelivr.net/gh/{m.group(1)!s}/{m.group(2)!s}@{m.group(3)!s}/{m.group(4)!s}')
        m2 = re.match('https?://cdn\\.jsdelivr\\.net/gh/([^/]+)/([^/@]+)@([^/]+)/(.+)', u)
        if m2:
            cands.append(f'https://raw.githubusercontent.com/{m2.group(1)!s}/{m2.group(2)!s}/{m2.group(3)!s}/{m2.group(4)!s}')
    except Exception:
        pass
    return [c for c in dict.fromkeys(cands) if c]

def _read_pkg_version(root: Path) -> str:
    for p in root / 'version.json', root / '_internal' / 'version.json':
        try:
            if p.exists():
                return str(json.loads(p.read_text(encoding='utf-8')).get('version') or '')
        except Exception:
            continue
    return ''

def _pkg_root(root: Path):
    '''zip 里有时多套一层文件夹，这里找出真正带 exe 的那层。'''

    if (root / '鲸鱼娘.exe').exists():
        return root
    try:
        for p in root.iterdir():
            if not p.is_dir():
                continue
            if not (p / '鲸鱼娘.exe').exists():
                continue
            return p
        return
    except Exception:
        return

def _stage_pkg(zip_path: Path):
    '''解压更新包到 staging 并校验，返回给前端的描述。'''

    try:
        if not zip_path or not zip_path.exists():
            return {'ok': False, 'err': '找不到这个更新包'}
        if zip_path.stat().st_size < 1048576:
            return {'ok': False, 'err': '包只有 %d KB，不像完整安装包（应该十几 MB）' % max(1, zip_path.stat().st_size // 1024)}
        shutil.rmtree(UPD_STAGE, ignore_errors=True)
        UPD_STAGE.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(str(zip_path)) as z:
            for n in z.namelist():
                if n.startswith('/') or '..' in Path(n).parts:
                    return {'ok': False, 'err': '包里有可疑路径，已拒绝'}
            z.extractall(str(UPD_STAGE))
        root = _pkg_root(UPD_STAGE)
        if root is None:
            return {'ok': False, 'err': '包里没找到「鲸鱼娘.exe」，确认选的是便携版 zip'}
        if not (root / '_internal').exists():
            return {'ok': False, 'err': '包不完整（缺 _internal 目录），重新下一次'}
        files = [f for f in root.rglob('*') if f.is_file()]
        return {'ok': True, 'version': _read_pkg_version(root) or '未知版本', 'size': sum(f.stat().st_size for f in files), 'count': len(files), 'root': str(root)}
    except zipfile.BadZipFile:
        return {'ok': False, 'err': '这不是一个有效的 zip'}
    except Exception as e:
        return {'ok': False, 'err': f'解包失败：{e!r}'}

UPD_PS1 = '\nparam([int]$ProcId,[string]$Stage,[string]$Target,[string]$Exe,[string]$Log)\n$ErrorActionPreference = "Continue"\n# 结果日志只留一行最终结论（前端按首行 OK/FAIL 判断）；过程记到 trace 里便于排查。\n$Trace = Join-Path (Split-Path -Parent $Log) "apply_trace.txt"\nfunction Trace([string]$s) { try { Add-Content -LiteralPath $Trace -Value $s -Encoding UTF8 } catch {} }\nfunction Verdict([string]$s) { try { Set-Content -LiteralPath $Log -Value $s -Encoding UTF8 } catch {} }\ntry {\n  Trace ("START " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + " pid=" + $ProcId)\n  # 等旧进程真的退出：它退出前 _internal 里的 dll 还锁着，抢着覆盖会失败。\n  # 这里用轮询而不是 Wait-Process -Timeout，免得撞上 PowerShell 版本差异。\n  $waited = 0.0\n  while ($waited -lt 90) {\n    if (-not (Get-Process -Id $ProcId -ErrorAction SilentlyContinue)) { break }\n    Start-Sleep -Milliseconds 400\n    $waited += 0.4\n  }\n  Trace ("old gone after " + [math]::Round($waited, 1) + "s")\n  Start-Sleep -Milliseconds 800\n  $ok = $false; $code = 0\n  for ($i = 0; $i -lt 8; $i++) {\n    robocopy $Stage $Target /E /R:2 /W:1 /NFL /NDL /NJH /NJS /NP | Out-Null\n    $code = $LASTEXITCODE\n    Trace ("robocopy try " + ($i + 1) + " -> " + $code)\n    if ($code -lt 8) { $ok = $true; break }\n    Start-Sleep -Seconds 2\n  }\n  if ($ok) { Verdict ("OK " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss")) }\n  else     { Verdict ("FAIL robocopy=" + $code) }\n  if ($ok) { Start-Process -FilePath $Exe -WorkingDirectory $Target }\n  if ($ok) {\n    Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue\n    # staging 目录本身也顺手清掉，别在 update 里留个空壳\n    $parent = Split-Path -Parent $Stage\n    if ($parent -and (Test-Path -LiteralPath $parent) -and -not (Get-ChildItem -LiteralPath $parent -Force -ErrorAction SilentlyContinue)) {\n      Remove-Item -LiteralPath $parent -Force -ErrorAction SilentlyContinue\n    }\n  }\n  Trace "DONE"\n} catch {\n  Trace ("ERROR " + $_.Exception.Message)\n  Verdict ("ERROR " + $_.Exception.Message)\n} finally {\n  Remove-Item -LiteralPath $MyInvocation.MyCommand.Path -Force -ErrorAction SilentlyContinue\n}\n'

def _apply_update(root: Path) -> dict:
    '''写一份「等进程退出 → 覆盖 → 重启」的 PowerShell，并以脱离进程方式拉起。'''

    target = _install_dir()
    exe = target / '鲸鱼娘.exe'
    if not exe.exists():
        return {'ok': False, 'err': '当前目录里没有 鲸鱼娘.exe，像是源码运行，不能自更新'}
    UPD_DIR.mkdir(parents=True, exist_ok=True)
    ps = UPD_DIR / 'apply_update.ps1'
    ps.write_text(UPD_PS1.strip() + '\n', encoding='utf-8-sig')
    log = UPD_DIR / 'last_result.txt'
    try:
        log.unlink()
    except Exception:
        pass
    ps_exe = Path(os.environ.get('SystemRoot', 'C:\\Windows')) / 'System32' / 'WindowsPowerShell' / 'v1.0' / 'powershell.exe'
    if not ps_exe.exists():
        ps_exe = Path('powershell.exe')
    try:
        subprocess.Popen([str(ps_exe), '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', str(ps), '-ProcId', str(os.getpid()), '-Stage', str(root), '-Target', str(target), '-Exe', str(exe), '-Log', str(log)], creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 134217728) | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 512), close_fds=True)
    except Exception as e:
        return {'ok': False, 'err': f'起不来更新程序：{e!r}'}
    return {'ok': True}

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
    """读显示器缩放比（1.0 / 1.5 / 2.0）。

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

def start_local_server():
    '''在本进程内起一个只监听 127.0.0.1 的静态服务。

    不用 file:// 是因为 WebView2 会拦掉模型文件（.moc3 / .json）的读取，
    而且不报错、只一直等待——表现就是角色永远不出现。

    必须用 ThreadingTCPServer + HTTP/1.1：
    单线程 TCPServer 会被 WebView2 预开的空闲 keep-alive 连接占死，
    后面所有请求（包括模型 .moc3）全部排队，表现同样是
    「面板正常、角色永远不出、也不报错」。已实测踩坑。
    '''

    import functools
    import http.server
    import socketserver
    class Quiet(http.server.SimpleHTTPRequestHandler):
        protocol_version = 'HTTP/1.0'
        def log_message(self, *args):
            pass

        def do_GET(self):
            _dbg('GET %s' % self.path)
            super().do_GET()


    handler = functools.partial(Quiet, directory=str(BASE))
    port = 18761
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
    _dbg('http fixed port=%d' % port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return port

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

def start_whu_bridge(app_api, pref=WHU_BRIDGE_PORT):
    '''起一条只给本地浏览器用的接收口。返回实际端口（失败返回 0）。'''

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

JWGL_HOME = os.environ.get('WHALEPET_JWGL_HOME') or 'https://jwgl.whu.edu.cn/'
JWGL_KB_URLS = [os.environ.get('WHALEPET_JWGL_KB') or 'https://jwgl.whu.edu.cn/kbcx/xskbcx_cxXskbcxIndex.html?gnmkdm=N2151&layout=default', 'https://jwgl.whu.edu.cn/jwglxt/kbcx/xskbcx_cxXskbcxIndex.html?gnmkdm=N2151&layout=default']
_JWGL_WIN = None
_JWGL_LOCK = threading.Lock()
_JWGL_STATE = {'state': 'idle', 'msg': '', 'items': 0, 'term': '', 'at': '', 'fresh': False}
_JWGL_READY = threading.Event()
_JWGL_WAIT = float(os.environ.get('WHALEPET_JWGL_WAIT') or 30)
_JWGL_LOGIN_WAIT = float(os.environ.get('WHALEPET_JWGL_LOGIN_WAIT') or 320)
_JWGL_EVAL_WAIT = float(os.environ.get('WHALEPET_JWGL_EVAL_WAIT') or 12)
_JWGL_ERR_AT = {'msg': '', 't': 0.0}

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
_JWGL_STATE['fresh'] = _WV2_FRESH
_WHU_SCRAPE_JS = '\n(function () {\n  var result = { term: {}, items: [], rows: 0, hasPw: false, reason: \'table-not-found\' };\n  try {\n  if (location.hostname !== \'jwgl.whu.edu.cn\' && location.hostname !== \'127.0.0.1\' && location.hostname !== \'localhost\') {\n    result.reason = \'off-page\';\n    return result;\n  }\n  if (location.hostname === \'jwgl.whu.edu.cn\' && !/\\/kbcx\\/xskbcx_cxXskbcxIndex\\.html$/i.test(location.pathname)) {\n    result.reason = \'off-page\';\n    return result;\n  }\n  function text(el) {\n    if (!el) return \'\';\n    var s = el.innerText || el.textContent || \'\';\n    return (\'\' + s).replace(/\\u00a0/g, \' \').trim();\n  }\n  function compact(s) { return (\'\' + (s || \'\')).replace(/\\s+/g, \'\'); }\n  // 站点自己的 jQuery 扩展会把手写的回调换成 (值, 下标, 数组) 甚至传进数字，\n  // 所以这里绝不能假设拿到的是 DOM 节点——之前 getClientRects 直接抛 TypeError，\n  // 整个读表脚本每次都崩，界面就一直停在“等待”。\n  function visible(el) {\n    if (!el || typeof el.getClientRects !== \'function\') return false;\n    try { return el.getClientRects().length > 0; } catch (e) { return false; }\n  }\n  function asArray(nodes) { return Array.prototype.slice.call(nodes || []); }\n  function firstLine(s) {\n    var lines = (\'\' + (s || \'\')).split(/\\n/);\n    for (var i = 0; i < lines.length; i++) {\n      var t = lines[i].trim();\n      if (t) return t;\n    }\n    return \'\';\n  }\n  function hasItem(items, test) {\n    for (var i = 0; i < items.length; i++) { if (test(items[i])) return true; }\n    return false;\n  }\n  var days = { \'一\': 1, \'二\': 2, \'三\': 3, \'四\': 4, \'五\': 5, \'六\': 6, \'日\': 7, \'天\': 7 };\n  var dayPattern = /^(?:星期|周)([一二三四五六日天])$/;\n  var periodPattern = /^(?:第)?(\\d{1,2})(?:\\s*[-–—～~至]\\s*(\\d{1,2}))?节?$/;\n  var fields = /上课地点|教室|周数|周次|教师|任课教师|教学班组成|教学班|选课备注|学分|重修标记/g;\n  function period(s) {\n    var m = compact(s).match(periodPattern);\n    if (!m) return \'\';\n    var start = +m[1], end = m[2] ? +m[2] : start;\n    return start > 0 && end >= start && end <= 15 ? (start === end ? String(start) : start + \'-\' + end) : \'\';\n  }\n  function getTerm(doc) {\n    var y = doc.querySelector(\'#xnm\'), h = doc.querySelector(\'#xqm\'), year = \'\', half = \'\';\n    if (y && y.options && y.selectedIndex >= 0) {\n      year = compact(text(y.options[y.selectedIndex]));\n      if (/^20\\d\\d$/.test(year)) year = year + \'-\' + (+year + 1);\n    }\n    if (h && h.options && h.selectedIndex >= 0) {\n      var selected = compact(text(h.options[h.selectedIndex]));\n      var selectedHalf = selected.match(/^(?:第)?([一二三1-3])(?:学期)?$/);\n      if (selectedHalf) half = selectedHalf[1];\n    }\n    function semester(s) { return ({ \'一\': \'1\', \'二\': \'2\', \'三\': \'3\' })[s] || s; }\n    half = semester(half);\n    var shown = text(doc.body).match(/(20\\d\\d)\\s*[-–—]\\s*(20\\d\\d)\\s*学年\\s*第?\\s*([一二三1-3])\\s*学期/);\n    var stale = false;\n    if (shown) {\n      var shownYear = shown[1] + \'-\' + shown[2], shownHalf = semester(shown[3]);\n      stale = !!((year && year !== shownYear) || (half && half !== shownHalf));\n      year = shownYear;\n      half = shownHalf;\n    }\n    return { year: year, half: half, label: (year ? year + \' 学年 \' : \'\') + (half ? \'第 \' + half + \' 学期\' : \'\'), stale: stale };\n  }\n  function identify(rows) {\n    for (var i = 0; i < Math.min(rows.length, 8); i++) {\n      var raw = rows[i].cells || [], headers = [];\n      for (var h = 0; h < raw.length; h++) headers.push(compact(text(raw[h])));\n      var day = headers.indexOf(\'星期\'), time = headers.indexOf(\'节次\'), course = headers.indexOf(\'课表信息\');\n      if (time < 0) continue;\n      if (day >= 0 && course >= 0) return { kind: \'list\', header: i, day: day, time: time, course: course };\n      course = headers.indexOf(\'课程名称\');\n      if (course >= 0) return { kind: \'split\', header: i, day: day, time: time, course: course,\n        week: headers.indexOf(\'周次\'), place: headers.indexOf(\'上课地点\') };\n    }\n    return null;\n  }\n  function courseItem(name, day, time, weeks, place, adjust) {\n    name = name.replace(/^\\s*(?:【调课?】|\\[调课?\\]|（调课?）|\\(调课?\\))\\s*/, \'\').trim();\n    if (!name || name.length > 100 || /^(其[它他]课程|课表信息|暂无课程)$/.test(name)) return null;\n    return { name: name, day: day || 0, periodText: time, weekText: compact(weeks), place: place.trim(),\n      adjust: adjust, noTime: !time };\n  }\n  function parseInfo(cell, day, time) {\n    var value = text(cell);\n    var label = new RegExp(\'(\' + fields.source + \')\\\\s*[:：]\', \'g\'), parts = [], m;\n    while ((m = label.exec(value))) parts.push({ name: m[1], start: m.index, end: label.lastIndex });\n    if (!parts.length || !day || !time) return null;\n    var name = firstLine(value.slice(0, parts[0].start));\n    var weeks = \'\', place = \'\';\n    parts.forEach(function (p, i) {\n      var content = value.slice(p.end, parts[i + 1] ? parts[i + 1].start : value.length).trim();\n      if (p.name === \'周数\' || p.name === \'周次\') weeks = content;\n      if (p.name === \'上课地点\' || p.name === \'教室\') place = content;\n    });\n    return courseItem(name, day, time, weeks, place, /^(?:【调课?】|\\[调课?\\]|（调课?）|\\(调课?\\))/.test(name));\n  }\n  function otherCourses(el, items) {\n    var m = text(el).match(/^其[它他]课程\\s*[:：]\\s*([^]*?)(?:\\n(?=星期\\s*(?:\\n|节次))|$)/);\n    if (!m) return;\n    m[1].split(/[;；]/).forEach(function (segment) {\n      var course = segment.trim().match(/^(.+?)[（(]\\s*无时间(?:\\s*无地点)?\\s*[）)]/);\n      if (!course) return;\n      var item = courseItem(course[1], 0, \'\', \'\', \'\', false);\n      if (item && !hasItem(items, function (old) { return old.noTime && old.name === item.name; })) items.push(item);\n    });\n  }\n  var documents = [document], table = null, rows = [], shape = null, targetDoc = document;\n  for (var d = 0; d < documents.length && d < 12 && !table; d++) {\n    var doc = documents[d];\n    asArray(doc.querySelectorAll(\'iframe,frame\')).forEach(function (frame) {\n      try {\n        if (visible(frame) && frame.contentDocument && documents.indexOf(frame.contentDocument) < 0) documents.push(frame.contentDocument);\n      } catch (ignored) {}\n    });\n    result.hasPw = result.hasPw || !!doc.querySelector(\'input[type=password]\');\n    var tables = asArray(doc.querySelectorAll(\'table\'));\n    for (var t = 0; t < tables.length; t++) {\n      if (!visible(tables[t])) continue;\n      var subRows = asArray(tables[t].rows), found = identify(subRows);\n      if (found) { table = tables[t]; rows = subRows; shape = found; targetDoc = doc; break; }\n    }\n  }\n  // 表格模式兜底：查询后站点可能停在「表格」视图，列表是空的（或根本没有三列表头），\n  // 但每个格子 td[id=星期-节次] 里都挂着课。按格子 id 反推星期和节次。\n  function parseGrid(doc, items) {\n    var cellPattern = /^([1-7])-(\\d{1,2})$/;\n    asArray(doc.querySelectorAll("table[id^=\'kbgrid_table\'], table.timetable1, .timetable")).forEach(function (grid) {\n      if (!visible(grid)) return;\n      asArray(grid.querySelectorAll(\'td\')).forEach(function (cell) {\n        var m = (cell.id || \'\').match(cellPattern);\n        if (!m) return;\n        var base = +m[2], span = Math.max(1, parseInt(cell.getAttribute(\'rowspan\') || \'1\', 10) || 1);\n        var slot = base + \'-\' + (base + span - 1);\n        var holds = asArray(cell.querySelectorAll(\'.timetable_con, .course-item, .kb-course\'));\n        if (!holds.length) holds = [cell];\n        holds.forEach(function (node) {\n          if (!/(?:周数|周次)\\s*[:：]/.test(text(node))) return;\n          var entry = parseInfo(node, +m[1], slot);\n          if (entry && !hasItem(items, function (old) {\n            return old.name === entry.name && old.day === entry.day && old.periodText === entry.periodText;\n          })) items.push(entry);\n        });\n      });\n    });\n    return items.length;\n  }\n  if (!table) {\n    var gridDocs = documents.length ? documents : [document];\n    for (var gd = 0; gd < gridDocs.length; gd++) {\n      if (parseGrid(gridDocs[gd], result.items)) break;\n    }\n    if (result.items.length) {\n      result.term = getTerm(document);\n      result.reason = \'ok-grid\';\n    } else {\n      result.reason = \'table-not-found\';\n    }\n    return result;\n  }\n  result.term = getTerm(targetDoc);\n  if (!result.term.year && targetDoc !== document) result.term = getTerm(document);\n  result.rows = rows.length;\n  if (result.term.stale) { result.reason = \'stale-term\'; return result; }\n  var day = 0, lastSlot = \'\';\n  rows.slice(shape.header + 1).forEach(function (row) {\n    if (!visible(row)) return;\n    var cells = asArray(row.cells);\n    if (!cells.length) return;\n    // School layouts use a merged weekday cell. Subsequent rows therefore omit that cell.\n    var first = compact(text(cells[0])).match(dayPattern), offset = 0, item = null;\n    if (first) { day = days[first[1]]; offset = 1; }\n    if (shape.kind === \'list\') {\n      // 同节次合并的第二门课：整行只有一个「课程详情」格，节次沿用上一行\n      if (cells.length === offset + 1) {\n        var only = cells[offset];\n        if (/(?:周数|周次)\\s*[:：]/.test(text(only)) && lastSlot) {\n          var merged = parseInfo(only, day, lastSlot);\n          if (merged) result.items.push(merged);\n        } else {\n          otherCourses(row, result.items);\n        }\n        return;\n      }\n      if (cells.length < offset + 2) { otherCourses(row, result.items); return; }\n      var slot = period(text(cells[offset]));\n      if (slot) lastSlot = slot;\n      var details = cells[offset + 1];\n      var containers = [], allCons = asArray(details.querySelectorAll(\'.timetable_con, .course-item, .kb-course\'));\n      for (var ci = 0; ci < allCons.length; ci++) {\n        if (visible(allCons[ci]) && /(?:周数|周次)\\s*[:：]/.test(text(allCons[ci]))) containers.push(allCons[ci]);\n      }\n      if (containers.length) {\n        containers.forEach(function (node) {\n          var nested = false;\n          for (var k = 0; k < containers.length; k++) {\n            if (containers[k] !== node && node.contains(containers[k])) { nested = true; break; }\n          }\n          if (nested) return;\n          var entry = parseInfo(node, day, slot);\n          if (entry) result.items.push(entry);\n        });\n        return;\n      }\n      item = parseInfo(details, day, slot);\n    } else {\n      var name = text(cells[shape.course + offset]);\n      item = courseItem(name, day, period(text(cells[shape.time + offset])),\n        text(cells[shape.week + offset]), text(cells[shape.place + offset]), /^(?:【调课?】|\\[调课?\\]|（调课）)/.test(name));\n    }\n    if (item) result.items.push(item);\n  });\n  // The untimed-course banner can be a row above the column headers or a neighboring block.\n  rows.slice(0, shape.header).forEach(function (row) { otherCourses(row, result.items); });\n  var neighbor = table.previousElementSibling;\n  if (neighbor) otherCourses(neighbor, result.items);\n  // 表格模式兜底：查询后站点可能停在「表格」视图，列表是空的，但每个格子 td[id=星期-节次] 里都挂着课。\n  if (!result.items.length) {\n    var cellPattern = /^([1-7])-(\\d{1,2})$/;\n    var grids = asArray(targetDoc.querySelectorAll("table[id^=\'kbgrid_table\'], table.timetable1, .timetable"));\n    grids.forEach(function (grid) {\n      if (!visible(grid)) return;\n      asArray(grid.querySelectorAll(\'td\')).forEach(function (cell) {\n        var m = (cell.id || \'\').match(cellPattern);\n        if (!m) return;\n        var base = +m[2], span = Math.max(1, parseInt(cell.getAttribute(\'rowspan\') || \'1\', 10) || 1);\n        var slot = base + \'-\' + (base + span - 1);\n        var holds = asArray(cell.querySelectorAll(\'.timetable_con, .course-item, .kb-course\'));\n        if (!holds.length) holds = [cell];\n        holds.forEach(function (node) {\n          if (!/(?:周数|周次)\\s*[:：]/.test(text(node))) return;\n          var entry = parseInfo(node, +m[1], slot);\n          if (entry && !hasItem(result.items, function (old) {\n            return old.name === entry.name && old.day === entry.day && old.periodText === entry.periodText;\n          })) result.items.push(entry);\n        });\n      });\n    });\n    if (result.items.length) result.reason = \'ok-grid\';\n  }\n  if (!result.items.length && result.reason === \'table-not-found\') result.reason = \'empty\';\n  result.reason = result.items.length ? (result.reason === \'ok-grid\' ? \'ok-grid\' : \'ok\') : (result.reason || \'empty\');\n  return result;\n  } catch (err) {\n    // 宁可返回一条能读懂的原因，也不要让整段脚本静默崩掉、界面无限“等待”\n    return { term: {}, items: [], rows: 0, hasPw: false, reason: \'js-error\',\n      error: \'\' + ((err && err.message) || err) };\n  }\n})()\n\n'
_JWGL_QUERY_JS = '\n(function () {\n  var b = document.querySelector(\'#btn_cx\') || document.querySelector(\'#btnCx\') ||\n          document.querySelector(\'input[value="查询"]\') || document.querySelector(\'button[value="查询"]\');\n  if (!b) {\n    var els = document.querySelectorAll(\'button,a,input[type=button],input[type=submit]\');\n    for (var i = 0; i < els.length; i++) {\n      var s = ((els[i].value || els[i].textContent || \'\') + \'\').replace(/\\s+/g, \'\');\n      if (s === \'查询\' || s === \'检索\') { b = els[i]; break; }\n    }\n  }\n  if (!b) return \'no-button\';\n  try { b.click(); return \'clicked\'; } catch (e) { return \'click-error\'; }\n})()\n'

def _jwgl_set(state=None, msg=None, items=None, term=None):
    with _JWGL_LOCK:
        if state is not None:
            _JWGL_STATE["state"] = state
        if msg is not None:
            _JWGL_STATE["msg"] = msg
        if items is not None:
            _JWGL_STATE["items"] = items
        if term is not None:
            _JWGL_STATE["term"] = term
        _JWGL_STATE["at"] = time.strftime("%H:%M:%S")
        return dict(_JWGL_STATE)

def _whu_notify(app_api):
    """让前端自己来取 inbox（只在 UI 线程里拼一句固定 JS，避免转义问题）。"""
    win = getattr(app_api, "_window", None)
    if win is None:
        return
    for _ in range(8):
        try:
            win.evaluate_js("window.__whuIncoming&&window.__whuIncoming();1")
            return
        except Exception:
            time.sleep(0.4)

def _jwgl_open_window():
    '''在 UI 线程外建一个普通窗口（不是桌宠那个透明小窗），返回 Window。

    pywebview 6.2.1 允许运行期 create_window；放到线程里建，主线程不会被卡住。
    '''

    import webview as _wv
    box = {}
    def _mk():
        try:
            w = _wv.create_window('武汉大学教务 · 登录后导入', url=JWGL_HOME,
                                  width=1180, height=840, min_size=(900, 620),
                                  resizable=True, on_top=False,
                                  background_color='#ffffff')
            box['w'] = w

            def _closed():
                globals()['_JWGL_WIN'] = None
                _jwgl_set(msg='登录窗口已关闭')

            try:
                w.events.closed += _closed
            except Exception:
                pass
        except Exception as e:
            box['err'] = e

    th = threading.Thread(target=_mk, daemon=True)
    th.start()
    th.join(8)
    return box.get('w')

def _jwgl_eval(win, js, timeout=None):
    '''在教务窗口里跑一段 JS。带超时看门狗：页面被弹窗/模态卡住时不能把整条流程吊死。

    pywebview 的 evaluate_js 是同步阻塞的，WebView2 里一旦有 JS dialog（alert）
    或者页面在提交中，调用就可能永远不返回。这里放到旁路线程里等，超时返回 None。
    '''

    if timeout is None:
        timeout = _JWGL_EVAL_WAIT
    box = {}
    def work():
        try:
            box["v"] = win.evaluate_js(js)
        except Exception as e:
            box["e"] = e

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        _dbg('[jwgl] eval timeout %.1fs: %s' % (timeout, js.strip()[:60]))
        return
    if 'e' in box:
        msg = str(box['e'])[:160]
        now = time.time()
        if _JWGL_ERR_AT.get('msg') != msg or now - _JWGL_ERR_AT.get('t', 0) > 20:
            _JWGL_ERR_AT.update({'msg': msg, 't': now})
            _dbg('[jwgl] eval error %s' % msg)
        return
    return box.get('v')

def _jwgl_wait_page(win, timeout=None):
    """等页面进入「已登录 + 课表页」。返回 (ok, 说明)。"""
    if timeout is None:
        timeout = _JWGL_LOGIN_WAIT
    t0 = time.time()
    tried_reload = False
    last = ""
    n = 0
    while time.time() - t0 < timeout:
        n += 1
        if win is None:
            return False, "登录窗口被关掉了"
        try:
            url = str(win.get_current_url() or "")
        except Exception:
            url = ""
        low = url.lower()
        info = _jwgl_eval(win, "JSON.stringify((function(){return {"
                              "ready:document.readyState,href:location.href,"
                              "pw:!!document.querySelector('input[type=password]')};})())")
        try:
            info = json.loads(info) if isinstance(info, str) else (info or {})
        except Exception:
            info = {}
        href = str(info.get("href") or url or "")
        ready = info.get("ready") == "complete"
        pw = bool(info.get("pw")) or ("authserver" in href.lower()) or ("/login" in href.lower())
        on_kb = ("kbcx" in href.lower()) or ("xskbcx" in href.lower())
        if n % 6 == 0:
            _dbg("[jwgl] wait n=%d url=%r href=%r ready=%s pw=%s on_kb=%s"
                 % (n, url[:90], href[:90], ready, pw, on_kb))
        if pw:
            if last != "login":
                _jwgl_set("login", "在窗口里登录一次（账号密码、短信验证或智慧珞珈扫码都行）")
                last = "login"
            time.sleep(0.8)
            continue
        if ready and not on_kb and not tried_reload and href and href != "about:blank":
            # 登录后落到首页：直接去「个人课表查询」，省得找菜单
            tried_reload = True
            _jwgl_set("loading", "登录成功，正在打开「个人课表查询」…")
            try:
                win.load_url(JWGL_KB_URLS[0])
            except Exception:
                pass
            time.sleep(1.2)
            continue
        if ready and on_kb:
            return True, href
        time.sleep(0.7)
    return False, "等登录超时了，点「登录教务读取」可以再试一次"

def _jwgl_scrape(win, tag=""):
    raw = _jwgl_eval(win, "JSON.stringify(" + _WHU_SCRAPE_JS + ")")
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    if raw is None:
        # 读页面超时：多半是窗口里压着弹窗/页面正在跳转，先给个能行动的原因
        data = {"reason": "eval-timeout", "items": [], "rows": 0}
    if tag:
        _dbg("[jwgl] scrape %s rows=%s items=%s reason=%r eval=%r"
             % (tag, data.get("rows"), len(data.get("items") or []), data.get("reason"),
                "timeout" if raw is None else "ok"))
    return data

def _jwgl_captcha_needed(win):
    """页面是否挂着「查询前滑块验证」（正方 V-9.0：每次点查询都会弹）。"""
    raw = _jwgl_eval(win, "(function(){var s=document.querySelector('#sfxyyzm');"
                          "return JSON.stringify({need:!!s&&(s.value=='1'||s.value=='3'),"
                          "btn:!!document.querySelector('#search_go')});})()")
    try:
        d = json.loads(raw) if isinstance(raw, str) else (raw or {})
        _dbg("[jwgl] probe captcha=%s search_go=%s eval=%r"
             % (d.get("need"), d.get("btn"), "timeout" if raw is None else "ok"))
        return bool(d.get("need"))
    except Exception:
        return False

def _jwgl_query_and_scrape(win, app_api, auto_query=True):
    """在已经打开的课表页上：读表；只有页上没课表时才点一次查询，等表格出来送预览。"""
    data = _jwgl_scrape(win, "first")
    rows = int(data.get("rows") or 0)
    if data.get("items"):
        # 课表已经显示出来了：绝不再点「查询」——那会再弹一次滑块验证，把现成的课表废掉
        auto_query = False
    captcha = _jwgl_captcha_needed(win)
    if auto_query:
        _jwgl_set("query", "正在点「查询」，等课表刷新…")
        clicked = _jwgl_eval(win, _JWGL_QUERY_JS)
        _dbg("[jwgl] query click=%r rows_before=%d captcha=%s" % (clicked, rows, captcha))
    # 查询可能整页提交/刷新，也可能弹滑块等人拖：轮询读表，人拖完验证课表出来就继续
    wait = 150 if captcha else _JWGL_WAIT
    deadline = time.time() + wait
    hinted = False
    n = 0
    while time.time() < deadline:
        time.sleep(0.8)
        n += 1
        data = _jwgl_scrape(win, "poll%d" % n if n in (1, 5) or n % 12 == 0 else "")
        if data.get("hasPw"):
            _dbg("[jwgl] password field came back -> login lost")
            return False, "登录态掉了，请在窗口里重新登录"
        if data.get("items"):
            _dbg("[jwgl] got %d items at poll %d" % (len(data["items"]), n))
            break
        if captcha and not hinted and not data.get("items"):
            hinted = True
            _jwgl_set("query", "如果弹出了滑块验证，请在窗口里拖动滑块还原图片；课表出来后会自动继续")
    # 再兜一次：有些页面查询按钮在 iframe 里/点了没反应（有滑块时不重复点，避免反复弹验证）
    if not data.get("items") and not captcha and data.get("reason") != "stale-term":
        _dbg("[jwgl] retry query (reason=%r)" % (data.get("reason"),))
        _jwgl_eval(win, _JWGL_QUERY_JS)
        deadline = time.time() + max(6, _JWGL_WAIT / 2)
        while time.time() < deadline:
            time.sleep(0.8)
            data = _jwgl_scrape(win)
            if data.get("items"):
                break
    _jwgl_set("reading", "正在读这一页…")
    items = data.get("items") or []
    term = data.get("term") or {}
    _dbg("[jwgl] finish items=%d reason=%r rows=%s"
         % (len(items), data.get("reason"), data.get("rows")))
    if not items:
        if data.get("reason") == "stale-term":
            return False, "已选择的学期与显示的课表不同：请点「查询」，等待刷新后再点「重新读取」"
        if data.get("reason") == "eval-timeout":
            return False, "教务窗口卡住了（有弹窗挡着或页面还在跳转）：点掉窗口里的弹窗，再点「重新读取」"
        if data.get("reason") == "js-error":
            return False, "读表脚本在这一页出错了（%s）：把这一页截图发我" % str(data.get("error") or "")[:60]
        if data.get("reason") == "off-page":
            return False, "请打开武大「个人课表查询」页面后再读取"
        if captcha:
            return False, "滑块验证还没完成：在窗口里拖动滑块还原图片，等课表显示出来再点「重新读取」"
        if data.get("reason") == "table-not-found":
            return False, "未识别到课表的三列表头：请切到「列表」并查询，再点「重新读取」"
        return False, "找到了课表表头，但没有可预览的课程，请核对查询结果"
    payload = {"v": 1, "source": "whu-jwgl",
               "term": {"label": term.get("label") or "", "year": term.get("year") or "",
                        "half": term.get("half") or ""},
               "items": items}
    clean = _whu_sanitize(payload)
    if not clean or not clean.get("items"):
        return False, "读到了内容，但没有一条像课程；把这一页截图发我看看"
    _WHU_INBOX.clear()
    _WHU_INBOX.update(clean)
    _jwgl_set("done", "读到 %d 行，桌宠已打开预览" % len(clean["items"]),
              items=len(clean["items"]), term=clean["term"].get("label") or "")
    _whu_notify(app_api)
    return True, "ok"

def _jwgl_run(app_api, mode="open"):
    """后台线程：开窗（或复用）→ 等登录 → 到课表页 → 查询 → 读表 → 送预览。"""
    global _JWGL_WIN
    win = _JWGL_WIN
    try:
        if mode == "open" or win is None:
            _jwgl_set("opening", "正在打开登录窗口…")
            win = _jwgl_open_window()
            if win is None:
                _jwgl_set("error", "登录窗口没打开（可能被安全软件拦了）")
                return
            _JWGL_WIN = win
        ok, why = _jwgl_wait_page(win)
        if not ok:
            _jwgl_set("error", why)
            return
        ok, why = _jwgl_query_and_scrape(win, app_api, auto_query=True)
        if not ok:
            _jwgl_set("error", why)
    except Exception as e:
        _dbg("[jwgl] run fail %r" % (e,))
        _jwgl_set("error", "读取失败：%s" % (e,))

def start_jwgl_import(app_api, mode="open"):
    """js_api 调用：起一条后台线程做完整流程，立刻返回当前状态。"""
    if mode == "open":
        # 已经在跑就别重复开窗
        if _JWGL_STATE.get("state") in ("opening", "login", "loading", "query", "reading"):
            return dict(_JWGL_STATE)
        _jwgl_set("opening", "正在打开登录窗口…")
    threading.Thread(target=_jwgl_run, args=(app_api, mode), daemon=True).start()
    time.sleep(0.2)
    return dict(_JWGL_STATE)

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

TITLE = '鲸鱼娘'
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
            reassert_topmost()
        return True
    except Exception:
        return False

def _mask_opaque(mask, u, v):
    """角色像素命中：u/v 是包围盒内的归一化坐标；掩码未就绪时退回矩形判定。"""
    if not mask:
        return True
    mw, mh, bits = mask
    ix, iy = int(u * mw), int(v * mh)
    for dy in (-2, -1, 0, 1, 2):    # 5×5 扩张：动作/配饰会挪动手脚，别误判成透明
        for dx in (-2, -1, 0, 1, 2):
            x, y = ix + dx, iy + dy
            if 0 <= x < mw and 0 <= y < mh and bits[y * mw + x]:
                return True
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
            ratio = app_api.ratio or 1.0
            wcss = (r.right - r.left) / ratio
            hcss = (r.bottom - r.top) / ratio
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
                    for rx, ry, rw, rh, kind in list(app_api.hit_rects):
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


class Api:
    def __init__(self):
        self._window = None
        self._tray = None
        self._state = load_state()
        self.px = int(self._state.get('x', px(1180)))
        self.py = int(self._state.get('y', px(220)))
        self.cw = px(int(self._state.get('wcss') or FULL_W))
        self.ch = px(int(self._state.get('hcss') or FULL_H))
        self.ratio = SCALE
        self.hit_rects = []
        self.hit_mask = None
        self.top = bool(self._state.get('pin', True))
        self._chat_win = None
        self._port = 0
        self._chat_url = ''
        self._bg_cache = None      # 后台任务台账（v147）：运行 ID / 尝试 ID / 最终状态

    def _win_of(self, tag):
        """按窗口标签取 pywebview 窗口：'chat' 是独立聊天窗，其余都算桌宠主窗。"""

        if tag == 'chat' and getattr(self, '_chat_win', None) is not None:
            return self._chat_win
        return self._window

    def open_chat(self):
        '''js_api：开一个单独的聊天窗口；已经开着就拉到前面，不重复建。'''

        w = getattr(self, '_chat_win', None)
        if w is not None:
            try:
                w.show()
            except Exception:
                pass
            return {'ok': True, 'already': True}
        if not self._chat_url:
            if not self._port:
                return {'ok': False, 'err': '本地服务还没起来'}
            self._chat_url = 'http://127.0.0.1:%d/index.html?mode=chat&v=%d' % (self._port, int(time.time()))
        box = {}
        def _mk():
            try:
                cw = webview.create_window(
                    '鲸鱼娘 · 聊天', url=self._chat_url, js_api=self,
                    width=CHAT_W, height=CHAT_H, min_size=(420, 520),
                    x=int(os.environ.get('WHALEPET_CHAT_X',
                                         int(self.px / (SCALE or 1)) + 40)),
                    y=int(os.environ.get('WHALEPET_CHAT_Y',
                                         int(self.py / (SCALE or 1)) + 20)),
                    frameless=False, easy_drag=False, resizable=True, on_top=False,
                    background_color='#FBF8F2')
                box['w'] = cw
                self._chat_win = cw

                def _closed():
                    self._chat_win = None
                    _dbg('[chatwin] closed')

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
            return {'ok': False, 'err': str(box.get('err'))[:160]}
        return {'ok': True, 'already': False}

    def close_chat(self):
        '''js_api：关掉独立聊天窗口（桌宠继续留着）。'''

        w = getattr(self, '_chat_win', None)
        if w is None:
            return {'ok': True}
        try:
            w.destroy()
        except Exception as e:
            _dbg(f'[chatwin] destroy fail {e!r}')
            return {'ok': False, 'err': str(e)[:120]}
        self._chat_win = None
        return {'ok': True}

    def chat_win_state(self):
        '''js_api：调试用，独立窗口开没开。'''

        return {'ok': True, 'open': getattr(self, '_chat_win', None) is not None}

    # ---- v157：学习数据的窄接口（C 批） ----
    # 独立聊天窗不直接写 data.json，所有读写都转给桌宠主窗执行，
    # 主窗再把结果交回来。这样两扇窗看到的永远是同一份已提交状态。
    _learn_ops = {}
    _learn_lock = threading.Lock()

    def _call_main_js(self, js, timeout=20):
        w = getattr(self, '_window', None)
        if w is None:
            return {'ok': False, 'err': '桌宠主窗还没就绪'}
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

    def learn_snapshot(self):
        '''js_api：学习快照（进行中的专注、逾期待办、今日待办、下一节课、最近截止）。'''
        return self._call_main_js('window.__learnApi ? window.__learnApi.snapshot() : null')

    def plan_draft(self, args=None):
        '''js_api：只读的今晚草案。独立窗没有本地课表，统一让主窗算。'''
        js = 'window.__planDraft ? window.__planDraft(%s) : null' % json.dumps(args or {}, ensure_ascii=False)
        return self._call_main_js(js)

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
            return out
        js = 'window.__learnApi ? window.__learnApi.apply(%s) : null' % json.dumps(op, ensure_ascii=False)
        res = self._call_main_js(js, timeout=25)
        if res.get('ok'):
            with self._learn_lock:
                self._learn_ops[oid] = dict(res)
                if len(self._learn_ops) > 300:
                    for k in list(self._learn_ops)[:100]:
                        self._learn_ops.pop(k, None)
        else:
            _dbg(f'[learn] op {op.get("kind")!r} fail {res.get("err")!r}')
        return res

    LEARN_TOOLS = {
        'todo_add', 'todo_update', 'todo_done', 'checkin_mark', 'countdown_add',
        'plan_apply', 'reminder_add', 'week_mark', 'mistake_add', 'mistake_delete',
    }
    # v158：这几样是「写」。Agent 说要改，先出一张确认卡，主人点头才落库。
    LEARN_CONFIRM = {'todo_add', 'todo_update', 'todo_done', 'focus_start', 'focus_recall', 'plan_apply'}

    def _learn_desc(self, name, args):
        args = args or {}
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
                bits.append('改到 ' + str(args.get('date'))[:10])
            if args.get('at'):
                bits.append('改到 ' + str(args.get('at'))[:16])
            return '改 %s 的%s' % (who, '、'.join(bits) or '时间')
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
        return '动一下学习记录（%s）' % name

    def learn_propose(self, name, args, win=None):
        '''js_api：把一次学习写入排成确认卡，返回令牌。真正落库在 approve() 里。'''

        name = str(name or '')
        if name not in self.LEARN_CONFIRM:
            return {'ok': False, 'err': '这个动作不用确认：%s' % name}
        args = dict(args or {})
        desc = self._learn_desc(name, args)
        token = 'lk%x' % int(time.time() * 1000)
        PENDING[token] = {'name': name, 'args': args, 'at': time.time(), 'desc': desc, 'learn': True}
        self._agent_event({'type': 'approve', 'token': token, 'name': name, 'desc': desc}, win)
        return {'ok': True, 'token': token, 'desc': desc, 'summary': desc + '，等主人点头'}

    def _learn_apply_op(self, kind, args, oid):
        op = {'op_id': oid, 'kind': kind}
        for k in ('text', 'date', 'at', 'id', 'minutes', 'blocks'):
            v = args.get(k)
            if v not in (None, ''):
                op[k] = v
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

                        self.hit_mask = w, h, bytes((_bit(x) for x in d[:w * h]))
                        _dbg('[js] hitmask %dx%d opq=%d' % (w, h, sum(self.hit_mask[2])))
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
                out.append((float(r.get("x", 0)), float(r.get("y", 0)),
                            float(r.get("w", 0)), float(r.get("h", 0)),
                            str(r.get("kind") or "ui")))
            self.hit_rects = out
        except Exception:
            pass

    def log(self, msg):
        """js_api：前端可以在 debug.log 里留痕，方便排查交互问题。"""
        _dbg("[js] %s" % (msg,))
        return True

    def load_data(self):
        try:
            _rotate_backup()
        except Exception:
            pass
        try:
            p = _app_dir() / 'data.json'
            if p.exists():
                return p.read_text('utf-8-sig')
        except Exception:
            pass
        return ''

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
                json.loads(data)          # 只接受能解析的完整 JSON
            except Exception as ex:
                raise ValueError("存档不是合法 JSON（%r）" % (ex,))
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
            return {"ok": True}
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

    def chat_search(self, q, limit=40):
        '''js_api：全文搜索（大小写不敏感，% 和 _ 按普通字符查）。'''

        try:
            return self._chat_store().search(q, limit)
        except Exception as e:
            _dbg('[chatdb] search fail %r' % (e,))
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
        dirty = False
        for r in runs:
            if r.get('status') == 'running':
                r['status'] = 'interrupted'
                r['note'] = '进程退出时还没跑完'
                r['ended'] = int(time.time() * 1000)
                for a in (r.get('attempts') or []):
                    if a.get('status') == 'running':
                        a['status'] = 'interrupted'
                dirty = True
        self._bg_cache = runs
        if dirty:
            self._bg_save()
        return runs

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
                return

            if mode == "mini":
                cw, ch = MINI_W, MINI_H
            else:
                # 记住用户拖边缘调出来的大小（展开态不许小于面板+角色两栏）
                cw = max(MIN_FULL_W, int(st.get("wcss") or FULL_W))
                ch = max(MIN_FULL_H, int(st.get("hcss") or FULL_H))
            self.calibrate()
            w, h = int(round(cw * self.ratio)), int(round(ch * self.ratio))
            # 尺寸已经对了就别再挪 —— 页面启动时会重复上报一次模式，
            # 每挪一次锚点都会累加偏移，窗口就跑出屏幕了（踩过）。
            hwnd = find_hwnd()
            if hwnd:
                r0 = ctypes.wintypes.RECT()
                _u32.GetWindowRect(hwnd, ctypes.byref(r0))
                if (r0.right - r0.left, r0.bottom - r0.top) == (int(self.cw), int(self.ch)) and (int(self.cw), int(self.ch)) == (w, h):
                    return
            self.px += self.cw - w
            self.py += self.ch - h
            self.cw, self.ch = w, h
            set_rect(w=w, h=h, x=self.px, y=self.py)
            # apply_size 是投递到 UI 线程的，等它落地再按真实尺寸钳一次
            time.sleep(0.25)
            clamp_to_screen()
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
        return {'ok': True, 'port': _WHU_BRIDGE_PORT or WHU_BRIDGE_PORT,
                'on': bool(_WHU_BRIDGE_PORT)}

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
        return dict(_JWGL_STATE)

    def jwgl_close(self):
        global _JWGL_WIN
        try:
            if _JWGL_WIN is not None:
                _JWGL_WIN.destroy()
        except Exception:
            pass
        _JWGL_WIN = None
        return _jwgl_set('idle', '登录窗口已关闭')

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
            payload = {'model': model, 'messages': messages or [], 'temperature': float(cfg.get('temp') or 0.85), 'max_tokens': int(cfg.get('max_tokens') or 2048), 'stream': False}
            req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), method='POST', headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode('utf-8', 'replace'))
            text = ''
            try:
                text = data['choices'][0]['message']['content'] or ''
            except Exception:
                text = ''
            text = text.strip()
            if not text:
                _dbg(f'[chat] empty content, raw={str(data)[:200]!s}')
                return {'ok': False, 'err': '接口没返回内容'}
            _dbg('[chat] ok model=%s len=%d' % (model, len(text)))
            return {'ok': True, 'text': text}
        except urllib.error.HTTPError as e:
            detail = ''
            try:
                detail = e.read().decode('utf-8', 'replace')[:300]
            except Exception:
                pass
            _dbg(f'[chat] http {e.code!s} {detail!s}')
            hint = {401: '密钥不对', 403: '没有权限', 404: '地址或模型名不对', 429: '太频繁或额度用完了'}.get(e.code, '')
            return {'ok': False, 'err': f'HTTP {e.code!s} {hint!s} {detail!s}'.strip()[:300]}
        except Exception as e:
            _dbg(f'[chat] fail {e!s}')
            return {'ok': False, 'err': str(e)[:200]}

    def chat_stream(self, messages, cfg=None, wtag=None):
        """wtag：哪个窗口问的（'chat' = 独立聊天窗口），回复就写回哪个窗口。"""

        cfg = cfg or {}
        base = str(cfg.get('base') or '').strip()
        key = str(cfg.get('key') or '').strip() or self._secret_key()
        model = str(cfg.get('model') or '').strip() or 'gpt-4o-mini'
        if not base:
            return {'ok': False, 'err': '还没填接口地址'}
        if not key:
            return {'ok': False, 'err': '还没填 API Key'}
        if getattr(self, '_stream_busy', False):
            return {'ok': False, 'err': '上一句还没说完'}
        self._stream_stop = False
        self._stream_busy = True
        threading.Thread(target=self._stream_worker, args=(messages or [], base, key, model, cfg, self._win_of(wtag)), daemon=True).start()
        return {'ok': True}

    def chat_cancel(self):
        self._stream_stop = True
        return {'ok': True}

    def _emit(self, js, win=None):
        '''往页面推一段 JS。默认推给桌宠主窗；独立聊天窗口发起的对话传 win 进来。'''

        win = win or self._window
        if win is None:
            return
        _eval_async(win, js)

    def _stream_worker(self, messages, base, key, model, cfg, win=None):
        import urllib.request
        import urllib.error
        url = base.rstrip('/')
        if not url.endswith('/chat/completions'):
            url = url + '/chat/completions'
        want_think = bool(cfg.get('think'))
        payload0 = {'model': model, 'messages': messages, 'temperature': float(cfg.get('temp') or 0.85), 'max_tokens': int(cfg.get('max_tokens') or 2048), 'stream': True}
        full = []
        think_buf = []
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
                self._emit('window.__chatChunk && window.__chatChunk(%s)' % json.dumps(text), win)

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
                        d = obj['choices'][0].get('delta', {}) or {}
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
        if not ok:
            self._stream_busy = False
            _dbg('[chat] stream fail %s' % err_text)
            self._emit('window.__chatErr && window.__chatErr(%s)' % json.dumps(err_text), win)
            return
        text = ''.join(full).strip()
        think = ''.join(think_buf).strip()
        secs = max(1, int(round(time.time() - started))) if think else 0
        self._stream_busy = False
        if not text:
            self._emit("window.__chatErr && window.__chatErr('接口没返回内容')", win)
            return
        _dbg('[chat] stream ok model=%s len=%d think=%d' % (model, len(text), len(think)))
        self._emit('window.__chatDone && window.__chatDone(%s, %s, %s)'
                   % (json.dumps(text), json.dumps(think), json.dumps(secs)), win)

    def agent_chat(self, messages, cfg=None, wtag=None):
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
            return {'ok': False, 'err': '上一句还没说完'}
        self._agent_busy = True
        self._agent_cancel = False
        threading.Thread(target=self._agent_worker, args=(messages or [], base, key, model, cfg, False, None, self._win_of(wtag)), daemon=True).start()
        return {'ok': True}

    def agent_cancel(self):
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

    def _post_chat(self, url, key, payload, timeout=90):
        import urllib.request
        req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), method='POST', headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8', 'replace'))

    def _run_tool(self, name, args, win=None):
        '''把一次工具调用扔给页面执行。evaluate_js 是阻塞的，加个看门狗防卡死。
        搜索和文件这类跟页面无关的，直接在 Python 里做。'''

        if name in self.BACKEND_TOOLS:
            return self._tool_backend(name, args or {})
        if PLUGIN_HOST and PLUGIN_HOST.has_tool(name):
            return PLUGIN_HOST.call_tool(name, args or {})
        win = win or self._window
        if win is None:
            return {'ok': False, 'summary': '页面还没就绪'}
        # v158：学习类写入先出确认卡，主人点头才真写
        if name in self.LEARN_CONFIRM:
            pr = self.learn_propose(name, args or {}, win)
            if pr.get('ok'):
                return {'ok': False, 'need_approve': True, 'token': pr['token'],
                        'summary': '已在聊天里摆好确认卡：%s。主人点「允许」才算做成，先别说已经办好了。' % pr.get('desc')}
            return pr
        # v157：学习类写入统一落到主窗，独立窗里的 Agent 也改同一份状态
        if win is not self._window and name in self.LEARN_TOOLS:
            _dbg(f'[learn] redirect tool {name} -> main window')
            win = self._window
        if win is None:
            return {'ok': False, 'summary': '主窗还没就绪'}
        payload = json.dumps({'name': name, 'args': args or {}}, ensure_ascii=False)
        js = 'window.__toolExec ? window.__toolExec(%s) : null' % json.dumps(payload)
        box = {}
        def work():
            try:
                box['v'] = win.evaluate_js(js)
                return
            except Exception as e:
                box['e'] = e

        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(25)
        if t.is_alive():
            return {'ok': False, 'summary': '工具「%s」超时没返回' % name}
        if 'e' in box:
            _dbg(f'[agent] tool {name!s} error {box['e']!r}')
            return {'ok': False, 'summary': f'工具执行出错：{str(box['e'])[:100]!s}'}
        v = box.get('v')
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except Exception:
                return {'ok': False, 'summary': str(v)[:160]}
        if isinstance(v, dict):
            return v
        if v is None:
            return {'ok': False, 'summary': '页面没有 __toolExec（版本太旧）'}
        return {'ok': bool(v), 'summary': str(v)[:160]}

    def _agent_event(self, ev, win=None):
        self._emit('window.__agentEvent && window.__agentEvent(%s)' % json.dumps(ev, ensure_ascii=False), win)

    BACKEND_TOOLS = {'dir_list', 'file_read', 'file_write', 'web_search', 'note_append'}
    def _web_search(self, args, cfg):
        import urllib.parse
        import urllib.request
        q = str(args.get('query') or '').strip()
        if not q:
            return {'ok': False, 'summary': '搜什么？关键词空着'}
        n = max(1, min(8, int(args.get('n') or 5)))
        base = str(cfg.get('searx') or '').strip().rstrip('/')
        items, why = [], ''
        if base:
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
        else:
            src = 'searx'
        items = [x for x in items if x.get('title')]
        if not items:
            return {'ok': False, 'summary': '没搜到结果'}
        return {'ok': True, 'summary': '搜到 %d 条' % len(items), 'data': {'query': q, 'items': items[:n], 'src': src}}

    def _tool_backend(self, name, args):
        cfg = files_cfg()
        try:
            if name == 'web_search':
                return self._web_search(args, cfg)
            if name == 'file_read':
                p = under_roots(args.get('path'), cfg)
                if not p:
                    return {'ok': False, 'summary': '这个路径不在白名单里，先去设置里加目录'}
                if not p.exists() or p.is_dir():
                    return {'ok': False, 'summary': '没有这个文件：%s' % p.name}
                if p.stat().st_size > 409600:
                    return {'ok': False, 'summary': '文件太大（%d KB），先挑小的' % (p.stat().st_size // 1024)}
                text = p.read_text(encoding='utf-8', errors='replace')
                return {'ok': True, 'summary': '读了 %s（%d 字）' % (p.name, len(text)), 'data': {'path': str(p), 'text': text[:6000]}}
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
                if cfg.get('autoApprove'):
                    return self._do_write(name, args, cfg)
                p = under_roots(args.get('path'), cfg) if name == 'file_write' else None
                if name == 'file_write' and not p:
                    return {'ok': False, 'summary': '这个路径不在白名单里，写不了'}
                desc = '写入 ' + str(p) if name == 'file_write' else '往笔记收件箱追加一条'
                token = 'ap%d' % int(time.time() * 1000)
                PENDING[token] = {'name': name, 'args': args, 'at': time.time(), 'desc': desc}
                self._agent_event({'type': 'approve', 'token': token, 'name': name, 'desc': desc})
                return {'ok': False, 'need_approve': True, 'token': token, 'summary': desc + '，等主人点头'}
        except Exception as e:
            _dbg(f'[tool] backend {name!s} fail {e!r}')
            return {'ok': False, 'summary': '工具出错：%s' % str(e)[:120]}
        return {'ok': False, 'summary': '没有这个工具：%s' % name}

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
        return {'ok': False, 'summary': '没有这个写操作'}

    def approve(self, token):
        item = PENDING.pop(str(token or ''), None)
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
        item = PENDING.pop(str(token or ''), None)
        if not item:
            return {'ok': False, 'err': '这条已经过期了'}
        self._agent_event({'type': 'note', 'text': '· 好，这次不写了'})
        return {'ok': True}

    def pending_list(self):
        now = time.time()
        for k in [k for k, v in list(PENDING.items()) if now - v['at'] > APPROVE_TTL]:
            PENDING.pop(k, None)
        return {'ok': True, 'items': [{'token': k, 'name': v['name'], 'desc': v['desc'], 'at': int(v['at'])} for k, v in PENDING.items()]}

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

    def _agent_say(self, text, win=None):
        '''把最终答复按块吐给页面，复用流式那套回调。'''

        text = str(text or '').strip()
        if not text:
            self._emit("window.__chatErr && window.__chatErr('接口没返回内容')", win)
            return
        i = 0
        while i < len(text):
            if self._agent_cancel:
                break
            piece = text[i:i + 24]
            i += 24
            self._emit('window.__chatChunk && window.__chatChunk(%s)' % json.dumps(piece), win)
            time.sleep(0.02)
        self._emit('window.__chatDone && window.__chatDone(%s)' % json.dumps(text), win)

    def _agent_bg_say(self, text, meta=None, win=None, ok=True):
        '''后台任务的结果：不走 typing/流式，直接落一条宠物消息 + 气泡。

        先把最终状态写进台账再发页面：页面没开也能查到这次到底成了没有。'''

        text = str(text or '').strip()
        meta = meta or {}
        if meta.get('run_id'):
            self._bg_finish(meta['run_id'], meta.get('attempt'), ok,
                            text if ok else '', '' if ok else text)
        if not text:
            return
        self._emit(f'window.__agentSay && window.__agentSay({json.dumps(text, ensure_ascii=False)!s}, {json.dumps(meta or {}, ensure_ascii=False)!s})', win)

    def _agent_worker(self, messages, base, key, model, cfg, bg=False, meta=None, target=None):
        url = base.rstrip('/')
        if not url.endswith('/chat/completions'):
            url = url + '/chat/completions'
        msgs = [dict(m) for m in messages]
        temp = float(cfg.get('temp') or 0.7)
        no_tools = False
        say = (lambda t: self._agent_bg_say(t, meta, target)) if bg else (lambda t: self._agent_say(t, target))
        ev = lambda e: self._agent_event(e, target)
        try:
            for step in range(AGENT_MAX_STEPS):
                if not bg and self._agent_cancel:
                    self._emit("window.__chatErr && window.__chatErr('停下了')", target)
                    return
                payload = {'model': model, 'messages': msgs, 'temperature': temp,
                           'max_tokens': int(cfg.get('max_tokens') or 2048), 'stream': False}
                if not no_tools:
                    try:
                        extra = PLUGIN_HOST.tool_specs() if PLUGIN_HOST else []
                    except Exception:
                        extra = []
                    payload['tools'] = AGENT_TOOLS + extra
                    payload['tool_choice'] = 'auto'
                try:
                    if bg:
                        _dbg('[agent] bg POST %s run=%s' % (url, (meta or {}).get('run_id')))
                    data = self._post_chat(url, key, payload)
                    if bg:
                        _dbg('[agent] bg resp %d' % len(json.dumps(data, ensure_ascii=False)))
                except Exception as e:
                    import urllib.error
                    if (not no_tools and isinstance(e, urllib.error.HTTPError)
                            and e.code in (400, 422)):
                        no_tools = True
                        ev({'type': 'note', 'text': '这个模型不支持工具调用，只能聊天'})
                        msgs = [{'role': 'system',
                                 'content': '你没有工具权限，只能用已知信息回答，别假装查过数据。'}] + msgs
                        continue
                    raise
                msg = (data.get('choices') or [{}])[0].get('message') or {}
                calls = msg.get('tool_calls') or []
                if not calls:
                    say(msg.get('content') or '')
                    return
                msgs.append({'role': 'assistant', 'content': msg.get('content') or '',
                             'tool_calls': calls})
                for call in calls:
                    fn = call.get('function') or {}
                    name = str(fn.get('name') or '')
                    raw = fn.get('arguments') or '{}'
                    try:
                        args = json.loads(raw) if isinstance(raw, str) else raw or {}
                    except Exception:
                        args = {}
                    ev({'type': 'tool_start', 'id': call.get('id') or name, 'name': name, 'args': args})
                    res = self._run_tool(name, args, target)
                    ev({'type': 'tool_result', 'id': call.get('id') or name, 'name': name,
                        'ok': bool(res.get('ok')), 'summary': str(res.get('summary') or '')[:120]})
                    msgs.append({'role': 'tool', 'tool_call_id': call.get('id') or name,
                                 'content': json.dumps(res, ensure_ascii=False)[:2000]})
            say('这一步有点绕，我先停一下。你告诉我先做哪件，我再接着弄。')
        except Exception as e:
            import urllib.error
            if isinstance(e, urllib.error.HTTPError):
                detail = ''
                try:
                    detail = e.read().decode('utf-8', 'replace')[:200]
                except Exception:
                    pass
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
                self._emit('window.__chatErr && window.__chatErr(%s)' % json.dumps(msg), target)
        finally:
            if bg:
                self._bg_busy = False
            else:
                self._agent_busy = False

    def mem_read(self):
        try:
            text = MEM_FILE.read_text(encoding='utf-8') if MEM_FILE.exists() else ''
            return {'ok': True, 'text': text, 'path': str(MEM_FILE)}
        except Exception as e:
            return {'ok': False, 'err': str(e)[:150], 'path': str(MEM_FILE)}

    def mem_write(self, text):
        try:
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

    def quit(self, from_closed=False):
        '''退出：托盘/按钮/关窗三条路都走这里，只跑一次。

        v140 修：以前关窗事件里再 destroy 一次会偶发崩（窗口已经被销毁，
        再调 destroy 在 pywebview 里可能直接触发进程异常）；托盘退出又会让
        closed 事件再进来一遍。用 _quitting 挡住重入，关窗路径直接收尾。'''
        global _QUITTING
        if getattr(self, '_quitting', False):
            return
        self._quitting = True
        _QUITTING = True
        try:
            if self._tray:
                self._tray.stop()
        except Exception:
            pass
        if from_closed:
            os._exit(0)
        # v141：独立聊天窗开着时只销毁主窗，pywebview 会等它一起关，进程就吊在那儿。
        # 先把聊天窗收掉，再兜一个 3 秒的硬退出，避免任何一路卡住。
        cw = getattr(self, '_chat_win', None)
        if cw is not None:
            try:
                cw.destroy()
            except Exception:
                pass
            self._chat_win = None
        try:
            t = threading.Timer(3.0, lambda: os._exit(0))
            t.daemon = True
            t.start()
        except Exception:
            pass
        try:
            self._window.destroy()
        except Exception:
            os._exit(0)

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

    def plugin_reload(self):
        '''改完插件文件后重扫一遍：先全停，再按勾选加载。'''

        if not PLUGIN_HOST:
            return {'ok': False, 'err': '插件宿主没起来'}
        for pid in list(PLUGIN_HOST.loaded):
            PLUGIN_HOST.unload(pid)
        PLUGIN_HOST.discover()
        PLUGIN_HOST.load_enabled()
        return PLUGIN_HOST.status()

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
        _SINGLE_MUTEX = k.CreateMutexW(None, False, "Global\\WhalePet_Single")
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
            if not dragging and (wpx < floor_w or hpx < floor_h):
                if is_topmost(hwnd) and user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TRANSPARENT:
                    set_clickthrough(hwnd, False)
                if not bad_size_since:
                    bad_size_since = now
                elif now - bad_size_since > 2:
                    _dbg(f'bad size {wpx!s}x{hpx!s} (floor {floor_w!s}x{floor_h!s}) -> restore')
                    app_api.fit_window(MINI_W if want_mini_now else FULL_W, MINI_H if want_mini_now else FULL_H)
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
    menu = pystray.Menu(pystray.MenuItem('显示', show, default=True), pystray.MenuItem('随手记', quick_note), pystray.MenuItem('切换置顶', toggle), pystray.MenuItem('开机自启', toggle_autostart, checked=(lambda item: autostart_enabled())), pystray.MenuItem('退出', quit_))
    app_api._tray = pystray.Icon('whalepet', image, '鲸鱼娘', menu)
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
            PLUGIN_HOST = PluginHost([_app_dir() / 'plugins', BASE / 'plugins'], _app_dir() / 'plugins.json', pet_eval=(lambda js: _eval_async(_WINDOW, js)), log=_dbg)
            PLUGIN_HOST.seed(BASE / 'plugins')
            PLUGIN_HOST.discover()
            PLUGIN_HOST.apply_defaults()
            PLUGIN_HOST.load_enabled()
            _dbg('[plugins] 发现 %d 个，启用 %d 个' % (len(PLUGIN_HOST.meta), len(PLUGIN_HOST.loaded)))
        except Exception as e:
            _dbg(f'[plugins] 宿主初始化失败 {e!r}')
            PLUGIN_HOST = None
    port = start_local_server()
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
    win = webview.create_window('鲸鱼娘', url='http://127.0.0.1:%d/index.html?v=%d' % (port, int(time.time())), js_api=app_api, width=w0, height=h0, x=x0, y=y0, frameless=True, easy_drag=False, transparent=True, shadow=False, background_color='#000000', on_top=True, resizable=True, min_size=(MINI_W, MINI_H))
    app_api._window = win
    _WINDOW = win
    app_api._state = st
    try:
        app_api._bridge_port = start_whu_bridge(app_api)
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
    if not os.environ.get('WHALEPET_NO_CT'):
        threading.Thread(target=clickthrough_loop, args=(app_api,), daemon=True).start()
    else:
        _dbg('clickthrough disabled by env')
    threading.Thread(target=follow_loop, args=(app_api,), daemon=True).start()
    webview.start(debug=False, gui='edgechromium', private_mode=False, storage_path=str(WV2_PROFILE))

if __name__ == '__main__':
    main()
