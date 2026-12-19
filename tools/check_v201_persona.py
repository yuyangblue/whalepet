# -*- coding: utf-8 -*-
"""v201 性格两层后端探针：内核锁死 / 表达层留痕 / 撤回 / 关系值归一化。"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import domain_service as ds  # noqa: E402

fail = []


def check(name, cond, detail=""):
    print(("PASS" if cond else "FAIL"), name, detail)
    if not cond:
        fail.append(name)


# 内核层是代码常量，不可写
check("内核层非空", len(ds.PERSONA_CORE) >= 3)

# 初始归一化：缺 log/affinity 给默认
p = ds.persona_norm({})
check("默认 affinity=0", p["affinity"] == 0)
check("默认 log=[]", p["log"] == [])

# 坏值收敛
bad = ds.persona_norm({"tone": "xx", "cling": 9, "affinity": 999, "log": "x"})
check("坏语气回默认", bad["tone"] == "warm")
check("坏撒娇回默认", bad["cling"] == 1)
check("affinity 上限夹紧", bad["affinity"] == 100)
check("坏 log 收敛为空", bad["log"] == [])

# 改动留痕：带原因句，快照在前
cfg, changed = ds.persona_apply(p, {"nick": "小汤", "why": "以后叫我小汤"})
check("改动生效", cfg["nick"] == "小汤")
check("留痕一条", len(cfg["log"]) == 1)
check("留痕带原因", cfg["log"][0]["why"] == "以后叫我小汤")
check("快照存原称呼", cfg["log"][0]["snapshot"]["nick"] == "")

# 撤回还原
back, ok, label = ds.persona_undo(cfg)
check("撤回成功", ok and back["nick"] == "")
check("撤回后 log 空", back["log"] == [])

# 再撤回没有记录
_, ok2, _ = ds.persona_undo(back)
check("空记录撤回失败", not ok2)

# 日志上限 20
cur = ds.persona_norm({})
for i in range(25):
    cur, _ = ds.persona_apply(cur, {"extra": "设定%d" % i})
check("日志只留 20 条", len(cur["log"]) == 20)

# 域服务 apply 链路：persona_undo 已注册种类
print("\n%s" % ("全部通过" if not fail else "失败：%s" % fail))
sys.exit(1 if fail else 0)
