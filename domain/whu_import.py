# -*- coding: utf-8 -*-
"""武大课表（jwgl 列表页）归一化：把浏览器读出来的行，整理成桌宠能存的课程。

只做纯函数，不碰网络、不碰磁盘。输入是浏览器按钮发来的 payload：

    {
      "v": 1, "source": "whu-jwgl",
      "term": {"label": "2026-2027学年第一学期", "year": "2026-2027", "half": "1"},
      "items": [{
          "name": "离散数学", "day": 1,
          "periodText": "3-4", "weekText": "1-4周,6-8周",
          "place": "教5-301", "teacher": "张三",
          "adjust": false, "noTime": false, "raw": "…"
      }]
    }

输出统一课程行：
    {name, day, start, end, periodText, weeks, rawWeek, place, from:'whu',
     adjust, tba, note}

几条硬规则（对应鱼汤提的武大特殊情况）：
  * 星期由浏览器按 rowspan 继承好后传进来，这里不再猜；
  * 周次保留原始文本，另给 weeks 数组（支持「第 3 周」「1-4 周，6-8 周」「单/双」）；
  * 同一门课换节次/地点 → 每段各自一行，不合并；
  * 【调】行标 adjust，能不能对应原安排由前端拿现有课表判断；
  * 未排地点照常导入，只是标记待核对；
  * 无时间的「其它课程」进 tba（待安排），不生成提醒。
"""
import re

from domain.schedule_import import PERIOD_START, PERIOD_END

FULL2HALF = {
    '０': '0', '１': '1', '２': '2', '３': '3', '４': '4', '５': '5',
    '６': '6', '７': '7', '８': '8', '９': '9',
    '，': ',', '、': ',', '；': ';', '－': '-', '—': '-', '–': '-', '~': '-', '～': '-',
    '（': '(', '）': ')', '：': ':',
}


def _norm(s):
    s = str(s or '')
    for a, b in FULL2HALF.items():
        s = s.replace(a, b)
    return s.replace('\u00a0', ' ').strip()


def parse_week_text(text):
    """'第 3 周' / '1-4 周，6-8 周' / '1-16周(单)' / '2-16周(双)' -> [..]；空 -> None(每周)"""
    s = _norm(text)
    if not s:
        return None
    if '全周' in s or '每周' in s:
        return None
    odd = ('单' in s)
    even = ('双' in s) and not odd
    s = re.sub(r'[周第\s()单双]', '', s)
    s = s.replace('星期', '')
    if not s:
        return None
    out = set()
    for part in re.split(r'[,;]', s):
        part = part.strip()
        if not part:
            continue
        m = re.match(r'^(\d+)-(\d+)$', part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if b < a:
                a, b = b, a
            out.update(range(a, min(b, 30) + 1))
        elif part.isdigit():
            out.add(int(part))
    if not out:
        return None
    if odd:
        out = {w for w in out if w % 2 == 1}
    elif even:
        out = {w for w in out if w % 2 == 0}
    return sorted(out) or None


def parse_period_text(text):
    """'第3-4节' / '3-4' / '5' -> (3,4) / (5,5)；认不出 -> None"""
    s = _norm(text)
    if not s:
        return None
    nums = [int(x) for x in re.findall(r'\d+', s)]
    nums = [n for n in nums if 1 <= n <= 13]
    if not nums:
        return None
    a = nums[0]
    b = nums[1] if len(nums) > 1 else a
    if b < a:
        a, b = b, a
    return (a, b)


PLACE_EMPTY = ('', '未排地点', '未安排', '待定', '暂无', '无', '-', '—')


def _clean_place(p):
    s = _norm(p)
    if s in PLACE_EMPTY:
        return ''
    return s


def normalize(payload):
    """-> (courses, report)。report 里带 pending（待核对）、adjusted、skipped。"""
    payload = payload if isinstance(payload, dict) else {}
    term = payload.get('term') if isinstance(payload.get('term'), dict) else {}
    items = payload.get('items') if isinstance(payload.get('items'), list) else []
    courses, pending, skipped, adjusted = [], [], [], []
    seen = set()

    for it in items[:500]:
        if not isinstance(it, dict):
            continue
        name = _norm(it.get('name'))
        adjust = bool(it.get('adjust'))
        # 【调】可能粘在课程名前后
        if '【调】' in name or '【调课】' in name:
            adjust = True
        name = name.replace('【调课】', '').replace('【调】', '').strip()
        if not name:
            skipped.append({'why': '缺课程名', 'what': _norm(it.get('raw'))[:40]})
            continue
        try:
            day = int(it.get('day') or 0)
        except Exception:
            day = 0
        no_time = bool(it.get('noTime'))
        if not (1 <= day <= 7 or (day == 0 and no_time)):
            skipped.append({'why': '缺星期', 'what': name[:24]})
            continue

        period_text = _norm(it.get('periodText'))
        week_text = _norm(it.get('weekText'))
        weeks = parse_week_text(week_text)
        place = _clean_place(it.get('place'))
        per = parse_period_text(period_text)

        start = end = ''
        tba = no_time
        note = ''
        if not no_time and per:
            start = PERIOD_START.get(per[0], '')
            end = PERIOD_END.get(per[1], '')
            if not start or not end:
                tba = True
                note = '节次转换缺配置，先按节次显示'
                pending.append({'name': name, 'why': '节次超出已确认的作息表（%s）' % period_text})
        elif not no_time and not per:
            # 既没标「其它课程」又没有节次：不敢当成准点课，放待安排等核对
            tba = True
            note = '没读到节次，先放待安排'
            pending.append({'name': name, 'why': '缺节次，已放待安排'})

        if not place and not no_time:
            pending.append({'name': name, 'why': '未排地点'})
        if adjust:
            adjusted.append({'name': name, 'weekText': week_text or '每周'})

        key = (name, day, period_text, week_text, place)
        if key in seen:
            continue
        seen.add(key)
        courses.append({
            'name': name, 'day': day,
            'start': start, 'end': end,
            'periodText': ('第 %d-%d 节' % per) if per and per[0] != per[1] else (('第 %d 节' % per[0]) if per else period_text),
            'weeks': weeks, 'rawWeek': week_text,
            'place': place, 'teacher': _norm(it.get('teacher')),
            'from': 'whu', 'adjust': adjust, 'tba': tba, 'note': note,
        })

    courses.sort(key=lambda c: (c['day'], (c['start'] or '99:99'), c['name']))
    report = {
        'source': 'whu-jwgl',
        'term': _norm(term.get('label')),
        'count': len(courses),
        'pending': pending[:40],
        'adjusted': adjusted[:20],
        'skipped': skipped[:20],
    }
    return courses, report
