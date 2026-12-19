/* v199a/b 纯逻辑单测：课表提醒节奏 + 导入卡状态映射 + 心跳兜底。
   用法：node tools/check_v199_course.js
*/
'use strict';
const path = require('path');
const P = require(path.join(__dirname, '..', 'pure.js'));

let fails = 0;
function ok(cond, label, detail) {
  if (cond) console.log('PASS', label);
  else { fails++; console.error('FAIL', label, detail || ''); }
}

const NOW = Date.now();
const DAY = 86400000;

// ---- v199a 提醒节奏 ----
// 启动 8 分钟内不出
ok(!P.courseReminder({ bootAt: NOW, interacted: true, courseCount: 0 }, NOW).should, '启动 8 分钟内不打扰');
// 没有交互不出
ok(!P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: false, courseCount: 0 }, NOW).should, '无交互不出');
// 当天已提醒过
ok(!P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: true, courseCount: 0, lastRemindAt: NOW - 3600000 }, NOW).should, '当天已提醒不再出');
// 空课表 → 出
const r1 = P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: true, courseCount: 0 }, NOW);
ok(r1.should && r1.reason === 'empty', '空课表提醒', r1);
// 学期过期 → 文案不同
const r2 = P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: true, courseCount: 5, termMatch: false }, NOW);
ok(r2.should && r2.reason === 'stale-term' && r2.msg.includes('学期换了'), '学期过期提醒', r2);
// 超 120 天没导
const r3 = P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: true, courseCount: 5, lastImportAt: NOW - 130 * DAY }, NOW);
ok(r3.should && r3.reason === 'stale-old', '超 120 天提醒', r3);
// 课表正常 → 不出
ok(!P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: true, courseCount: 5, lastImportAt: NOW - 10 * DAY, termMatch: true }, NOW).should, '课表正常不打扰');
// 连拒 3 次静默 30 天
const r4 = P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: true, courseCount: 0, dismissStreak: 3, dismissAt: NOW - 10 * DAY }, NOW);
ok(!r4.should && r4.reason === 'cooldown', '连拒 3 次静默 30 天');
// 静默期满恢复
const r5 = P.courseReminder({ bootAt: NOW - 10 * 60000, interacted: true, courseCount: 0, dismissStreak: 3, dismissAt: NOW - 31 * DAY }, NOW);
ok(r5.should, '静默期满恢复提醒');

// ---- v199b 卡片状态映射 ----
const cIdle = P.jwglCard({ state: 'idle' });
ok(cIdle.action === 'open' && cIdle.btn === '打开登录窗口', 'idle 卡片');
const cDone = P.jwglCard({ state: 'done', items: 18, term: '2026-2027 第 1 学期' });
ok(cDone.action === 'merge' && cDone.title.includes('18') && cDone.title.includes('第 1 学期'), 'done 卡片', cDone);
const cQuery = P.jwglCard({ state: 'query' });
ok(cQuery.action === 'retry' && cQuery.btn.includes('重新读取'), 'query 卡片');
const cErr = P.jwglCard({ state: 'error', msg: '登录态掉了' });
ok(cErr.action === 'retry' && cErr.body === '登录态掉了', 'error 卡片');

// ---- 心跳兜底 ----
const hAlive = P.jwglHeartbeat({ state: 'login', at: NOW - 10000 }, NOW);
ok(hAlive.alive, '登录中 10 秒心跳正常');
const hDead = P.jwglHeartbeat({ state: 'login', at: NOW - 35000 }, NOW);
ok(!hDead.alive && hDead.state === 'error' && hDead.msg.includes('登录窗口关了'), '30 秒无心跳转 error');
const hReading = P.jwglHeartbeat({ state: 'reading', at: NOW - 60000 }, NOW);
ok(hReading.alive, 'reading 态不做心跳兜底');

console.log(fails ? ('\n失败 ' + fails) : '\n全部通过');
process.exit(fails ? 1 : 0);
