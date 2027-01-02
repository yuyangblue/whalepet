# -*- coding: utf-8 -*-
"""糯米 sidecar 的只读工具集（M1）。

只做**只读/查询**工具：学习查询、桌宠状态、文件读取/目录、文档解析、网页抓取。
不包含任何写操作、审批、UI 工具或插件工具（这些在 M2/M3/M4 里程碑）。

复用纯 Python 模块：doc_read（docx/xlsx 用 stdlib，pdf 需 pypdf）、study_hub、pet_hub。
文件访问沿用旧应用白名单：`%APPDATA%/WhalePet/files.json` 的 roots（默认 Documents/WhalePet + inbox）。
"""
from __future__ import annotations

import html
import json
import re
import secrets
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

try:
    from core import doc_read
except Exception:  # noqa: BLE001
    doc_read = None


def files_cfg(app_dir):
    cfg_path = Path(app_dir) / "files.json"
    data = {"roots": [], "searx": "http://127.0.0.1:8080",
            "deepseekSearch": True, "searchKey": "", "searchBase": ""}
    try:
        if cfg_path.exists():
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data.update({k: raw[k] for k in raw if k in data})
    except Exception:  # noqa: BLE001
        pass
    if not isinstance(data.get("roots"), list) or not data["roots"]:
        data["roots"] = [str(Path.home() / "Documents" / "WhalePet")]
    data["roots"] = [str(x).strip() for x in data["roots"] if str(x).strip()]
    inbox = str(Path.home() / "Documents" / "WhalePet" / "inbox")
    if inbox not in data["roots"]:
        data["roots"].append(inbox)
    return data


def under_roots(path, cfg):
    raw = str(path or "").strip().strip('"')
    if not raw:
        return None
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = Path(cfg["roots"][0]).expanduser() / p
    try:
        rp = p.resolve()
    except Exception:  # noqa: BLE001
        return None
    for root in cfg["roots"]:
        try:
            rr = Path(root).expanduser().resolve()
        except Exception:  # noqa: BLE001
            continue
        if rp == rr or rr in rp.parents:
            return rp
    return None


def _strip_html(text):
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"[ \t\r\f\v]+", " ", text)


