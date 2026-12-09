# -*- coding: utf-8 -*-
"""智慧珞珈多周解析器单测（纯逻辑，不开浏览器）。"""
import json
import schedule_import as s

def week_resp(courses_by_day):
    return {"data": [
        {"day": d, "curriculumList": cs} for d, cs in courses_by_day.items()
    ]}

# 数据结构照抄 fQwQf/WHU_Class 用的真实 getCurriculumData 字段
w1 = week_resp({
    1: [
        {"name": "数据结构", "teacher": "李老师", "classroom": "教三 401",
         "fromClass": 3, "endClass": 4, "hasClass": True},
        {"name": "停了的课", "teacher": "王老师", "classroom": "教五",
         "fromClass": 1, "endClass": 2, "hasClass": False},
    ],
    8: [  # day=8 必须跳过
        {"name": "占位", "fromClass": 1, "endClass": 2, "hasClass": True},
    ],
})
w2 = week_resp({
    1: [{"name": "数据结构", "teacher": "李老师", "classroom": "教三 401",
         "fromClass": 3, "endClass": 4, "hasClass": True}],  # 单双周都有 -> 合并
    3: [{"name": "概率论", "teacher": "宋老师", "classroom": "教四 202",
         "fromClass": 6, "endClass": 7, "hasClass": True}],  # 只在第2周
})

# 形态1：[{week,data},...]
rows = s.parse_zhlj_weeks([{"week": 1, "data": w1}, {"week": 2, "data": w2}])
assert len(rows) == 2, rows
ds = {r["name"]: r for r in rows}
assert ds["数据结构"]["weeks"] == [1, 2], ds["数据结构"]
assert ds["数据结构"]["day"] == 1
assert ds["数据结构"]["start"] == "09:50" and ds["数据结构"]["end"] == "11:25", ds["数据结构"]
assert ds["数据结构"]["place"] == "教三 401" and ds["数据结构"]["teacher"] == "李老师"
assert ds["概率论"]["weeks"] == [2]
assert ds["概率论"]["start"] == "14:05" and ds["概率论"]["end"] == "15:40"
assert "停了的课" not in ds and "占位" not in ds

# 形态2：WHU_Class 的 calendar.json 外壳
rows2 = s.parse_zhlj_weeks({"year": 2026, "month": 9, "day": 7,
                            "data": [{"week": 1, "data": w1}, {"week": 2, "data": w2}]})
assert len(rows2) == 2, rows2
assert {r["name"]: r["weeks"] for r in rows2} == {"数据结构": [1, 2], "概率论": [2]}

# 形态3：裸响应数组，周次按顺序推定
rows3 = s.parse_zhlj_weeks([w1, w2])
assert {r["name"]: r["weeks"] for r in rows3} == {"数据结构": [1, 2], "概率论": [2]}

# import_schedule 入口能识别多周载荷（走 JSON 字符串）
rows4, err, _rep = s.import_schedule(json.dumps([{"week": 1, "data": w1}, {"week": 2, "data": w2}], ensure_ascii=False))
assert err is None and len(rows4) == 2, (rows4, err)
assert {r["name"]: r["weeks"] for r in rows4} == {"数据结构": [1, 2], "概率论": [2]}

# 单周响应仍能走原 normalize 路径不报错（单门课、无 week 外壳）
one, err2, _rep2 = s.import_schedule(json.dumps(w1, ensure_ascii=False))
assert err2 is None, (one, err2)

print("ZHLJ TEST OK", [(r["name"], r["weeks"]) for r in rows])
