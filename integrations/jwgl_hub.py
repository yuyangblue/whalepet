# -*- coding: utf-8 -*-
"""教务自动登录抓取（Tauri 独立 Webview 版）。

旧版 pywebview 窗改为 Tauri 的 `jwgl-login` WebviewWindow：
前端负责打开登录窗并调用 `jwgl_eval` 执行下面的查询/读表脚本，
本模块负责状态记录、脚本分发、结果清洗与课程落库。

用户自己在 Webview 里登录（含滑块验证），服务端不保存密码、不绕验证码。
"""
from __future__ import annotations

import json
import os
import secrets
import threading
import time
from pathlib import Path

JWGL_HOME = os.environ.get("WHALEPET_JWGL_HOME") or "https://jwgl.whu.edu.cn/"
JWGL_KB_URLS = [
    os.environ.get("WHALEPET_JWGL_KB")
    or "https://jwgl.whu.edu.cn/kbcx/xskbcx_cxXskbcxIndex.html?gnmkdm=N2151&layout=default",
    "https://jwgl.whu.edu.cn/jwglxt/kbcx/xskbcx_cxXskbcxIndex.html?gnmkdm=N2151&layout=default",
]

_WHU_SCRAPE_JS = '\n(function () {\n  var result = { term: {}, items: [], rows: 0, hasPw: false, reason: \'table-not-found\' };\n  try {\n  if (location.hostname !== \'jwgl.whu.edu.cn\' && location.hostname !== \'127.0.0.1\' && location.hostname !== \'localhost\') {\n    result.reason = \'off-page\';\n    return result;\n  }\n  if (location.hostname === \'jwgl.whu.edu.cn\' && !/\\/kbcx\\/xskbcx_cxXskbcxIndex\\.html$/i.test(location.pathname)) {\n    result.reason = \'off-page\';\n    return result;\n  }\n  function text(el) {\n    if (!el) return \'\';\n    var s = el.innerText || el.textContent || \'\';\n    return (\'\' + s).replace(/\\u00a0/g, \' \').trim();\n  }\n  function compact(s) { return (\'\' + (s || \'\')).replace(/\\s+/g, \'\'); }\n  // 站点自己的 jQuery 扩展会把手写的回调换成 (值, 下标, 数组) 甚至传进数字，\n  // 所以这里绝不能假设拿到的是 DOM 节点——之前 getClientRects 直接抛 TypeError，\n  // 整个读表脚本每次都崩，界面就一直停在“等待”。\n  function visible(el) {\n    if (!el || typeof el.getClientRects !== \'function\') return false;\n    try { return el.getClientRects().length > 0; } catch (e) { return false; }\n  }\n  function asArray(nodes) { return Array.prototype.slice.call(nodes || []); }\n  function firstLine(s) {\n    var lines = (\'\' + (s || \'\')).split(/\\n/);\n    for (var i = 0; i < lines.length; i++) {\n      var t = lines[i].trim();\n      if (t) return t;\n    }\n    return \'\';\n  }\n  function hasItem(items, test) {\n    for (var i = 0; i < items.length; i++) { if (test(items[i])) return true; }\n    return false;\n  }\n  var days = { \'一\': 1, \'二\': 2, \'三\': 3, \'四\': 4, \'五\': 5, \'六\': 6, \'日\': 7, \'天\': 7 };\n  var dayPattern = /^(?:星期|周)([一二三四五六日天])$/;\n  var periodPattern = /^(?:第)?(\\d{1,2})(?:\\s*[-–—～~至]\\s*(\\d{1,2}))?节?$/;\n  var fields = /上课地点|教室|周数|周次|教师|任课教师|教学班组成|教学班|选课备注|学分|重修标记/g;\n  function period(s) {\n    var m = compact(s).match(periodPattern);\n    if (!m) return \'\';\n    var start = +m[1], end = m[2] ? +m[2] : start;\n    return start > 0 && end >= start && end <= 15 ? (start === end ? String(start) : start + \'-\' + end) : \'\';\n  }\n  function getTerm(doc) {\n    var y = doc.querySelector(\'#xnm\'), h = doc.querySelector(\'#xqm\'), year = \'\', half = \'\';\n    if (y && y.options && y.selectedIndex >= 0) {\n      year = compact(text(y.options[y.selectedIndex]));\n      if (/^20\\d\\d$/.test(year)) year = year + \'-\' + (+year + 1);\n    }\n    if (h && h.options && h.selectedIndex >= 0) {\n      var selected = compact(text(h.options[h.selectedIndex]));\n      var selectedHalf = selected.match(/^(?:第)?([一二三1-3])(?:学期)?$/);\n      if (selectedHalf) half = selectedHalf[1];\n    }\n    function semester(s) { return ({ \'一\': \'1\', \'二\': \'2\', \'三\': \'3\' })[s] || s; }\n    half = semester(half);\n    var shown = text(doc.body).match(/(20\\d\\d)\\s*[-–—]\\s*(20\\d\\d)\\s*学年\\s*第?\\s*([一二三1-3])\\s*学期/);\n    var stale = false;\n    if (shown) {\n      var shownYear = shown[1] + \'-\' + shown[2], shownHalf = semester(shown[3]);\n      stale = !!((year && year !== shownYear) || (half && half !== shownHalf));\n      year = shownYear;\n      half = shownHalf;\n    }\n    return { year: year, half: half, label: (year ? year + \' 学年 \' : \'\') + (half ? \'第 \' + half + \' 学期\' : \'\'), stale: stale };\n  }\n  function identify(rows) {\n    for (var i = 0; i < Math.min(rows.length, 8); i++) {\n      var raw = rows[i].cells || [], headers = [];\n      for (var h = 0; h < raw.length; h++) headers.push(compact(text(raw[h])));\n      var day = headers.indexOf(\'星期\'), time = headers.indexOf(\'节次\'), course = headers.indexOf(\'课表信息\');\n      if (time < 0) continue;\n      if (day >= 0 && course >= 0) return { kind: \'list\', header: i, day: day, time: time, course: course };\n      course = headers.indexOf(\'课程名称\');\n      if (course >= 0) return { kind: \'split\', header: i, day: day, time: time, course: course,\n        week: headers.indexOf(\'周次\'), place: headers.indexOf(\'上课地点\') };\n    }\n    return null;\n  }\n  function courseItem(name, day, time, weeks, place, adjust) {\n    name = name.replace(/^\\s*(?:【调课?】|\\[调课?\\]|（调课?）|\\(调课?\\))\\s*/, \'\').trim();\n    if (!name || name.length > 100 || /^(其[它他]课程|课表信息|暂无课程)$/.test(name)) return null;\n    return { name: name, day: day || 0, periodText: time, weekText: compact(weeks), place: place.trim(),\n      adjust: adjust, noTime: !time };\n  }\n  function parseInfo(cell, day, time) {\n    var value = text(cell);\n    var label = new RegExp(\'(\' + fields.source + \')\\\\s*[:：]\', \'g\'), parts = [], m;\n    while ((m = label.exec(value))) parts.push({ name: m[1], start: m.index, end: label.lastIndex });\n    if (!parts.length || !day || !time) return null;\n    var name = firstLine(value.slice(0, parts[0].start));\n    var weeks = \'\', place = \'\';\n    parts.forEach(function (p, i) {\n      var content = value.slice(p.end, parts[i + 1] ? parts[i + 1].start : value.length).trim();\n      if (p.name === \'周数\' || p.name === \'周次\') weeks = content;\n      if (p.name === \'上课地点\' || p.name === \'教室\') place = content;\n    });\n    return courseItem(name, day, time, weeks, place, /^(?:【调课?】|\\[调课?\\]|（调课?）|\\(调课?\\))/.test(name));\n  }\n  function otherCourses(el, items) {\n    var m = text(el).match(/^其[它他]课程\\s*[:：]\\s*([^]*?)(?:\\n(?=星期\\s*(?:\\n|节次))|$)/);\n    if (!m) return;\n    m[1].split(/[;；]/).forEach(function (segment) {\n      var course = segment.trim().match(/^(.+?)[（(]\\s*无时间(?:\\s*无地点)?\\s*[）)]/);\n      if (!course) return;\n      var item = courseItem(course[1], 0, \'\', \'\', \'\', false);\n      if (item && !hasItem(items, function (old) { return old.noTime && old.name === item.name; })) items.push(item);\n    });\n  }\n  var documents = [document], table = null, rows = [], shape = null, targetDoc = document;\n  for (var d = 0; d < documents.length && d < 12 && !table; d++) {\n    var doc = documents[d];\n    asArray(doc.querySelectorAll(\'iframe,frame\')).forEach(function (frame) {\n      try {\n        if (visible(frame) && frame.contentDocument && documents.indexOf(frame.contentDocument) < 0) documents.push(frame.contentDocument);\n      } catch (ignored) {}\n    });\n    result.hasPw = result.hasPw || !!doc.querySelector(\'input[type=password]\');\n    var tables = asArray(doc.querySelectorAll(\'table\'));\n    for (var t = 0; t < tables.length; t++) {\n      if (!visible(tables[t])) continue;\n      var subRows = asArray(tables[t].rows), found = identify(subRows);\n      if (found) { table = tables[t]; rows = subRows; shape = found; targetDoc = doc; break; }\n    }\n  }\n  // 表格模式兜底：查询后站点可能停在「表格」视图，列表是空的（或根本没有三列表头），\n  // 但每个格子 td[id=星期-节次] 里都挂着课。按格子 id 反推星期和节次。\n  function parseGrid(doc, items) {\n    var cellPattern = /^([1-7])-(\\d{1,2})$/;\n    asArray(doc.querySelectorAll("table[id^=\'kbgrid_table\'], table.timetable1, .timetable")).forEach(function (grid) {\n      if (!visible(grid)) return;\n      asArray(grid.querySelectorAll(\'td\')).forEach(function (cell) {\n        var m = (cell.id || \'\').match(cellPattern);\n        if (!m) return;\n        var base = +m[2], span = Math.max(1, parseInt(cell.getAttribute(\'rowspan\') || \'1\', 10) || 1);\n        var slot = base + \'-\' + (base + span - 1);\n        var holds = asArray(cell.querySelectorAll(\'.timetable_con, .course-item, .kb-course\'));\n        if (!holds.length) holds = [cell];\n        holds.forEach(function (node) {\n          if (!/(?:周数|周次)\\s*[:：]/.test(text(node))) return;\n          var entry = parseInfo(node, +m[1], slot);\n          if (entry && !hasItem(items, function (old) {\n            return old.name === entry.name && old.day === entry.day && old.periodText === entry.periodText;\n          })) items.push(entry);\n        });\n      });\n    });\n    return items.length;\n  }\n  if (!table) {\n    var gridDocs = documents.length ? documents : [document];\n    for (var gd = 0; gd < gridDocs.length; gd++) {\n      if (parseGrid(gridDocs[gd], result.items)) break;\n    }\n    if (result.items.length) {\n      result.term = getTerm(document);\n      result.reason = \'ok-grid\';\n    } else {\n      result.reason = \'table-not-found\';\n    }\n    return result;\n  }\n  result.term = getTerm(targetDoc);\n  if (!result.term.year && targetDoc !== document) result.term = getTerm(document);\n  result.rows = rows.length;\n  if (result.term.stale) { result.reason = \'stale-term\'; return result; }\n  var day = 0, lastSlot = \'\';\n  rows.slice(shape.header + 1).forEach(function (row) {\n    if (!visible(row)) return;\n    var cells = asArray(row.cells);\n    if (!cells.length) return;\n    // School layouts use a merged weekday cell. Subsequent rows therefore omit that cell.\n    var first = compact(text(cells[0])).match(dayPattern), offset = 0, item = null;\n    if (first) { day = days[first[1]]; offset = 1; }\n    if (shape.kind === \'list\') {\n      // 同节次合并的第二门课：整行只有一个「课程详情」格，节次沿用上一行\n      if (cells.length === offset + 1) {\n        var only = cells[offset];\n        if (/(?:周数|周次)\\s*[:：]/.test(text(only)) && lastSlot) {\n          var merged = parseInfo(only, day, lastSlot);\n          if (merged) result.items.push(merged);\n        } else {\n          otherCourses(row, result.items);\n        }\n        return;\n      }\n      if (cells.length < offset + 2) { otherCourses(row, result.items); return; }\n      var slot = period(text(cells[offset]));\n      if (slot) lastSlot = slot;\n      var details = cells[offset + 1];\n      var containers = [], allCons = asArray(details.querySelectorAll(\'.timetable_con, .course-item, .kb-course\'));\n      for (var ci = 0; ci < allCons.length; ci++) {\n        if (visible(allCons[ci]) && /(?:周数|周次)\\s*[:：]/.test(text(allCons[ci]))) containers.push(allCons[ci]);\n      }\n      if (containers.length) {\n        containers.forEach(function (node) {\n          var nested = false;\n          for (var k = 0; k < containers.length; k++) {\n            if (containers[k] !== node && node.contains(containers[k])) { nested = true; break; }\n          }\n          if (nested) return;\n          var entry = parseInfo(node, day, slot);\n          if (entry) result.items.push(entry);\n        });\n        return;\n      }\n      item = parseInfo(details, day, slot);\n    } else {\n      var name = text(cells[shape.course + offset]);\n      item = courseItem(name, day, period(text(cells[shape.time + offset])),\n        text(cells[shape.week + offset]), text(cells[shape.place + offset]), /^(?:【调课?】|\\[调课?\\]|（调课）)/.test(name));\n    }\n    if (item) result.items.push(item);\n  });\n  // The untimed-course banner can be a row above the column headers or a neighboring block.\n  rows.slice(0, shape.header).forEach(function (row) { otherCourses(row, result.items); });\n  var neighbor = table.previousElementSibling;\n  if (neighbor) otherCourses(neighbor, result.items);\n  // 表格模式兜底：查询后站点可能停在「表格」视图，列表是空的，但每个格子 td[id=星期-节次] 里都挂着课。\n  if (!result.items.length) {\n    var cellPattern = /^([1-7])-(\\d{1,2})$/;\n    var grids = asArray(targetDoc.querySelectorAll("table[id^=\'kbgrid_table\'], table.timetable1, .timetable"));\n    grids.forEach(function (grid) {\n      if (!visible(grid)) return;\n      asArray(grid.querySelectorAll(\'td\')).forEach(function (cell) {\n        var m = (cell.id || \'\').match(cellPattern);\n        if (!m) return;\n        var base = +m[2], span = Math.max(1, parseInt(cell.getAttribute(\'rowspan\') || \'1\', 10) || 1);\n        var slot = base + \'-\' + (base + span - 1);\n        var holds = asArray(cell.querySelectorAll(\'.timetable_con, .course-item, .kb-course\'));\n        if (!holds.length) holds = [cell];\n        holds.forEach(function (node) {\n          if (!/(?:周数|周次)\\s*[:：]/.test(text(node))) return;\n          var entry = parseInfo(node, +m[1], slot);\n          if (entry && !hasItem(result.items, function (old) {\n            return old.name === entry.name && old.day === entry.day && old.periodText === entry.periodText;\n          })) result.items.push(entry);\n        });\n      });\n    });\n    if (result.items.length) result.reason = \'ok-grid\';\n  }\n  if (!result.items.length && result.reason === \'table-not-found\') result.reason = \'empty\';\n  result.reason = result.items.length ? (result.reason === \'ok-grid\' ? \'ok-grid\' : \'ok\') : (result.reason || \'empty\');\n  return result;\n  } catch (err) {\n    // 宁可返回一条能读懂的原因，也不要让整段脚本静默崩掉、界面无限“等待”\n    return { term: {}, items: [], rows: 0, hasPw: false, reason: \'js-error\',\n      error: \'\' + ((err && err.message) || err) };\n  }\n})()\n\n'
_JWGL_QUERY_JS = '\n(function () {\n  var b = document.querySelector(\'#btn_cx\') || document.querySelector(\'#btnCx\') ||\n          document.querySelector(\'input[value="查询"]\') || document.querySelector(\'button[value="查询"]\');\n  if (!b) {\n    var els = document.querySelectorAll(\'button,a,input[type=button],input[type=submit]\');\n    for (var i = 0; i < els.length; i++) {\n      var s = ((els[i].value || els[i].textContent || \'\') + \'\').replace(/\\s+/g, \'\');\n      if (s === \'查询\' || s === \'检索\') { b = els[i]; break; }\n    }\n  }\n  if (!b) return \'no-button\';\n  try { b.click(); return \'clicked\'; } catch (e) { return \'click-error\'; }\n})()\n'