TOOL_SPECS = [
    {"type": "function", "function": {"name": "todo_list", "description": "查看待办。用户问「我还有什么事/今天要做什么」时用。", "parameters": {"type": "object", "properties": {"scope": {"type": "string", "enum": ["today", "undone", "all"], "description": "today 只看今天，undone 看所有没做完的，all 看全部"}}}}},
    {"type": "function", "function": {"name": "day_brief", "description": "汇总今天：待办、倒数日、课表、打卡完成情况。用户问今天安排时先调这个。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "checkin_list", "description": "看有哪些打卡任务、今天打卡了没有，以及订好的计划步骤和今天做到哪一步（只读查询）。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "checkin_detail", "description": "看某个打卡任务的详情：要求、提醒时间、连续/累计天数、订好的计划步骤和每天的步骤完成进度、历史记录（只读查询）。", "parameters": {"type": "object", "properties": {"id": {"type": "string", "description": "打卡任务 id，可空"}, "keyword": {"type": "string", "description": "打卡任务名字/关键词，可空"}}}}},
    {"type": "function", "function": {"name": "goal_list", "description": "看现在有哪些目标、各自进展到哪。", "parameters": {"type": "object", "properties": {"status": {"type": "string", "enum": ["active", "done", "all"]}}}}},
    {"type": "function", "function": {"name": "mistake_list", "description": "看错题/需要复习的题。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "course_list", "description": "看课表/课程。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "due_list", "description": "看倒数日/临近截止。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "daylog_list", "description": "看每日学习自述/日志。", "parameters": {"type": "object", "properties": {"scope": {"type": "string", "description": "如 week"}}}}},
    {"type": "function", "function": {"name": "focus_status", "description": "看当前专注是否在跑及最近专注记录。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "pet_state", "description": "看它自己的状态：心情、好感、当前专注是否在跑。", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "file_read", "description": "读白名单目录里的文本文件（txt/md/py/json 这种）；pdf/docx/xlsx 也可。", "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "绝对路径，或相对笔记库的路径"}, "start": {"type": "integer", "description": "起始行，可空"}, "end": {"type": "integer", "description": "结束行，可空"}, "max_chars": {"type": "integer", "description": "最多返回多少字，默认 6000"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "dir_list", "description": "看白名单目录里有哪些文件。", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "web_fetch", "description": "打开一个网页链接读正文（只支持 http/https）。", "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "max_chars": {"type": "integer", "description": "默认 6000，范围 1000-12000"}}, "required": ["url"]}}},
    {"type": "function", "function": {"name": "web_search", "description": "上网搜（SearXNG，失败自动回退 Bing/DuckDuckGo）。讲最新的、不确定的、要查资料的才用；需要读正文时把 read 设为 1-3。", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "n": {"type": "integer", "description": "要几条，默认 5，最多 8"}, "read": {"type": "integer", "description": "顺手读前几条正文，0-3，默认 0"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "note_append", "description": "往 Obsidian 笔记库收件箱追加一条笔记（不覆盖原文件，需要主人确认）。", "parameters": {"type": "object", "properties": {"text": {"type": "string", "description": "要记的内容，markdown"}, "title": {"type": "string", "description": "标题日期之外的短名，可空"}}, "required": ["text"]}}},
    {"type": "function", "function": {"name": "todo_add", "description": "新增一条待办（需要主人确认后才写入）。用户说「记一下/别忘了」时用。", "parameters": {"type": "object", "properties": {"text": {"type": "string", "description": "待办内容"}, "date": {"type": "string", "description": "日期 YYYY-MM-DD，可空"}, "at": {"type": "string", "description": "HH:MM，可空"}}, "required": ["text"]}}},
    {"type": "function", "function": {"name": "file_write", "description": "把一个文本文件写到白名单目录（会覆盖，需要主人确认）。", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "text": {"type": "string"}}, "required": ["path", "text"]}}},
    {"type": "function", "function": {"name": "todo_done", "description": "把某条待办标记完成（需确认，按关键词匹配）。", "parameters": {"type": "object", "properties": {"keyword": {"type": "string"}}, "required": ["keyword"]}}},
    {"type": "function", "function": {"name": "todo_delete", "description": "删掉某条待办（需确认，只有用户明确说删才用）。", "parameters": {"type": "object", "properties": {"keyword": {"type": "string"}}, "required": ["keyword"]}}},
    {"type": "function", "function": {"name": "due_add", "description": "加一个倒数日（需确认）。", "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["name", "date"]}}},
    {"type": "function", "function": {"name": "checkin_mark", "description": "给某个打卡任务打今天的卡（需确认，按关键词）。", "parameters": {"type": "object", "properties": {"keyword": {"type": "string"}}, "required": ["keyword"]}}},
    {"type": "function", "function": {"name": "focus_start", "description": "开始一轮专注（需确认）。", "parameters": {"type": "object", "properties": {"minutes": {"type": "integer", "description": "默认25"}, "task": {"type": "string", "description": "要做的待办名，可空"}}}}},
    {"type": "function", "function": {"name": "focus_end", "description": "结束当前专注（需确认）。", "parameters": {"type": "object", "properties": {}}}},
]


# 与内置工具重复、或价值不高的插件工具不再暴露给模型（减少工具数量、避免重复选择）。
HIDDEN_PLUGIN_TOOLS = {
    "px_web_get", "px_web_search",
    "px_fs_list", "px_fs_read", "px_fs_write", "px_fs_info",
}

# 只读查询类插件工具直接执行，不需要主人逐条确认（签到本身每天会自动跑，口头让它查/领也直接放行）。
PLUGIN_AUTO_TOOLS = {
    "px_ai_checkin_run", "px_ai_checkin_last",
    "px_qq_status", "px_qq_friends", "px_qq_groups", "px_qq_history",
    "px_qq_summary_new", "px_qq_qzone", "px_qq_qzone_friends",
    "px_qq_sticker_list",
    "px_app_windows", "px_clip_get", "px_fs_find",
    "px_git_status", "px_git_log", "px_git_diff", "px_mail_check",
    "px_shot", "px_shot_see", "px_shot_ocr",
    "px_sys_info", "px_sys_procs",
}

class ToolRunner:
    def __init__(self, app_dir, token, study_hub=None, pet_hub=None, plugin_host=None):
        self.app_dir = Path(app_dir)
        self.token = str(token or "")
        self.study_hub = study_hub
        self.pet_hub = pet_hub
        self.plugin_host = plugin_host
        self.cfg = files_cfg(app_dir)

    def specs(self):
        specs = list(TOOL_SPECS)
        if self.plugin_host is not None:
            try:
                for spec in self.plugin_host.tool_specs():
                    name = ((spec or {}).get("function") or {}).get("name") or ""
                    if name in HIDDEN_PLUGIN_TOOLS:
                        continue
                    specs.append(spec)
            except Exception:  # noqa: BLE001
                pass
        return specs

    def has(self, name):
        if any(spec["function"]["name"] == name for spec in TOOL_SPECS):
            return True
        if name in HIDDEN_PLUGIN_TOOLS:
            return False
        if self.plugin_host is not None:
            try:
                return bool(self.plugin_host.has_tool(name))
            except Exception:  # noqa: BLE001
                return False
        return False

    def _study(self, path, query=None):
        if self.study_hub is None:
            return {"ok": False, "summary": "学习库未连接"}
        status, _ctype, body = self.study_hub.handle(
            "GET", path, headers={"X-Study-Token": self.token}, query=query or {})
        try:
            data = json.loads(body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body)
        except Exception:  # noqa: BLE001
            return {"ok": False, "summary": "学习库返回异常"}
        if status != 200:
            return {"ok": False, "summary": "学习库查询失败（%s）" % status}
        return {"ok": True, "summary": "已读取", "data": data}

    def _file_read(self, args):
        cfg = self.cfg
        p = under_roots(args.get("path"), cfg)
        if not p:
            return {"ok": False, "summary": "这个路径不在白名单里，先去设置里加目录"}
        if not p.exists() or p.is_dir():
            return {"ok": False, "summary": "没有这个文件：%s" % p.name}
        size = p.stat().st_size
        start = int(args.get("start") or 0)
        end = int(args.get("end") or 0)
        cap = max(1000, min(12000, int(args.get("max_chars") or 6000)))
        if size > 8 * 1024 * 1024:
            return {"ok": False, "summary": "文件太大（%d KB），先挑要读的一段" % (size // 1024)}
        if p.suffix.lower() in (".pdf", ".docx", ".xlsx"):
            if doc_read is None:
                return {"ok": False, "summary": "这个版本没带文档解析"}
            got = doc_read.read_any(p, cap, start or 1, end or 0)
            if got.get("err"):
                return {"ok": False, "summary": got["err"]}
            return {"ok": True, "summary": "读了 %s（%d 字）" % (p.name, got.get("chars") or 0),
                    "data": {"path": str(p), "text": got.get("text") or "", "chars": got.get("chars") or 0}}
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        total = len(lines)
        a = start if start > 0 else 1
        b = end if end > 0 else total
        a = max(1, min(a, max(1, total)))
        b = max(a, min(b, total))
        picked = "\n".join(lines[a - 1:b])
        return {"ok": True, "summary": "读了 %s 第 %d-%d 行（共 %d 行）" % (p.name, a, b, total),
                "data": {"path": str(p), "text": picked[:cap], "total_lines": total}}

    def _dir_list(self, args):
        p = under_roots(args.get("path"), self.cfg)
        if not p:
            return {"ok": False, "summary": "这个路径不在白名单里"}
        if not (p.exists() and p.is_dir()):
            return {"ok": False, "summary": "没有这个目录：%s" % p.name}
        items = []
        for x in sorted(p.iterdir(), key=lambda z: (not z.is_dir(), z.name.lower()))[:40]:
            items.append({"name": x.name, "dir": x.is_dir(), "kb": 0 if x.is_dir() else max(1, x.stat().st_size // 1024)})
        return {"ok": True, "summary": "%s 里 %d 项" % (p.name, len(items)), "data": {"path": str(p), "items": items}}

    def _doc(self, name, args):
        if doc_read is None:
            return {"ok": False, "summary": "这个版本没带文档解析"}
        raw = str(args.get("path") or "").strip()
        p = Path(raw).expanduser()
        if not p.is_absolute():
            p = under_roots(raw, self.cfg) or p
        if not p.is_file():
            return {"ok": False, "summary": "没有这个文件：%s" % p}
        cap = max(1000, min(20000, int(args.get("max_chars") or 12000)))
        if name == "pdf_text":
            got = doc_read.read_pdf(p, cap, int(args.get("start") or 1), int(args.get("end") or 0))
        elif name == "docx_text":
            got = doc_read.read_docx(p, cap)
        else:
            got = doc_read.read_xlsx(p, cap, str(args.get("sheet") or ""), int(args.get("max_rows") or 200))
        if got.get("err"):
            return {"ok": False, "summary": got["err"]}
        return {"ok": True, "summary": "读了 %s（%d 字）" % (p.name, got.get("chars") or 0),
                "data": {"path": str(p), "text": got.get("text") or "", "chars": got.get("chars") or 0}}

    def _web_fetch(self, args):
        url = str(args.get("url") or "").strip()
        if not (url.startswith("http://") or url.startswith("https://")):
            return {"ok": False, "summary": "只支持 http/https 链接"}
        cap = max(1000, min(12000, int(args.get("max_chars") or 6000)))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 WhalePet"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read(2_000_000)
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "summary": "打开失败：%s" % str(exc)[:120]}
        text = _strip_html(raw.decode("utf-8", "replace"))
        return {"ok": True, "summary": "读了网页（%d 字）" % len(text),
                "data": {"url": url, "text": text[:cap]}}

    def _searx(self, query, n, base):
        url = base.rstrip("/") + "/search?" + urllib.parse.urlencode(
            {"q": query, "format": "json", "language": "zh-CN", "safesearch": 1})
        req = urllib.request.Request(url, headers={"User-Agent": "WhalePet/0.1.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
        out = []
        for x in (data.get("results") or [])[:n]:
            title = html.unescape(str(x.get("title") or "")).strip()[:120]
            link = str(x.get("url") or "").strip()[:300]
            if title and link.startswith(("http://", "https://")):
                out.append({"title": title, "url": link,
                            "snippet": html.unescape(str(x.get("content") or "")).strip()[:300]})
        return out

    def _bing(self, query, n):
        url = "https://www.bing.com/search?" + urllib.parse.urlencode({"q": query, "count": n})
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 WhalePet"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read(1_500_000).decode("utf-8", "replace")
        out = []
        for block in re.findall(r'<li class="b_algo".*?</li>', raw, re.S)[:n]:
            m = re.search(r'<h2[^>]*>\s*<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
            if not m:
                continue
            link = html.unescape(m.group(1))
            title = re.sub(r"<[^>]+>", "", m.group(2)).strip()[:120]
            snip = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
            snippet = html.unescape(re.sub(r"<[^>]+>", "", snip.group(1))).strip()[:300] if snip else ""
            if title and link.startswith(("http://", "https://")):
                out.append({"title": title, "url": link, "snippet": snippet})
        return out

    def _ddg(self, query, n):
        url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 WhalePet"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read(1_500_000).decode("utf-8", "replace")
        out = []
        for block in re.findall(r'class="result results_links".*?</div>\s*</div>', raw, re.S)[:n]:
            m = re.search(r'class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
            if not m:
                continue
            link = html.unescape(m.group(1))
            title = re.sub(r"<[^>]+>", "", m.group(2)).strip()[:120]
            snip = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', block, re.S)
            snippet = html.unescape(re.sub(r"<[^>]+>", "", snip.group(1))).strip()[:300] if snip else ""
            if title and link.startswith(("http://", "https://")):
                out.append({"title": title, "url": link, "snippet": snippet})
        return out

    def _web_search(self, args):
        query = str(args.get("query") or "").strip()
        if not query:
            return {"ok": False, "summary": "搜什么？关键词空着"}
        try:
            n = max(1, min(8, int(args.get("n") or 5)))
            read_n = max(0, min(3, int(args.get("read") or 0)))
        except (TypeError, ValueError):
            n, read_n = 5, 0
        cfg = self.cfg
        items, src, last_err = [], "", ""
        base = str(cfg.get("searx") or "").strip().rstrip("/")
        for name, fn in (("searx", lambda: self._searx(query, n, base) if base else []),
                         ("bing", lambda: self._bing(query, n)),
                         ("ddg", lambda: self._ddg(query, n))):
            try:
                got = fn()
                if got:
                    items, src = got, name
                    break
            except Exception as exc:  # noqa: BLE001
                last_err = str(exc)[:80]
        if not items:
            return {"ok": False, "summary": "搜不到结果（%s）" % (last_err or "全部来源失败")}
        seen, uniq = set(), []
        for x in items:
            key = x["url"].split("#")[0].rstrip("/").lower()
            if key and key not in seen:
                seen.add(key)
                uniq.append(x)
        items = uniq[:n]
        for x in items[:read_n]:
            got = self._web_fetch({"url": x["url"], "max_chars": 1500})
            if got.get("ok"):
                x["page"] = got["data"]["text"][:1500]
        return {"ok": True, "summary": "搜到 %d 条（%s）" % (len(items), src),
                "data": {"query": query, "source": src, "items": items}}

    def _note_inbox(self):
        roots = self.cfg.get("roots") or []
        if not roots:
            return Path.home() / "Documents" / "WhalePet" / "inbox"
        # 第一个授权目录优先，避免自动追加的默认 inbox 抢先写入。
        return Path(roots[0]) / "inbox"

    def _note_append(self, args):
        text = str(args.get("text") or "").strip()
        if not text:
            return {"ok": False, "summary": "笔记内容为空"}
        title = re.sub(r'[\\/:*?"<>|\r\n]+', "-", str(args.get("title") or "").strip())[:60]
        inbox = self._note_inbox()
        try:
            inbox.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
            name = "%s %s.md" % (datetime.now().strftime("%Y-%m-%d"), title or "随手记")
            path = inbox / name
            with path.open("a", encoding="utf-8") as handle:
                handle.write("\n\n## %s%s\n\n%s\n" % (stamp, (" · " + title) if title else "", text[:20000]))
            return {"ok": True, "summary": "已追加到收件箱：%s" % path.name,
                    "data": {"path": str(path)}}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "summary": "写笔记失败：%s" % str(exc)[:120]}

    def run(self, name, args):
        args = args if isinstance(args, dict) else {}
        try:
            if name == "todo_list":
                return self._study("/api/study/todo", {"scope": args.get("scope") or "undone"})
            if name == "day_brief":
                return self._study("/api/study/today")
            if name == "checkin_list":
                return self._study("/api/study/checkin")
            if name == "checkin_detail":
                query = {}
                if str(args.get("id") or "").strip():
                    query["id"] = str(args.get("id")).strip()
                elif str(args.get("keyword") or "").strip():
                    query["keyword"] = str(args.get("keyword")).strip()
                return self._study("/api/study/checkin/detail", query)
            if name == "goal_list":
                return self._study("/api/study/goal", {"status": args.get("status") or "active"})
            if name == "mistake_list":
                return self._study("/api/study/mistake")
            if name == "course_list":
                return self._study("/api/study/course")
            if name == "due_list":
                return self._study("/api/study/due")
            if name == "daylog_list":
                return self._study("/api/study/daylog", {"scope": args.get("scope") or "week"})
            if name == "focus_status":
                return self._study("/api/study/focus")
            if name == "pet_state":
                if self.pet_hub is None:
                    return {"ok": False, "summary": "桌宠状态未连接"}
                status, _c, body = self.pet_hub.handle("GET", "/api/pet/status", headers={"X-Study-Token": self.token})
                try:
                    data = json.loads(body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body)
                except Exception:  # noqa: BLE001
                    return {"ok": False, "summary": "桌宠状态返回异常"}
                return {"ok": True, "summary": "已读取桌宠状态", "data": data}
            if name == "file_read":
                return self._file_read(args)
            if name == "dir_list":
                return self._dir_list(args)
            if name in ("pdf_text", "docx_text", "xlsx_text"):
                return self._doc(name, args)
            if name == "web_fetch":
                return self._web_fetch(args)
            if name == "web_search":
                return self._web_search(args)
            if name == "note_append":
                return {"ok": False, "need_approve": True, "builtin": True,
                        "summary": "将追加一条收件箱笔记，需要你确认后才会写入"}
            if name in ("todo_add", "file_write", "todo_done", "todo_delete",
                        "due_add", "checkin_mark", "focus_start", "focus_end"):
                return {"ok": False, "need_approve": True, "builtin": True,
                        "summary": "将执行「%s」，需要你确认后才会写入" % name}
            if self.plugin_host is not None and self.plugin_host.has_tool(name):
                if name in HIDDEN_PLUGIN_TOOLS:
                    return {"ok": False, "summary": "这个工具已精简移除：%s（请改用内置同名工具）" % name}
                if name in PLUGIN_AUTO_TOOLS:
                    return self.exec_plugin(name, args)
                # 其余插件工具（发送消息/写文件/执行命令等副作用）不直接执行，
                # 统一返回 need_approve，由用户确认后再走审批通道执行。
                return {"ok": False, "need_approve": True,
                        "summary": "「%s」是插件操作，需要你确认后才能执行" % name}
            return {"ok": False, "summary": "未知工具：%s" % name}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "summary": str(exc)[:160]}

    def exec_plugin(self, name, args):
        """审批通过后执行插件工具（绕过 need_approve 护栏）。"""
        if self.plugin_host is not None and self.plugin_host.has_tool(name):
            res = self.plugin_host.call_tool(name, args if isinstance(args, dict) else {}) or {}
            return {"ok": bool(res.get("ok")), "summary": res.get("summary") or "", "data": res.get("data")}
        return {"ok": False, "summary": "未知插件工具：%s" % name}

    def exec_action(self, name, args):
        """审批通过后执行内置写工具（todo_add/file_write）或插件工具。"""
        args = args if isinstance(args, dict) else {}
        if name == "todo_add":
            if self.study_hub is None:
                return {"ok": False, "summary": "学习库未连接"}
            op = {"kind": "todo_add", "text": str(args.get("text") or "").strip(),
                  "date": str(args.get("date") or ""), "at": str(args.get("at") or ""),
                  "op_id": "agent:" + secrets.token_hex(8)}
            if not op["text"]:
                return {"ok": False, "summary": "待办内容为空"}
            result = self.study_hub.dsvc.apply(op) or {}
            if result.get("ok"):
                return {"ok": True, "summary": "已记下待办：" + op["text"]}
            return {"ok": False, "summary": result.get("err") or result.get("summary") or "添加失败"}
        if name == "file_write":
            target = under_roots(args.get("path"), self.cfg)
            if not target:
                return {"ok": False, "summary": "这个路径不在白名单里，先去设置里加目录"}
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(str(args.get("text") or ""), encoding="utf-8")
                return {"ok": True, "summary": "已写入 %s" % target.name}
            except Exception as exc:  # noqa: BLE001
                return {"ok": False, "summary": str(exc)[:160]}
        if name == "note_append":
            return self._note_append(args)
        if name in ("todo_done", "todo_delete", "due_add", "checkin_mark", "focus_start", "focus_end"):
            if self.study_hub is None:
                return {"ok": False, "summary": "学习库未连接"}
            op = {"kind": name, "op_id": "agent:" + secrets.token_hex(8)}
            if name == "due_add":
                op["name"] = str(args.get("name") or "").strip()
                op["date"] = str(args.get("date") or "")
            elif name == "focus_start":
                try:
                    op["minutes"] = int(args.get("minutes") or 25)
                except Exception:  # noqa: BLE001
                    op["minutes"] = 25
                op["task"] = str(args.get("task") or "")
            elif name != "focus_end":
                op["keyword"] = str(args.get("keyword") or "").strip()
            result = self.study_hub.dsvc.apply(op) or {}
            if result.get("ok"):
                return {"ok": True, "summary": result.get("summary") or "已执行"}
            return {"ok": False, "summary": result.get("err") or result.get("summary") or "执行失败"}
        return self.exec_plugin(name, args)
