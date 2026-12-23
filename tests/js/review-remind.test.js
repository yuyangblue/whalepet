const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

test('v250: 复习提醒提示要求调 review_list、有则督促无则不多说、不重复通知', () => {
  const s = P.reviewRemindTaskPrompt();
  assert.ok(s.length <= 300, 'schedNorm 会把 prompt 截到 300 字，提示词不能超');
  assert.match(s, /review_list/);
  assert.match(s, /先调用/);
  assert.match(s, /逾期/);
  assert.match(s, /没有到期也没有逾期/);
  assert.match(s, /不要调用 notify_user/);
  assert.match(s, /不要说“我去看看”/);
});
