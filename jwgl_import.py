# -*- coding: utf-8 -*-
"""鲸鱼娘 · 武大教务课表导入（v193 从 main.py 拆出）。

后台线程：开教务窗口 -> 等登录 -> 进课表页 -> 查询/过滑块 -> 注入读表 JS
抓取 -> 白名单清洗后放进 whu_bridge.INBOX 并通知前端预览。
日志函数与「是否全新浏览器档案」由 main 在启动时 configure 注入。
"""
import json
import os
import threading
import time

from whu_bridge import (
    _WHU_INBOX,
    _whu_sanitize,
    notify as _whu_notify,
)


_log_fn = None
_pet_rect_fn = None


def _dbg(msg):
    if _log_fn:
        try:
            _log_fn(msg)
        except Exception:
            pass


def configure(log=None, fresh=None, pet_rect=None):
    """注入宿主日志、浏览器档案是否全新，以及桌宠窗口矩形提供函数。"""
    global _log_fn, _pet_rect_fn
    if log is not None:
        _log_fn = log
    if fresh is not None:
        _JWGL_STATE["fresh"] = bool(fresh)
    if pet_rect is not None:
        _pet_rect_fn = pet_rect


JWGL_HOME = os.environ.get('WHALEPET_JWGL_HOME') or 'https://jwgl.whu.edu.cn/'
JWGL_KB_URLS = [os.environ.get('WHALEPET_JWGL_KB') or 'https://jwgl.whu.edu.cn/kbcx/xskbcx_cxXskbcxIndex.html?gnmkdm=N2151&layout=default', 'https://jwgl.whu.edu.cn/jwglxt/kbcx/xskbcx_cxXskbcxIndex.html?gnmkdm=N2151&layout=default']
_JWGL_WIN = None
_JWGL_LOCK = threading.Lock()
_JWGL_STATE = {'state': 'idle', 'msg': '', 'items': 0, 'term': '', 'at': '', 'atMs': 0, 'fresh': False}
_JWGL_READY = threading.Event()
_JWGL_WAIT = float(os.environ.get('WHALEPET_JWGL_WAIT') or 30)
_JWGL_LOGIN_WAIT = float(os.environ.get('WHALEPET_JWGL_LOGIN_WAIT') or 320)
_JWGL_EVAL_WAIT = float(os.environ.get('WHALEPET_JWGL_EVAL_WAIT') or 12)
_JWGL_ERR_AT = {'msg': '', 't': 0.0}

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
        # v238：保留旧的字符串时间给老前端，同时给数值时间戳供心跳兜底用。
        # 老代码把 "HH:MM:SS" 当数字读，Number(...) 是 NaN，30 秒兜底其实一直没生效。
        _JWGL_STATE["at"] = time.strftime("%H:%M:%S")
        _JWGL_STATE["atMs"] = time.time() * 1000
        return dict(_JWGL_STATE)

def _workarea_for_point(cx, cy):
    """返回离 (cx, cy) 最近显示器的工作区 (l,t,r,b)（排除任务栏）；失败回退主屏尺寸。"""
    try:
        import ctypes
        from ctypes import wintypes

        class RECT(ctypes.Structure):
            _fields_ = [('left', ctypes.c_long), ('top', ctypes.c_long),
                        ('right', ctypes.c_long), ('bottom', ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [('cbSize', ctypes.c_ulong), ('rcMonitor', RECT),
                        ('rcWork', RECT), ('dwFlags', ctypes.c_ulong)]

        u = ctypes.windll.user32
        u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        u.MonitorFromPoint.restype = wintypes.HMONITOR
        u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
        u.GetMonitorInfoW.restype = ctypes.c_bool
        mon = u.MonitorFromPoint(wintypes.POINT(int(cx), int(cy)), 2)  # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if mon and u.GetMonitorInfoW(mon, ctypes.byref(mi)):
            r = mi.rcWork
            return (r.left, r.top, r.right, r.bottom)
    except Exception:
        pass
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        r = wintypes.RECT()
        # SPI_GETWORKAREA = 0x0030，和 GetWindowRect 同一坐标系，不受 DPI 感知差异影响
        if u.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):
            return (r.left, r.top, r.right, r.bottom)
        return (0, 0, int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1)))
    except Exception:
        return None


