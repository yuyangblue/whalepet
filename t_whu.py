import json, whu_import as W
payload={"v":1,"source":"whu-jwgl","term":{"label":"2026-2027学年第一学期","year":"2026-2027","half":"1"},
"items":[
{"name":"离散数学","day":1,"periodText":"3-4","weekText":"1-4周,6-8周","place":"教5-301","teacher":"张三"},
{"name":"离散数学","day":3,"periodText":"3-4","weekText":"1-4周,6-8周","place":"教5-301","teacher":"张三"},
{"name":"离散数学","day":1,"periodText":"3-4","weekText":"1-4周,6-8周","place":"教5-301","teacher":"张三"},
{"name":"大学物理","day":2,"periodText":"5-6","weekText":"第3周","place":"未排地点"},
{"name":"形势与政策","day":7,"periodText":"11-12","weekText":"2-16周(双)","place":"教1-101"},
{"name":"【调】体育","day":6,"periodText":"1-2","weekText":"第15周","place":"工学部操场","adjust":True},
{"name":"其它课程","day":4,"periodText":"","weekText":"","place":"","noTime":True},
{"name":"程序设计","day":2,"periodText":"1-2","weekText":"1-8周","place":"机房A"},
{"name":"程序设计","day":2,"periodText":"1-2","weekText":"9-16周","place":"机房B"},
{"name":"","day":2,"periodText":"1-2","weekText":"1-8周","raw":"空名字行"}
]}
cs,rep=W.normalize(payload)
print("count",rep["count"],"skipped",rep["skipped"])
print("pending",[(p["name"],p["why"]) for p in rep["pending"]])
print("adjusted",rep["adjusted"])
for c in cs: print(c["day"],c["name"],c["periodText"],c["start"],c["end"],c["rawWeek"],"weeks=",(c["weeks"][:4] if c["weeks"] else None),"tba=",c["tba"],"place=",c["place"],"adj=",c["adjust"])
print("parse_weeks tests:",W.parse_week_text("第 15 周"),W.parse_week_text("1–4 周，6–8 周"),W.parse_week_text("1-16周(单)"),W.parse_week_text(""))
