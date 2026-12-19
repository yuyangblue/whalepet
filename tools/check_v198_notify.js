/* v198 F4 消息到达提醒：纯函数层单测（Node，不碰 DOM/DB）。
   用法：node tools/check_v198_notify.js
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

// 来源标签
eq(P.notifySrcTag('qq'), 'QQ', 'qq -> QQ');
eq(P.notifySrcTag('wx'), '微信', 'wx -> 微信');
eq(P.notifySrcTag('web'), 'web', '其它来源原样');

// 未读聚合：已 ack 不计，连发条数累加
const inbox = [
  { src: 'qq', name: '张三', text: '在吗', unread: 3, acked: false },
  { src: 'wx', name: '李四', text: '收到', unread: 1, acked: false },
  { src: 'qq', name: '王五', text: '已读', unread: 1, acked: true },
];
eq(P.notifyUnread(inbox), { qq: 3, wx: 1 }, '未读聚合排除已 ack');

// 60 秒内同源合并计数
const last = {};
const now = Date.now();
const m1 = P.notifyMerge(last, 'qq', now, 60000);
eq(m1, { merged: false, n: 1 }, '首条不合并');
last['qq'] = now; last['qq:n'] = 1;
const m2 = P.notifyMerge(last, 'qq', now + 10000, 60000);
eq(m2, { merged: true, n: 2 }, '10 秒内合并计数+1');
const m3 = P.notifyMerge(last, 'qq', now + 61000, 60000);
eq(m3, { merged: false, n: 1 }, '超过 60 秒重新计数');

// 气泡文案
eq(P.notifyBubble('QQ', '张三', '在吗', 1), 'QQ · 张三：在吗', '单条文案');
eq(P.notifyBubble('微信', '李四', '吃饭没', 3), '微信 3 条新消息（最新：李四：吃饭没）', '合并文案带计数');

// 离开期间汇总
eq(P.notifyMissedSummary({ qq: 2, wx: 1 }), '你不在的时候 QQ 2 条、微信 1 条', '汇总文案');
eq(P.notifyMissedSummary({}), '', '空汇总为空串');

if (fails) { console.error('FAILURES:', fails); process.exit(1); }
console.log('PASS: v198 提醒纯函数单测全部通过');
