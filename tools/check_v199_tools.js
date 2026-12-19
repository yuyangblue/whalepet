/* v199 F5 工具可靠性：意图标签 / 推脱句式 / 读类问句纯函数单测（Node，不碰 DOM/DB）。
   用法：node tools/check_v199_tools.js
*/
'use strict';
const path = require('path');
const P = require(path.join(__dirname, '..', 'pure.js'));

let fails = 0;
function eq(actual, expected, label) {
  const a = JSON.stringify(actual), e = JSON.stringify(expected);
  if (a !== e) { fails++; console.error('FAIL', label, 'got', a, 'want', e); }
  else console.log('PASS', label);
}

// 意图标签：单类归一类，多类归 mixed，纯闲聊为空串
eq(P.toolIntentTag('记一下明天买牛奶'), 'todo', '记待办 → todo');
eq(P.toolIntentTag('开始专注 25 分钟'), 'focus', '专注 → focus');
eq(P.toolIntentTag('把这道错题记下来'), 'mistake', '错题 → mistake');
eq(P.toolIntentTag('帮我搜一下最新的政策'), 'web', '搜索 → web');
eq(P.toolIntentTag('这周复盘一下'), 'week', '周报 → week');
eq(P.toolIntentTag('加个每天背单词打卡'), 'checkin', '打卡 → checkin');
eq(P.toolIntentTag('帮我把明天的组会挪到后天'), 'mixed', '改期+课程 → mixed 兜底全量');
eq(P.toolIntentTag('今天天气不错'), '', '纯闲聊 → 空');
eq(P.toolIntentTag(''), '', '空串 → 空');

// 推脱句式：命中固定堵截句才升级，正常答应不误判
eq(P.escalateOnReply('手上没有工具，我改不了'), true, '无工具权限 → 升级');
eq(P.escalateOnReply('我这边没法直接帮你改'), true, '无法直接操作 → 升级');
eq(P.escalateOnReply('好的，我已经记下了'), false, '正常答复 → 不升级');
eq(P.escalateOnReply(''), false, '空 → 不升级');

// 读类问句归类：对应本地读工具，否则空串
eq(P.readQueryTag('我还有几件事'), 'day_brief', '几件事 → day_brief');
eq(P.readQueryTag('这周怎么样'), 'week_digest', '周报 → week_digest');
eq(P.readQueryTag('错题本里有什么'), 'mistake_list', '错题 → mistake_list');
eq(P.readQueryTag('目标进展到哪了'), 'goal_list', '目标 → goal_list');
eq(P.readQueryTag('有哪些定时规则'), 'schedule_list', '规则 → schedule_list');
eq(P.readQueryTag('今天吃什么'), '', '非读类 → 空');

// 摸头冷却状态机：前 4 次 pat，第 5 次 bite 进冷却，冷却期 cooling，过期重置
let st = {};
const t0 = 100000;
for (let i = 1; i <= 4; i++) {
  const r = P.patCooldown(st, t0 + i * 1000, { limit: 5, windowMs: 3000, cooldownMs: 90000 });
  eq(r.action, 'pat', '第 ' + i + ' 次摸头');
  eq(r.count, i, '第 ' + i + ' 次计数');
  st = r.state;
}
const bite = P.patCooldown(st, t0 + 5000, { limit: 5, windowMs: 3000, cooldownMs: 90000 });
eq(bite.action, 'bite', '第 5 次咬手');
eq(bite.cooldownUntil > t0 + 5000, true, '咬手进入冷却');
st = bite.state;
const cool = P.patCooldown(st, t0 + 20000, { limit: 5, windowMs: 3000, cooldownMs: 90000 });
eq(cool.action, 'cooling', '冷却期内只回哼');
const after = P.patCooldown(st, t0 + 100000, { limit: 5, windowMs: 3000, cooldownMs: 90000 });
eq(after.action, 'pat', '冷却到期恢复');
eq(after.count, 1, '过期后计数重置');

if (fails) { console.error('FAILURES:', fails); process.exit(1); }
console.log('PASS: v199 工具可靠性纯函数单测全部通过');
