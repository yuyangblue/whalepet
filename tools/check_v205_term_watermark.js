/* v205 学期精确比对 + QQ 水位兜底纯逻辑单测。
   用法：node tools/check_v205_term_watermark.js
*/
'use strict';
const path = require('path');
const P = require(path.join(__dirname, '..', 'pure.js'));

let fails = 0;
function ok(cond, label, detail) {
  if (cond) console.log('PASS', label);
  else { fails++; console.error('FAIL', label, detail !== undefined ? JSON.stringify(detail) : ''); }
}

// 用本地日期构造时间戳
function dt(y, m, d) { return new Date(y, m - 1, d, 12, 0, 0).getTime(); }

// ---- parseTerm ----
ok(P.parseTerm('2026-2027 第 1 学期').ord === 20261, '解析中文学期标签');
ok(P.parseTerm('2025-2026 学年 第二学期').half === '2', '解析“第二学期”');
ok(P.parseTerm({ year: '2026-2027', half: '1' }).ord === 20261, '解析对象学期');
ok(P.parseTerm('') === null && P.parseTerm(null) === null, '空学期返回 null');
ok(P.parseTerm('2026-2027 学年') === null, '缺学期号返回 null');

// ---- 秋季：9 月起应为新学年第 1 学期 ----
ok(P.termMatch('2026-2027 第 1 学期', dt(2026, 9, 15)) === true, '9 月新学期匹配');
ok(P.termMatch('2025-2026 第 2 学期', dt(2026, 9, 15)) === false, '9 月仍是春季课表判过期');
ok(P.termMatch('2026-2027 第 1 学期', dt(2027, 1, 10)) === true, '次年 1 月仍属第一学期');

// ---- 春季：2 月仍按上一秋（避免未开学误报），3 月起切春季 ----
ok(P.termMatch('2025-2026 第 1 学期', dt(2026, 2, 15)) === true, '2 月春季未开学不判过期');
ok(P.termMatch('2025-2026 第 1 学期', dt(2026, 3, 5)) === false, '3 月还停在秋季判过期');
ok(P.termMatch('2025-2026 第 2 学期', dt(2026, 3, 5)) === true, '3 月春季课表匹配');
ok(P.termMatch('2025-2026 第 2 学期', dt(2026, 6, 20)) === true, '6 月仍属春季学期');

// ---- 暑假不判定，交给 120 天兜底 ----
ok(P.termMatch('2025-2026 第 2 学期', dt(2026, 7, 20)) === null, '7 月暑假不做学期判定');
ok(P.termMatch('2025-2026 第 2 学期', dt(2026, 8, 20)) === null, '8 月暑假不做学期判定');

// ---- 提前导入下学期不算过期 ----
ok(P.termMatch('2026-2027 第 2 学期', dt(2027, 1, 10)) === true, '提前导春季学期不判过期');

// ---- 无法判定时不提醒 ----
ok(P.termMatch('', dt(2026, 9, 1)) === null, '无存储学期返回 null');

// ---- 与 courseReminder 联动：过期学期 + 有课也提醒 ----
const NOW = dt(2026, 3, 10);
const r = P.courseReminder({
  bootAt: NOW - 10 * 60000, interacted: true, courseCount: 18,
  termMatch: P.termMatch('2025-2026 第 1 学期', NOW)
}, NOW);
ok(r.should && r.reason === 'stale-term' && r.msg.includes('学期换了'), '3 月秋季旧课表触发换学期提醒', r);

// 暑假 termMatch=null 且有课、导入不久 → 不提醒（reason ok）
const summer = dt(2026, 7, 15);
const rs = P.courseReminder({
  bootAt: summer - 10 * 60000, interacted: true, courseCount: 18,
  lastImportAt: summer - 10 * 86400000, termMatch: null
}, summer);
ok(!rs.should && rs.reason === 'ok', '暑假不被学期判定打扰', rs);

// ---- QQ 水位：有值用值，丢失退化为 24h ----
const t0 = dt(2026, 12, 16);
ok(P.qqWatermark(t0 - 3600000, t0) === t0 - 3600000, '水位存在时沿用');
ok(Math.abs(P.qqWatermark(0, t0) - (t0 - 24 * 3600000)) < 1000, '水位丢失退化最近 24h');
ok(P.qqWatermark(undefined, t0) === t0 - 24 * 3600000, '水位 undefined 同样退化');

if (fails) { console.error('\n%d 项失败', fails); process.exit(1); }
console.log('\n全部通过');