_LOCK = threading.Lock()
_STATE = {
    "state": "idle",   # idle / opening / waiting / querying / scraping / ready / error / closed
    "msg": "",
    "items": 0,
    "term": "",
    "at": "",
    "atMs": 0,
}


def set_state(state=None, msg=None, items=None, term=None) -> dict:
    with _LOCK:
        if state is not None:
            _STATE["state"] = str(state)
        if msg is not None:
            _STATE["msg"] = str(msg)[:240]
        if items is not None:
            _STATE["items"] = int(items or 0)
        if term is not None:
            _STATE["term"] = str(term or "")[:120]
        _STATE["at"] = time.strftime("%H:%M:%S")
        _STATE["atMs"] = int(time.time() * 1000)
        return dict(_STATE)


def status() -> dict:
    with _LOCK:
        return dict(_STATE)


def _resp(code: int, payload: dict):
    return code, "application/json; charset=utf-8", json.dumps(
        payload, ensure_ascii=False).encode("utf-8")


def _parse_payload(payload):
    """读表 JS 可能返回 JSON 字符串或对象，统一成 dict。"""
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8", "replace")
    if isinstance(payload, str):
        text = payload.strip()
        if not text or text in ("null", "undefined"):
            return {}
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, dict) else {}
        except Exception:  # noqa: BLE001
            return {}
    return {}


