# -*- coding: utf-8 -*-
"""v211 域逻辑自检：
1. 待办同文本+同日+未完成语义去重（不同日/完成后可再建、op_id 仍幂等）；
2. day_log 累加/并集/覆盖/set 语义，day_report 单日/本周/空周/上周对比。
用临时 APPDATA 与临时 domain.db，不碰真实存档。
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from domain_store import DomainStore  # noqa: E402
from domain_service import DomainService  # noqa: E402

fails = []


def ck(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, "" if cond else "-> %s" % str(detail)[:240])
    if not cond:
        fails.append(name)


def main():
    tmp = Path(tempfile.mkdtemp(prefix="whale_v211_domain_"))
    store = DomainStore(tmp / "domain.db", tmp / "data.json")
    svc = DomainService(store)

    # ---------- 待办去重 ----------
    r1 = svc.apply({"op_id": "t1", "kind": "todo_add",
                    "text": "交实验报告", "date": "2026-12-20"})
    ck("首次添加", r1.get("ok"), r1)
    tid = r1.get("id")

    r2 = svc.apply({"op_id": "t2", "kind": "todo_add",
                    "text": "交实验报告", "date": "2026-12-20"})
    ck("同文本同日第二次判重", r2.get("ok") and r2.get("already") is True, r2)
    ck("判重不新增", len(svc._list("todos")) == 1, len(svc._list("todos")))

    r3 = svc.apply({"op_id": "t3", "kind": "todo_add",
                    "text": "交实验报告", "date": "2026-12-21"})
    ck("不同日期允许", r3.get("ok") and not r3.get("already"), r3)

    svc.apply({"op_id": "t4", "kind": "todo_done", "id": tid})
    r5 = svc.apply({"op_id": "t5", "kind": "todo_add",
                    "text": "交实验报告", "date": "2026-12-20"})
    ck("旧条完成后同日可重新记", r5.get("ok") and not r5.get("already"), r5)

    r1b = svc.apply({"op_id": "t1", "kind": "todo_add",
                     "text": "交实验报告", "date": "2026-12-20"})
    ck("相同 op_id 仍幂等", r1b.get("dedup") is True, r1b)

    # 无日期桶：两条都没日期也判重
    svc.apply({"op_id": "t6", "kind": "todo_add", "text": "取快递"})
    r7 = svc.apply({"op_id": "t7", "kind": "todo_add", "text": "取快递"})
    ck("无日期同名判重", r7.get("already") is True, r7)

    # ---------- daylog ----------
    d = "2026-12-16"  # 周三
    a = svc.apply({"op_id": "d1", "kind": "day_log", "day": d,
                   "study_min": 180, "play_min": 30,
                   "topics": ["离散", "图论"], "note": "学了三小时"})
    ck("day_log 首次", a.get("ok"), a)
    row1 = a.get("data") or {}
    ck("首日数值", row1.get("study_min") == 180 and row1.get("play_min") == 30, row1)

    b = svc.apply({"op_id": "d2", "kind": "day_log", "day": d,
                   "study_min": 60, "topics": ["离散", "数模"]})
    row2 = b.get("data") or {}
    ck("学习分钟累加 240", row2.get("study_min") == 240, row2)
    ck("未提的娱乐保留 30", row2.get("play_min") == 30, row2)
    ck("topics 并集去重保序", row2.get("topics") == ["离散", "图论", "数模"], row2.get("topics"))
    ck("未传 note 时保留原备注", row2.get("note") == "学了三小时", row2.get("note"))

    c = svc.apply({"op_id": "d3", "kind": "day_log", "day": d,
                   "mode": "set", "study_min": 120})
    row3 = c.get("data") or {}
    ck("set 只替换显式字段", row3.get("study_min") == 120
       and row3.get("play_min") == 30 and len(row3.get("topics") or []) == 3, row3)

    # 另一天也出现「离散」，跨天频次应排第一（同一天 topics 已去重，只计一天）
    svc.apply({"op_id": "d7", "kind": "day_log", "day": "2026-12-15",
               "topics": ["离散", "英语"]})

    rep = svc.day_report("week", d)
    ck("本周区间周一到周日", rep.get("start") == "2026-12-14"
       and rep.get("end") == "2026-12-20", (rep.get("start"), rep.get("end")))
    ck("周学习总量 120", rep.get("study_min") == 120, rep)
    ck("记录天数 2 / 日均按 7 天", rep.get("active_days") == 2 and rep.get("avg_min") == 17,
       (rep.get("active_days"), rep.get("avg_min")))
    ck("top 主题首位离散(2 天)", (rep.get("top_topics") or [])[0] == ("离散", 2),
       rep.get("top_topics"))

    one = svc.day_report("day", d)
    ck("单日报告", (not one.get("empty")) and one.get("study_min") == 120, one)

    empty = svc.day_report("week", "2026-11-01")
    ck("空周标记 empty", empty.get("empty") is True, empty.get("summary"))

    svc.apply({"op_id": "d5", "kind": "day_log", "day": "2026-12-08", "study_min": 300})
    cmp_ = svc.day_report("week", d)
    ck("上周对比 delta=-180", cmp_.get("prev_study_min") == 300
       and cmp_.get("delta_min") == -180,
       (cmp_.get("prev_study_min"), cmp_.get("delta_min")))

    bad = svc.apply({"op_id": "d6", "kind": "day_log", "study_min": "abc"})
    ck("无有效字段报错且不写", not bad.get("ok"), bad)

    store.close()
    if fails:
        print("\nV211_DOMAIN_FAIL:", fails)
        return 1
    print("\nV211_DOMAIN_CHECK_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
