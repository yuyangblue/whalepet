/* v199 F2 月/学期汇总纯聚合单测（Node，不碰 DOM/DB）。
   用法：node tools/check_v200_digest.js
   口径：月汇总专注分钟 = 各周之和；日均值按有专注天数摊；最稳一周取活跃天数最多。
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

// 三天：两天有专注，一天空
const days = [
  { date: '2026-12-01', focusMin: 30, focusRounds: 2, done: 2, ckDone: 3, ckTotal: 4 },
  { date: '2026-12-02', focusMin: 60, focusRounds: 3, done: 1, ckDone: 2, ckTotal: 3 },
  { date: '2026-12-03', focusMin: 0, focusRounds: 0, done: 0, ckDone: 0, ckTotal: 2 }
];

const m = P.monthDigest({ days: days, mistakes: { reviewed: 4, due: 1 } });
eq(m.focusMin, 90, '月专注分钟合计');
eq(m.focusRounds, 5, '月专注轮次合计');
eq(m.done, 3, '月完成件数合计');
eq(m.checkin.hit, 5, '月打卡命中合计');
eq(m.checkin.all, 9, '月打卡总数合计');
eq(m.checkin.rate, 56, '月打卡命中率（四舍五入）');
eq(m.activeDays, 2, '有专注天数');
eq(m.dailyAvg, 45, '日均专注（90/2）');
eq(m.bestDay.focusMin, 60, '最佳一天');
eq(m.empty, false, '非空');
eq(m.range, 'month', 'range=month');

// 月内两周分组，学期汇总挑最稳一周：A 周活跃 2 天，B 周活跃 1 天 → A 最稳
const t = P.termDigest({
  days: days,
  weeks: [
    { label: 'W1', days: [days[0], days[1]] },
    { label: 'W2', days: [days[2]] }
  ]
});
eq(t.steadiestWeek.label, 'W1', '最稳一周 = 活跃天数最多');
eq(t.steadiestWeek.activeDays, 2, '最稳一周活跃天数');
eq(t.range, 'term', 'range=term');

// 空数据：全 0，空态，不除零
const e = P.monthDigest({ days: [] });
eq(e.focusMin, 0, '空专注 0');
eq(e.dailyAvg, 0, '空日均不除零');
eq(e.activeDays, 0, '空活跃 0');
eq(e.checkin.rate, null, '空命中率 null');
eq(e.empty, true, '空态标记');

// Markdown：表格顶格、分隔行三横线、前后空行、进展段可空
const md = P.periodMarkdown(m, { title: '月度复盘', start: '2026-12-01', end: '2026-12-31', advice: '稳步推进' });
const lines = md.split('\n');
function has(line) { return lines.includes(line); }
eq(has('| 日期 | 专注 | 完成 | 打卡 |'), true, '表头存在且顶格');
eq(has('| --- | --- | --- | --- |'), true, '分隔行三横线完整');
const ti = lines.findIndex(x => x.startsWith('| 日期'));
eq(lines[ti - 1] === '', true, '表头前有空行');
const sep = ti + 1;
eq(lines[sep + 1].startsWith('| 2026-12-01'), true, '首条数据行');
eq(has('## 进展与建议') && has('稳步推进'), true, '进展段来自模型 advice');
const blankAfter = lines.slice(sep + 1).findIndex(x => x === '');
eq(blankAfter > 0, true, '表格后有空行');

// 空态 Markdown 不出现表格
const emd = P.periodMarkdown(e, { title: '月度复盘' });
eq(emd.includes('| 日期'), false, '空态不输出表格');

console.log(fails ? ('\n' + fails + ' FAIL') : '\nall pass');
process.exit(fails ? 1 : 0);