def _courses_from_payload(payload: dict):
    """优先用武大归一化，失败回退通用课表解析器。"""
    from domain import schedule_import
    from domain import whu_import

    items = payload.get("items")
    if isinstance(items, list) and items:
        norm = {"term": payload.get("term") or {}, "items": items}
        courses, report = whu_import.normalize(norm)
        if courses:
            return courses, report
        rows, err, rep = schedule_import.import_schedule(norm)
        return (rows or []), (err or rep)
    return schedule_import.import_schedule(payload)


class JwglHub:
    """sidecar `/api/study/jwgl/*` 路由，token 由调用方统一校验。"""

    def __init__(self, study_hub):
        self.study_hub = study_hub

    def handle(self, method: str, path: str, body: bytes = b"",
               headers: dict | None = None, query: dict | None = None):
        if path == "/api/study/jwgl/status" and method == "GET":
            return _resp(200, {"ok": True, **status()})
        if path == "/api/study/jwgl/scripts" and method == "GET":
            return _resp(200, {
                "ok": True, "home": JWGL_HOME, "kbUrls": JWGL_KB_URLS,
                "queryJs": _JWGL_QUERY_JS, "scrapeJs": _WHU_SCRAPE_JS,
            })
        if path == "/api/study/jwgl/status" and method == "POST":
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return _resp(400, {"ok": False, "err": "请求体不是合法 JSON"})
            if not isinstance(data, dict):
                return _resp(400, {"ok": False, "err": "请求体格式不对"})
            return _resp(200, {"ok": True, **set_state(
                data.get("state"), data.get("msg"), data.get("items"), data.get("term"))})
        if path == "/api/study/jwgl/import" and method == "POST":
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return _resp(400, {"ok": False, "err": "请求体不是合法 JSON"})
            payload = _parse_payload(data.get("payload") if isinstance(data, dict) else data)
            reason = str(payload.get("reason") or "")
            if reason.startswith("stale-term") or reason == "off-page":
                set_state("error", "学期或页面不对，请在教务页选好学期并查询课表后重试")
                return _resp(200, {"ok": False, "err": str(payload.get("reason") or "")})
            if reason == "table-not-found" and not payload.get("items"):
                set_state("error", "没有找到课表，请先在教务页点「查询」")
                return _resp(200, {"ok": False, "err": "没有找到课表"})
            try:
                courses, report = _courses_from_payload(payload)
            except Exception as exc:  # noqa: BLE001
                set_state("error", "解析课表失败")
                return _resp(200, {"ok": False, "err": "解析出错：%s" % str(exc)[:160]})
            if not courses:
                set_state("error", "这一页没读到课程")
                return _resp(200, {"ok": False, "err": "这一页没读到课程", "report": report})
            applied = []
            replace = bool(data.get("replace")) if isinstance(data, dict) else False
            dsvc = getattr(self.study_hub, "dsvc", None)
            if replace and dsvc is not None:
                for old in dsvc._list("courses"):
                    dsvc.apply({"kind": "course_delete", "op_id": "jwgl:" + secrets.token_hex(8),
                                "id": old.get("id")})
            for row in courses:
                op = {"kind": "course_add", "op_id": "jwgl:" + secrets.token_hex(8)}
                for key in ("name", "teacher", "day", "start", "end", "weeks", "place", "weekText", "periodText"):
                    if row.get(key) is not None:
                        op[key] = row[key]
                if dsvc is None:
                    applied.append({"ok": False, "err": "学习库未连接"})
                else:
                    applied.append(dsvc.apply(op))
            ok_count = sum(1 for x in applied if isinstance(x, dict) and x.get("ok"))
            term = payload.get("term") or {}
            label = str(term.get("label") or "")
            set_state("ready" if ok_count else "error",
                      "已导入 %d 门课程" % ok_count if ok_count else "课程写入失败",
                      ok_count, label)
            return _resp(200, {
                "ok": ok_count > 0, "imported": ok_count, "total": len(courses),
                "term": label, "courses": courses, "report": report,
                "failures": [x for x in applied if not (isinstance(x, dict) and x.get("ok"))][:10],
            })
        if path == "/api/study/jwgl/close" and method == "POST":
            return _resp(200, {"ok": True, **set_state("closed", "教务登录窗已关闭")})
        return _resp(404, {"ok": False, "err": "未知教务接口"})
