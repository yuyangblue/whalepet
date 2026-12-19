# -*- coding: utf-8 -*-
"""v205 关系值下沉 persona 域探针：归一化 / 旧档一次性迁移 / aff_sync 事务写入 / 重启读取 / 幂等回执。"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from domain_store import DomainStore  # noqa: E402
from domain_service import DomainService, aff_norm, persona_norm, PY_KINDS  # noqa: E402

fail = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fail.append(name)


# ---- 纯归一化 ----
a = aff_norm({"v": 73, "gain": 99, "day": "2026-12-16", "lastDay": "2026-12-15"})
check("gain 夹紧到日上限 14", a["gain"] == 14, a)
check("v 保留", a["v"] == 73)
check("非法日期清空", aff_norm({"day": "12/16"})["day"] == "")
check("裸数字兼容", aff_norm(42)["v"] == 42 and aff_norm(42)["gain"] == 0)
check("坏类型给默认", aff_norm("x") == {"v": 0, "gain": 0, "day": "", "lastDay": ""})

p = persona_norm({"nick": "小汤", "affinity": 61})
check("旧标量 affinity 进入 aff.v", p["aff"]["v"] == 61 and p["affinity"] == 61, p["aff"])
p2 = persona_norm({"affinity": 61, "aff": {"v": 80, "gain": 3, "day": "2026-12-16"}})
check("aff 对象优先于标量", p2["aff"]["v"] == 80 and p2["affinity"] == 80)

check("aff_sync 已注册为 Python 写入种类", "aff_sync" in PY_KINDS)

# ---- 临时库 + 老 data.json 迁移 ----
root = Path(tempfile.mkdtemp(prefix="whale_aff_"))
try:
    data_path = root / "data.json"
    legacy = {
        "persona": {"nick": "鱼汤", "tone": "warm", "cling": 1, "extra": ""},
        "aff": {"v": 55, "gain": 12, "day": "2026-12-15", "lastDay": "2026-12-14"},
    }
    data_path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")

    store = DomainStore(root / "domain.db", data_path=data_path)
    svc = DomainService(store, data_provider=lambda: json.loads(data_path.read_text(encoding="utf-8")))

    migrated = svc._persona()
    check("首次读迁移老 aff 台账", migrated["aff"]["v"] == 55 and migrated["aff"]["gain"] == 12
          and migrated["aff"]["day"] == "2026-12-15", migrated.get("aff"))
    check("迁移不破坏性格四件套", migrated["nick"] == "鱼汤" and migrated["tone"] == "warm")

    # aff_sync 落库
    op = {"op_id": "aff:test1", "kind": "aff_sync",
          "aff": {"v": 60, "gain": 3, "day": "2026-12-16", "lastDay": "2026-12-16"}}
    r = svc.apply(op)
    check("aff_sync 返回 ok", r.get("ok"), r)
    check("sync 推 persona 域且带 aff",
          r.get("sync", {}).get("domain") == "persona"
          and r["sync"]["items"]["aff"]["v"] == 60, r.get("sync"))

    # 动作幂等：同一 op_id 不重复涨版本
    r2 = svc.apply(dict(op))
    check("同 op_id 幂等回执", r2.get("dedup") is True and r2.get("ok"), r2)

    # 新服务实例（模拟重启）从 SQLite 读到，而不是再被老 data.json 覆盖
    svc2 = DomainService(DomainStore(root / "domain.db", data_path=data_path),
                         data_provider=lambda: json.loads(data_path.read_text(encoding="utf-8")))
    again = svc2._persona()
    check("重启后以 persona 域为准", again["aff"]["v"] == 60 and again["aff"]["gain"] == 3,
          again.get("aff"))
    check("affinity 标量与 aff.v 一致", again["affinity"] == 60)

    # persona_set 不会把 aff 冲掉
    r3 = svc2.apply({"op_id": "perso:1", "kind": "persona_set", "nick": "小汤"})
    check("persona_set 成功且保留 aff",
          r3.get("ok") and r3["sync"]["items"]["aff"]["v"] == 60, r3.get("sync", {}).get("items"))

    print("\n%s" % ("全部通过" if not fail else "失败：%s" % fail))
finally:
    shutil.rmtree(root, ignore_errors=True)

sys.exit(1 if fail else 0)
