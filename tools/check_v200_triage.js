/* v200 QQ 只读巡检纯逻辑：指纹去重 / 水位兜底 / 三段分级。
   用法：node tools/check_v200_triage.js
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
const NOW = Date.now();

// 指纹
eq(P.qqFingerprint({ msg_id: '123' }), '123', '指纹取 msg_id');
eq(P.qqFingerprint({ id: '456' }), '456', '指纹回退 id');
eq(P.qqFingerprint({}), '', '无 id 空指纹');

// 水位兜底
eq(P.qqWatermark(NOW - 10000, NOW), NOW - 10000, '水位有效保留');
eq(P.qqWatermark(0, NOW), NOW - 24 * 3600000, '水位丢失兜底 24 小时');

// 分级
eq(P.qqTriage({ chat_type: 'private', text: '在吗' }).tier, 'reply', '私聊 → 要回');
eq(P.qqTriage({ message_type: 'private', text: '几点' }).tier, 'reply', '私聊回退字段');
eq(P.qqTriage({ mentionMe: true, text: '@你 看下选课' }).tier, 'group-mention', '群被@ → 群里有事');
eq(P.qqTriage({ text: '作业交了没' }).tier, 'reply', '关键词 → 要回');
eq(P.qqTriage({ text: '明天组会几点？' }).tier, 'reply', '问句+关键词 → 要回');
eq(P.qqTriage({ text: '哈哈哈哈' }).tier, 'ignore', '群闲聊 → 不用管');
eq(P.qqTriage({ text: '表情包链接' }).tier, 'ignore', '链接卡片 → 不用管');

console.log(fails ? ('\n失败 ' + fails) : '\n全部通过');
process.exit(fails ? 1 : 0);