def _diagonal_geometry(pet_rect, want_w=1180, want_h=840):
    """按桌宠所在半屏把登录窗放到对角，并夹进工作区；任何异常返回 None 走系统居中。

    v239：高 DPI 缩放下工作区可能只有 780x520（逻辑坐标），这时绝不能让默认
    1180x840 溢出屏幕。永远按工作区缩小，且 min_size 也跟着缩。
    """
    try:
        if pet_rect:
            cx = (pet_rect[0] + pet_rect[2]) / 2.0
            cy = (pet_rect[1] + pet_rect[3]) / 2.0
            wa = _workarea_for_point(cx, cy)
        else:
            wa = _workarea_for_point(0, 0)
        if not wa:
            return None
        l, t, r, b = wa
        aw, ah = max(480, r - l), max(360, b - t)
        w = max(480, min(int(want_w), aw - 32))
        h = max(360, min(int(want_h), ah - 32))
        w = min(w, aw - 16)
        h = min(h, ah - 16)
        if w < 480 or h < 360:
            return None
        if pet_rect:
            pcx = (pet_rect[0] + pet_rect[2]) / 2.0
            if pcx < (l + r) / 2.0:
                x = r - w - 24          # 桌宠在左半屏 -> 登录窗靠右
            else:
                x = l + 24              # 桌宠在右半屏 -> 登录窗靠左
            y = pet_rect[1]
            x = max(l + 12, min(x, r - w - 12))
            y = max(t + 12, min(int(y), b - h - 12))
        else:
            x = l + (aw - w) // 2
            y = t + (ah - h) // 2
        return int(x), int(y), int(w), int(h)
    except Exception:
        return None


def _force_window_geometry(title, geo):
    """创建后把窗口强行夹回工作区，防 pywebview/WebView2 自己改位置（v239）。"""
    def work():
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = 0
            deadline = time.time() + 6.0
            while time.time() < deadline:
                hwnd = u.FindWindowW(None, title)
                if hwnd:
                    break
                time.sleep(0.25)
            if not hwnd or not geo:
                return
            x, y, w, h = geo
            SWP_NOZORDER = 0x0004
            SWP_NOACTIVATE = 0x0010
            u.SetWindowPos(hwnd, 0, int(x), int(y), int(w), int(h),
                           SWP_NOZORDER | SWP_NOACTIVATE)
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _flash_topmost(title, seconds=3.0):
    """开窗后短暂置顶提醒用户登录，几秒后自动取消置顶；全程不抢输入焦点。"""
    def work():
        try:
            import ctypes
            u = ctypes.windll.user32
            hwnd = 0
            deadline = time.time() + 6.0
            while time.time() < deadline:
                hwnd = u.FindWindowW(None, title)
                if hwnd:
                    break
                time.sleep(0.25)
            if not hwnd:
                return
            HWND_TOPMOST = -1
            HWND_NOTOPMOST = -2
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
            u.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, flags)
            time.sleep(seconds)
            u.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, flags)
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _jwgl_open_window():
    '''在 UI 线程外建一个普通窗口（不是桌宠那个透明小窗），返回 Window。

    pywebview 6.2.1 允许运行期 create_window；放到线程里建，主线程不会被卡住。
    位置按桌宠所在半屏放对角（v204），算不出来就交给系统居中。
    '''

    import webview as _wv
    box = {}
    title = '武汉大学教务 · 登录后导入'

    def _mk():
        try:
            geo = None
            try:
                pet_rect = _pet_rect_fn() if _pet_rect_fn else None
                geo = _diagonal_geometry(pet_rect)
            except Exception:
                geo = None
            if not geo:
                # v239：拿不到桌宠矩形也按工作区居中缩小，不能再落到默认 1180x840
                geo = _diagonal_geometry(None)
            kwargs = dict(width=1180, height=840, resizable=True, on_top=False,
                          background_color='#ffffff')
            if geo:
                x, y, w, h = geo
                kwargs.update(x=x, y=y, width=w, height=h)
                # min_size 必须跟着工作区缩，否则高 DPI 小屏仍会被撑出屏幕
                kwargs['min_size'] = (min(900, w), min(620, h))
            else:
                kwargs.update(width=900, height=620)
                kwargs['min_size'] = (600, 420)
            w = _wv.create_window(title, url=JWGL_HOME, **kwargs)
            box['w'] = w
            if geo:
                _force_window_geometry(title, geo)
            _flash_topmost(title)

            def _closed():
                globals()['_JWGL_WIN'] = None
                with _JWGL_LOCK:
                    cur = _JWGL_STATE.get('state')
                # v238：登录途中关窗必须转 error，否则状态停在 login，前端一直显示「已等 x:xx」
                if cur in ('opening', 'login', 'loading', 'query', 'reading'):
                    _jwgl_set('error', '登录窗口已关闭，点「登录教务读取」再试一次')
                else:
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
        if win is None or _JWGL_WIN is None:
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
            elif n % 6 == 0:
                # v238：登录页每隔几秒刷新一次时间戳，别让前端心跳把「正在登录」误判成窗口关了
                _jwgl_set(msg="在窗口里登录一次（账号密码、短信验证或智慧珞珈扫码都行）")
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


def status():
    return dict(_JWGL_STATE)


def close_window():
    global _JWGL_WIN
    try:
        if _JWGL_WIN is not None:
            _JWGL_WIN.destroy()
    except Exception:
        pass
    _JWGL_WIN = None
    return _jwgl_set("idle", "登录窗口已关闭")
