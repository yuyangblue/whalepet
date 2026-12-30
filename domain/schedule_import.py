# -*- coding: utf-8 -*-
"""武汉大学课表导入解析（纯本地，不上传任何东西）。

支持三种输入：
  1. 正方教务 /kbcx/xskbcx_cxXsKb.html 的响应 JSON（kbList）
  2. 智慧珞珈 getCurriculumData?data= 的响应 JSON（字段名用别名表兜底）
  3. 浏览器 DevTools 里「Copy as cURL」整段文本 —— 本地重放后解析响应
  4. .ics 文件全文

字段映射尽量宽松：不同年份/客户端改字段名时，加别名即可，不用改主流程。
"""
import json
import re
import shlex
import urllib.request
import urllib.error

# 武汉大学课堂时间表（每小节 45 分钟，午休 12:15-14:05）
PERIOD_START = {
    1: '08:00', 2: '08:50', 3: '09:50', 4: '10:40', 5: '11:30',
    6: '14:05', 7: '14:55', 8: '15:45', 9: '16:40', 10: '17:30',
    11: '18:30', 12: '19:20', 13: '20:10',
}
PERIOD_END = {
    1: '08:45', 2: '09:35', 3: '10:35', 4: '11:25', 5: '12:15',
    6: '14:50', 7: '15:40', 8: '16:30', 9: '17:25', 10: '18:15',
    11: '19:15', 12: '20:05', 13: '20:55',
}

ALIAS = {
    'name': ('kcmc', 'courseName', 'course', 'name', 'title', 'kc', 'kcmc1',
             'kcName', '课程名', '课程名称'),
    'day': ('xqj', 'weekday', 'dayOfWeek', 'day', 'xq', 'jq', '星期', 'xqmc', 'dayIndex'),
    'period': ('jc', 'period', 'periods', 'jcs', 'section', 'time', 'sj', '节次',
               'skjc', 'startSection', 'endSection'),
    'weeks': ('zcd', 'weeks', 'weekRange', 'zc', 'week', '周次', 'xszc', 'skuTime', 'zcs'),
    'place': ('cdmc', 'place', 'room', 'location', 'classroom', 'jxmc', '地点',
              'jxdd', 'classRoom'),
    'teacher': ('xm', 'teacher', 'jsxm', 'teachers', '教师', 'teacherName'),
}


def _get(obj, key):
    for name in ALIAS[key]:
        if name in obj and obj[name] not in (None, ''):
            return obj[name]
    return None


