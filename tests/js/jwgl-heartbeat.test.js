const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

const NOW = Date.now();

test('数值 atMs 心跳正常时不误报', () => {
  const r = P.jwglHeartbeat({ state: 'login', atMs: NOW - 10000 }, NOW);
  assert.equal(r.alive, true);
});

test('数值 atMs 超过 30 秒转 error', () => {
  const r = P.jwglHeartbeat({ state: 'login', atMs: NOW - 35000 }, NOW);
  assert.equal(r.alive, false);
  assert.equal(r.state, 'error');
  assert.match(r.msg, /登录窗口关了/);
});

test('旧的字符串 at 不再让心跳永远失效', () => {
  const r = P.jwglHeartbeat({ state: 'login', at: '12:34:56' }, NOW);
  assert.equal(r.alive, true);
});

test('老测试里的数字 at 仍兼容', () => {
  const r = P.jwglHeartbeat({ state: 'login', at: NOW - 35000 }, NOW);
  assert.equal(r.alive, false);
});

test('reading 状态不做心跳兜底', () => {
  const r = P.jwglHeartbeat({ state: 'reading', atMs: NOW - 60000 }, NOW);
  assert.equal(r.alive, true);
});
