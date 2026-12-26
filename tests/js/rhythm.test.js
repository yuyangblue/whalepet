const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

function at(hour, minute = 0, day = 18) {
  return new Date(2026, 11, day, hour, minute, 0).getTime();
}

test('对话保护期缩短到 5 分钟，用户直接应答不拦截', () => {
  const now = at(10, 0);
  const state = P.rhythmUserMessage({}, at(9, 57));
  const blocked = P.rhythmDecision({ kind: 'care' }, state, { now });
  assert.equal(blocked.allow, false);
  assert.equal(blocked.reason, 'dialog-protection');

  const later = P.rhythmDecision({ kind: 'care' }, state, { now: at(10, 3) });
  assert.equal(later.allow, true);
  assert.equal(later.reason, 'ready');

  const direct = P.rhythmDecision({ kind: 'direct' }, state, { now });
  assert.equal(direct.allow, true);
  assert.equal(direct.channel, 'bubble');
});

test('普通提醒和危机话术豁免暂停/静音/免打扰', () => {
  const state = { pausedUntilUserReply: true, mutedUntil: at(23, 0) };
  const reminder = P.rhythmDecision(
    { kind: 'transaction', priority: 'P1' },
    state,
    { now: at(15, 0), dnd: true, focusing: true }
  );
  assert.equal(reminder.allow, true);
  assert.equal(reminder.channel, 'notify');

  const crisis = P.rhythmDecision(
    { kind: 'crisis' },
    state,
    { now: at(2, 0), dnd: true }
  );
  assert.equal(crisis.allow, true);
  assert.equal(crisis.reason, 'crisis-exempt');
});

test('未回复温和退避并顺延到活跃时段，午间和睡前不再被切断', () => {
  let state = P.rhythmState({ lastUserReplyAt: at(8, 0) });
  state = P.rhythmAfterSent(state, { kind: 'suggest' }, { now: at(10, 0), frequency: 'normal' });
  assert.equal(state.unanswered, 1);
  assert.equal(state.nextAllowedAt, at(10, 30));

  const tooEarly = P.rhythmDecision({ kind: 'suggest' }, state, { now: at(10, 15) });
  assert.equal(tooEarly.allow, false);
  assert.equal(tooEarly.reason, 'backoff');

  const later = P.rhythmDecision({ kind: 'suggest' }, state, { now: at(10, 30) });
  assert.equal(later.allow, true);

  assert.equal(P.rhythmDeferToWindow(at(12, 30)), at(12, 30));
  assert.equal(P.rhythmDeferToWindow(at(22, 45)), at(22, 45));
  assert.equal(P.rhythmDeferToWindow(at(23, 30)), at(8, 0, 19));
});

test('连续未回不再永久暂停，只把节奏放慢；旧数据里的暂停标记也放行', () => {
  let state = P.rhythmState({ lastUserReplyAt: at(8, 0) });
  for (let i = 0; i < 6; i++) {
    state = P.rhythmAfterSent(state, { kind: 'care' }, { now: at(9 + i, 0), frequency: 'active' });
  }
  assert.equal(state.unanswered, 6);
  assert.equal(state.pausedUntilUserReply, false);
  assert.equal(state.nextAllowedAt, at(14, 45));

  const blocked = P.rhythmDecision({ kind: 'suggest' }, state, { now: at(14, 20) });
  assert.equal(blocked.allow, false);
  assert.equal(blocked.reason, 'backoff');

  const later = P.rhythmDecision({ kind: 'suggest' }, state, { now: at(15, 0) });
  assert.equal(later.allow, true);

  const legacy = P.rhythmDecision({ kind: 'suggest' }, { pausedUntilUserReply: true }, { now: at(15, 0) });
  assert.equal(legacy.allow, true);

  state = P.rhythmUserMessage(state, at(15, 10));
  assert.equal(state.unanswered, 0);
  assert.equal(state.nextAllowedAt, 0);
  assert.equal(state.pausedUntilUserReply, false);
});

test('P1 安静留痕和操作反馈不增加 unanswered', () => {
  const state = P.rhythmAfterSent(
    {},
    { kind: 'transaction', countsResponse: false },
    { now: at(10, 0) }
  );
  assert.equal(state.unanswered, 0);
  assert.equal(state.pausedUntilUserReply, false);
});

test('安静档、专注、离开、重复话题和夜间仍受保护', () => {
  const now = at(10, 0);
  assert.equal(P.rhythmDecision({ kind: 'care' }, {}, { now, frequency: 'quiet' }).reason, 'quiet-mode');
  assert.equal(P.rhythmDecision({ kind: 'care' }, {}, { now, focusing: true }).reason, 'focusing');
  assert.equal(P.rhythmDecision({ kind: 'care' }, {}, { now, presence: 'away' }).reason, 'presence-away');
  assert.equal(
    P.rhythmDecision({ kind: 'suggest', topicKey: 'course' }, {}, { now, topicDuplicate: true }).reason,
    'duplicate-topic'
  );
  assert.equal(P.rhythmDecision({ kind: 'care' }, {}, { now: at(7, 55) }).reason, 'outside-active-hours');
  assert.equal(P.rhythmDecision({ kind: 'care' }, {}, { now: at(23, 5) }).reason, 'outside-active-hours');
});