def parse_weeks(text):
    """'1-16周' / '1-8,10-16周(单)' / '3-5周(双)' -> [1,2,...]；空 -> None(每周)"""
    if text is None or text == '':
        return None
    s = str(text).strip()
    if not s or '全周' in s:
        return None
    odd = '单' in s
    even = '双' in s
    s = re.sub(r'[周\s()（）单双]', '', s)
    if not s:
        return None
    out = set()
    for part in re.split(r'[,，;；]', s):
        part = part.strip()
        if not part:
            continue
        m = re.match(r'^(\d+)\s*[-~—]\s*(\d+)$', part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if b < a:
                a, b = b, a
            out.update(range(a, min(b, 25) + 1))
        elif part.isdigit():
            out.add(int(part))
    if not out:
        return None
    if odd:
        out = {w for w in out if w % 2 == 1}
    elif even:
        out = {w for w in out if w % 2 == 0}
    return sorted(out) or None


def _hhmm_num(s):
    m = re.match(r'(\d{1,2}):(\d{2})', str(s))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _num_hhmm(n):
    return '%02d:%02d' % (n // 60, n % 60)


def parse_periods(text):
    """'3-4节' -> ('09:50','11:25')；也接受 '08:00-09:35'"""
    if text is None or text == '':
        return '08:00', '08:45'
    s = str(text).strip()
    tm = re.findall(r'(\d{1,2}:\d{2})', s)
    if len(tm) >= 2:
        return tm[0], tm[1]
    nums = [int(x) for x in re.findall(r'\d+', s)]
    nums = [n for n in nums if 1 <= n <= 13]
    if not nums:
        return '08:00', '08:45'
    # 多段（如 "1-2,3-4节"）只取第一段，避免同一门课被拆成两条
    a = nums[0]
    b = nums[1] if len(nums) > 1 else a
    if b < a:
        a, b = b, a
    return PERIOD_START.get(a, '08:00'), PERIOD_END.get(b, _num_hhmm(_hhmm_num(PERIOD_START.get(a, '08:00')) + 45))


def parse_day(value):
    if value is None:
        return None
    s = str(value).strip()
    if s.isdigit():
        n = int(s)
        if n == 0:                       # 有的客户端 0 = 周日
            return 7
        return n if 1 <= n <= 7 else None
    for ch, n in (('一', 1), ('二', 2), ('三', 3), ('四', 4), ('五', 5), ('六', 6), ('日', 7), ('天', 7)):
        if ch in s:
            return n
    return None


def normalize(obj):
    """把任意一种响应结构收敛成统一课程列表"""
    if isinstance(obj, dict):
        for key in ('kbList', 'courses', 'curriculumList', 'kcb', 'list', 'items', 'data'):
            v = obj.get(key)
            if isinstance(v, list):
                rows = v
                break
            if isinstance(v, dict):
                got = normalize(v)
                if got:
                    return got
        else:
            rows = [obj]
    elif isinstance(obj, list):
        rows = obj
    else:
        return []

    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        name = _get(r, 'name')
        if not name:
            continue
        name = str(name).strip()
        day = parse_day(_get(r, 'day'))
        if not day:
            continue
        start, end = parse_periods(_get(r, 'period'))
        out.append({
            'name': name[:40],
            'day': day,
            'start': start,
            'end': end,
            'weeks': parse_weeks(_get(r, 'weeks')),
            'place': str(_get(r, 'place') or '')[:40],
            'teacher': str(_get(r, 'teacher') or '')[:30],
            'period': str(_get(r, 'period') or '')[:24],
            'rawWeek': str(_get(r, 'weeks') or '')[:24],
        })
    return out


def deep_rows(obj, _depth=0):
    """兜底解析器：在任意 JSON 里递归找「像课程」的对象。

    门户改版后课表接口的壳子换过好几次（getCurriculum / getScheduleData），
    字段名也会变。这里不再认死结构：只要某个 dict 同时有课程名和节次/星期/
    周次，就把它当一节课抽出来。找不到返回 []。
    """
    if _depth > 8 or not isinstance(obj, (dict, list)):
        return []
    out = []
    if isinstance(obj, list):
        for v in obj:
            out.extend(deep_rows(v, _depth + 1))
        return out

    # 先判断当前这层是不是一节课
    name = _get(obj, 'name')
    if name and (obj.get('fromClass') is not None or obj.get('endClass') is not None
                 or _get(obj, 'day') is not None or _get(obj, 'period') is not None
                 or _get(obj, 'weeks') is not None):
        period = _get(obj, 'period')
        if obj.get('fromClass') is not None:
            a = obj.get('fromClass')
            b = obj.get('endClass', a)
            period = '%s-%s节' % (a, b)
        day = parse_day(_get(obj, 'day'))
        if day:
            start, end = parse_periods(period)
            out.append({
                'name': str(name).strip()[:40], 'day': day,
                'start': start, 'end': end,
                'weeks': parse_weeks(_get(obj, 'weeks')),
                'place': str(_get(obj, 'place') or '')[:40],
                'teacher': str(_get(obj, 'teacher') or '')[:30],
                'period': str(period or '')[:24],
                'rawWeek': str(_get(obj, 'weeks') or '')[:24],
            })
            return out

    for v in obj.values():
        if isinstance(v, (dict, list)):
            out.extend(deep_rows(v, _depth + 1))
    return out


def zhlj_days(resp):
    """从一个 getCurriculumData 响应里抠出「天」列表。

    智慧珞珈返回形如：
      {"data": [ {"day":1, "curriculumList":[...]}, ... ]}
    偶尔会再包一层 {"data":{"data":[...]}}，这里都兜住。
    每个 day 里 hasClass=false 的条目是不能上的课（冲突/停课），由调用方过滤。
    """
    if isinstance(resp, str):
        try:
            resp = json.loads(resp)
        except Exception:
            return []
    if not isinstance(resp, dict):
        return []
    d = resp.get('data')
    if isinstance(d, dict) and isinstance(d.get('curriculumList'), list):
        # PC 门户有时直接给 {"data":{"curriculumList":[...]}}，没包 day
        return [{'day': 1, 'curriculumList': d['curriculumList']}]
    if isinstance(d, dict):
        d = d.get('data') or d.get('list') or d.get('courseList')
    if isinstance(d, list):
        # 只保留看起来像「天」的元素（有 day + curriculumList）
        days = [x for x in d if isinstance(x, dict)
                and ('curriculumList' in x or 'day' in x)]
        if days:
            return days
    return []


def zhlj_course_rows(resp):
    """把一个星期的 getCurriculumData 响应转成课程行（weeks=None，外层再标周次）。"""
    out = []
    for day in zhlj_days(resp):
        dval = day.get('day')
        dnum = None
        if isinstance(dval, str) and dval.isdigit():
            dnum = int(dval)
        elif isinstance(dval, int):
            dnum = dval
        # day=8 在智慧珞珈里是「无效/占位」，WHU_Class 也是直接跳过的
        if not dnum or not 1 <= dnum <= 7 or dnum == 8:
            continue
        for c in (day.get('curriculumList') or []):
            if not isinstance(c, dict):
                continue
            if c.get('hasClass') is False or str(c.get('hasClass', '')).lower() == 'false':
                continue
            name = c.get('name')
            if not name:
                continue
            a, b = c.get('fromClass'), c.get('endClass')
            try:
                a = int(a)
            except (TypeError, ValueError):
                a = 1
            try:
                b = int(b)
            except (TypeError, ValueError):
                b = a
            if not 1 <= a <= 13:
                a = 1
            if not 1 <= b <= 13 or b < a:
                b = a
            start = PERIOD_START.get(a, '08:00')
            end = PERIOD_END.get(b, PERIOD_END.get(a, '08:45'))
            out.append({
                'name': str(name).strip()[:40],
                'day': dnum,
                'start': start,
                'end': end,
                'weeks': None,
                'place': str(c.get('classroom') or '')[:40],
                'teacher': str(c.get('teacher') or '')[:30],
                'period': '%d-%d节' % (a, b),
                'rawWeek': '',
            })
    return out


def parse_zhlj_weeks(payload, week1=None):
    """把「登录会话逐周抓到的 N 份 getCurriculumData」收敛成课程表。

    payload 支持三种形态：
      1) [ {"week":1,"data":<响应>}, {"week":2,"data":<响应>}, ... ]   ← 主用
      2) {"data":[ {"week":1,"data":...}, ... ]}                       ← WHU_Class 的 calendar.json
      3) [ <响应>, <响应>, ... ] 或单个 <响应>                          ← week 按顺序推定

    智慧珞珈每一周返回的是「那一周真实在上的课」，所以单双周天然就体现在
    不同周的响应里，不需要 parse_weeks。同名同节次的课跨周合并，weeks 取并集。

    week1 仅作日志/调试用：函数不依赖它算周次（周次由抓取时的序号给定）。
    """
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            return []
    items = []
    if isinstance(payload, dict):
        v = payload.get('data')
        if isinstance(v, list) and v and isinstance(v[0], dict) and 'week' in v[0]:
            items = v
        else:
            items = [payload]
    elif isinstance(payload, list):
        items = payload
    if not items:
        return []

    merged = {}   # key -> (row, set(weeks))
    seq = 0
    for it in items:
        seq += 1
        if isinstance(it, dict) and 'week' in it:
            try:
                w = int(it['week'])
            except (TypeError, ValueError):
                w = seq
            resp = it.get('data')
        else:
            w, resp = seq, it
        for row in zhlj_course_rows(resp):
            key = (row['name'], row['day'], row['start'], row['end'],
                   row['place'], row['teacher'])
            if key not in merged:
                merged[key] = (dict(row), set())
                merged[key][0]['id'] = None
            merged[key][1].add(w)

    out = []
    for row, weeks in merged.values():
        row['weeks'] = sorted(weeks) if weeks else None
        row['rawWeek'] = ','.join(str(w) for w in sorted(weeks))[:24]
        out.append(row)
    out.sort(key=lambda r: (r['day'], r['start'], r['name']))
    return out


def _ics_skip(report, why, what=''):
    """把一条认不出来的 VEVENT 记进报告，导入预览要用它给用户交代。"""
    if report is None:
        return
    report.setdefault('skipped', []).append({'why': why, 'what': str(what)[:60]})


def parse_ics(text, report=None):
    """极简 ICS：只认 VEVENT 的 SUMMARY/DTSTART/DTEND/LOCATION/DESCRIPTION

    report: 可选 dict，回填 events（VEVENT 总数）与 skipped（认不出来的条目及原因）。
    只解析不报账时代码路径不变，所以老调用方可以只取返回的课程列表。
    """
    import datetime
    out = []
    blocks = re.split(r'BEGIN:VEVENT', text)[1:]
    if report is not None:
        report['events'] = len(blocks)
    for block in blocks:
        body = block.split('END:VEVENT')[0]

        def field(key):
            m = re.search(r'^' + key + r'(?:;[^:]*)?:(.+)$', body, re.M)
            return m.group(1).strip() if m else ''

        name = field('SUMMARY').replace('\\,', ',').strip()
        dt = field('DTSTART')
        dparam = re.search(r'^DTSTART([^:]*):', body, re.M)
        dparams = dparam.group(1) if dparam else ''
        if not name:
            _ics_skip(report, '缺课程名（SUMMARY）', field('LOCATION'))
            continue
        if not dt:
            _ics_skip(report, '缺开始时间（DTSTART）', name)
            continue
        m = re.match(r'(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2}))?', dt)
        if not m:
            _ics_skip(report, '开始时间格式不认', '%s · %s' % (name, dt[:24]))
            continue
        try:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            hh = int(m.group(4) or 0)
            mm = int(m.group(5) or 0)
            start_dt = datetime.datetime(y, mo, d, hh, mm)
        except ValueError:
            # 一条日期写坏了不能拖垮整批（v139 修）
            _ics_skip(report, '日期不合法', '%s · %s' % (name, dt[:24]))
            continue
        # UTC（Z 结尾，或 TZID 明确写 UTC）要按东八区落回本地时间：01:00Z → 09:00
        if dt.endswith('Z') or re.search(r'TZID=(UTC|GMT|Etc/UTC)', dparams, re.I):
            start_dt = start_dt + datetime.timedelta(hours=8)
        day = start_dt.isoweekday()
        rrule = field('RRULE').upper()
        desc = field('DESCRIPTION').replace('\\n', ' ')
        weeks = parse_weeks(desc) or parse_weeks(field('RRULE')) or []
        recurring = bool(rrule) or bool(weeks) or bool(field('RDATE'))
        dtend = field('DTEND')
        m2 = re.match(r'\d{8}T(\d{2})(\d{2})', dtend)
        end_dt = None
        if m2:
            try:
                end_dt = datetime.datetime(start_dt.year, start_dt.month, start_dt.day,
                                           int(m2.group(1)), int(m2.group(2)))
                if dtend.endswith('Z') or re.search(r'TZID=(UTC|GMT|Etc/UTC)', dparams, re.I):
                    end_dt = end_dt + datetime.timedelta(hours=8)
            except ValueError:
                end_dt = None
        if end_dt and end_dt > start_dt:
            end = end_dt.strftime('%H:%M')
        else:
            end = _num_hhmm(start_dt.hour * 60 + start_dt.minute + 45)
        row = {
            'name': name[:40], 'day': day,
            'start': start_dt.strftime('%H:%M'), 'end': end,
            'weeks': weeks,
            'place': field('LOCATION').replace('\\,', ',')[:40],
            'teacher': '', 'period': '', 'rawWeek': '',
        }
        if not recurring:
            row['onlyDate'] = start_dt.strftime('%Y-%m-%d')
            row['weeks'] = []
        out.append(row)
    return out


def _replay_curl(text):
    """把 DevTools 的 Copy as cURL 在本地重放，拿响应体。不打印任何 header。"""
    tokens = shlex.split(text.strip())
    if tokens and tokens[0].lower() in ('curl', 'curl.exe'):
        tokens = tokens[1:]
    url = None
    method = None
    headers = {}
    data = None
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in ('-H', '--header') and i + 1 < len(tokens):
            h = tokens[i + 1]
            if ':' in h:
                k, v = h.split(':', 1)
                headers[k.strip()] = v.strip()
            i += 2
            continue
        if t in ('-b', '--cookie') and i + 1 < len(tokens):
            headers['Cookie'] = tokens[i + 1].lstrip('"\'')
            i += 2
            continue
        if t in ('-d', '--data', '--data-raw', '--data-binary') and i + 1 < len(tokens):
            data = tokens[i + 1]
            i += 2
            continue
        if t in ('-X', '--request') and i + 1 < len(tokens):
            method = tokens[i + 1]
            i += 2
            continue
        if t in ('-A', '--user-agent') and i + 1 < len(tokens):
            headers['User-Agent'] = tokens[i + 1]
            i += 2
            continue
        if t.startswith('-'):
            i += 1
            continue
        url = t
        i += 1
    if not url or not url.startswith('http'):
        raise ValueError('cURL 里没找到 http(s) 地址')
    headers.setdefault('User-Agent', 'Mozilla/5.0')
    req = urllib.request.Request(
        url,
        data=data.encode('utf-8') if data is not None else None,
        headers=headers,
        method=method or ('POST' if data is not None else 'GET'),
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode('utf-8', 'replace')


def _looks_like_zhlj_weeks(obj):
    """判断是不是智慧珞珈『周 × 天 × 课程』结构（与 kbList 区分开）。"""
    items = None
    if isinstance(obj, (list, dict)) and 'data' in obj and isinstance(obj.get('data'), list):
        items = obj.get('data')
    elif isinstance(obj, list):
        items = obj
    if not items:
        return False
    for it in items[:5]:
        if not isinstance(it, dict):
            continue
        if 'week' in it:
            return True
        # 单层 getCurriculumData：data 里每个元素含 day + curriculumList
        if 'day' in it and 'curriculumList' in it:
            return True
    return False


def import_schedule(raw):
    """返回 (courses, err, report)。

    report = {'kind','events','skipped'}：给导入预览用——事件总数、哪几条没认出来、
    为什么没认出来。失败时 err 里会带上具体原因，前端据此提示且不动原课表。
    """
    rep = {'kind': '', 'events': 0, 'skipped': []}
    try:
        text = (raw or '').strip()
        if not text:
            return [], '内容为空', rep

        if 'BEGIN:VCALENDAR' in text:
            rep['kind'] = 'ics'
            rows = parse_ics(text, rep)
            if rows:
                return rows, None, rep
            n = rep.get('events') or 0
            if not n:
                return [], 'ICS 里没有 VEVENT 事件（可能只粘了日历外壳）', rep
            whys = sorted({s['why'] for s in rep['skipped']})
            why = '、'.join(whys) if whys else '内容不完整'
            return [], 'ICS 里 %d 个事件都无法识别（%s）' % (n, why), rep

        body = text
        if text.lower().startswith('curl'):
            try:
                body = _replay_curl(text)
            except Exception as e:
                return [], '重放 cURL 失败：%s（确认链接没过期）' % str(e)[:120], rep

        obj = None
        try:
            obj = json.loads(body)
        except Exception:
            # 响应前后可能夹杂日志文字，抠出第一个完整 JSON 块
            for a, b in (('{', '}'), ('[', ']')):
                s, e = body.find(a), body.rfind(b)
                if s >= 0 and e > s:
                    try:
                        obj = json.loads(body[s:e + 1])
                        break
                    except Exception:
                        pass
        if obj is None:
            return [], '不是 JSON。请复制 Network → Response 的原始内容，或整条 cURL', rep

        rep['kind'] = 'json'
        # 智慧珞珈「多周」载荷：带 week 字段的数组，或含 day/curriculumList 的响应。
        # 必须先判，否则会被 normalize() 当成普通 kbList 误读、周次全丢。
        if isinstance(obj, (list, dict)) and _looks_like_zhlj_weeks(obj):
            rows = parse_zhlj_weeks(obj)
            if rows:
                rep['events'] = len(rows)
                return rows, None, rep

        rows = normalize(obj)
        if not rows:
            return [], '识别不到课程。请确认复制的是课表接口（kbList / getCurriculumData）的响应', rep
        rep['events'] = len(rows)
        return rows, None, rep
    except Exception as e:
        return [], '解析出错：%s' % str(e)[:160], rep
