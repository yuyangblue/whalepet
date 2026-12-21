const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

test('v246: 每日好友动态提示要求调工具、展示多条动态、不重复通知', () => {
  const s = P.friendDigestTaskPrompt();
  assert.ok(s.length <= 300, 'schedNorm 会把 prompt 截到 300 字，提示词不能超');
  assert.match(s, /qq_qzone_friends/);
  assert.match(s, /先调用/);
  assert.match(s, /1～6 条/);
  assert.match(s, /不要编/);
  assert.match(s, /不要调用 notify_user/);
  assert.match(s, /不要只说“我去看看”/);
});
