const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

function baseFacts(over) {
  return Object.assign({
    today: '2026-12-20', h: 10, mm: 0, slot: 3, idleMin: 200,
    openTodos: [], soonTodo: null, overdue: [], upcomingClass: null,
    dueSoon: null, pendingCk: [], ckDone: 0, ckTotal: 0, mistakes: 0, goal: null,
  }, over || {});
}

test('快到点的待办优先变成学习提醒，并单独标识 topic/fact', () => {
  const f = baseFacts({
    soonTodo: { id: 't1', text: '高数作业', hm: '10:30' },
    openTodos: [{ id: 't1', text: '高数作业' }, { id: 't2', text: '背单词' }],
  });
  const plan = P.proactivePick(f, { said: [], idleCasualMin: 90 });
  assert.equal(plan.kind, 'study');
  assert.match(plan.topic, /^todo:t1:2026-12-20:10:30/);
  assert.match(plan.fact, /高数作业/);
  assert.match(plan.fact, /10:30/);
});

test('快上课优先于一般待办，倒计时只在三天内提醒', () => {
  const cls = P.proactivePick(baseFacts({
    upcomingClass: { name: '线性代数', start: '10:50', place: '教三 201', left: 50 },
    openTodos: [{ id: 't2', text: '背单词' }],
  }), { said: [] });
  assert.equal(cls.kind, 'study');
  assert.match(cls.topic, /^class:线性代数:10:50/);
  assert.match(cls.fact, /线性代数/);
  assert.match(cls.hint, /50 分钟/);

  const far = P.proactivePick(baseFacts({
    dueSoon: { name: '期末大作业', diff: 6 }, h: 10, idleMin: 10,
  }), { said: [] });
  assert.equal(far, null, '六天后的倒数日不该当成临期提醒');

  const near = P.proactivePick(baseFacts({
    dueSoon: { name: '期末大作业', diff: 2 },
  }), { said: [] });
  assert.equal(near.kind, 'study');
  assert.match(near.topic, /^due:期末大作业:/);
  assert.match(near.fact, /还有 2 天/);
});

test('学习话题说过就不重复；全说过且安静够久才退成闲聊', () => {
  const f = baseFacts({
    soonTodo: { id: 't1', text: '高数作业', hm: '10:30' },
    idleMin: 200,
  });
  const first = P.proactivePick(f, { said: [], idleCasualMin: 90 });
  assert.equal(first.kind, 'study');
  const second = P.proactivePick(f, { said: [first.topic], idleCasualMin: 90 });
  assert.equal(second.kind, 'casual');
  assert.match(second.topic, /^casual:2026-12-20:3/);

  const notIdle = P.proactivePick(f, { said: [first.topic], idleCasualMin: 90 });
  assert.equal(notIdle.kind, 'casual');
  const tooSoon = P.proactivePick(Object.assign({}, f, { idleMin: 20 }),
    { said: [first.topic], idleCasualMin: 90 });
  assert.equal(tooSoon, null);
});

test('打卡进度变化或升级目标下一步会产生新话题，同状态不重复', () => {
  const ck = baseFacts({
    h: 13, pendingCk: ['背单词', '练字'], ckDone: 1, ckTotal: 3,
  });
  const a = P.proactivePick(ck, { said: [], idleCasualMin: 9999 });
  assert.equal(a.kind, 'study');
  assert.match(a.fact, /打卡还差 2 个/);
  assert.match(a.topic, /^ck:2026-12-20:1\/3/);
  const again = P.proactivePick(ck, { said: [a.topic], idleCasualMin: 9999 });
  assert.equal(again, null);

  const progressed = P.proactivePick(Object.assign({}, ck, {
    pendingCk: ['练字'], ckDone: 2,
  }), { said: [a.topic], idleCasualMin: 9999 });
  assert.equal(progressed.kind, 'study');
  assert.match(progressed.topic, /^ck:2026-12-20:2\/3/);

  const goal = P.proactivePick(baseFacts({
    h: 11, openTodos: [], goal: { id: 'g1', title: '搞定线代', step: '看完第三章例题' },
  }), { said: [], idleCasualMin: 9999 });
  assert.equal(goal.kind, 'study');
  assert.match(goal.fact, /搞定线代/);
  assert.match(goal.fact, /看完第三章例题/);
});

test('v275：安静一会儿优先陪伴闲聊，临期事项仍优先，聊过之后再看普通学习提醒', () => {
  const ck = baseFacts({
    h: 13, pendingCk: ['背单词', '练字'], ckDone: 1, ckTotal: 3,
  });
  const casual = P.proactivePick(ck, { said: [] });
  assert.equal(casual.kind, 'casual');
  assert.match(casual.topic, /^casual:2026-12-20:3/);

  const afterCasual = P.proactivePick(ck, { said: [casual.topic] });
  assert.equal(afterCasual.kind, 'study');
  assert.match(afterCasual.fact, /打卡还差 2 个/);

  const urgent = P.proactivePick(baseFacts({
    h: 10, idleMin: 200, soonTodo: { id: 't1', text: '高数作业', hm: '10:30' },
  }), { said: [] });
  assert.equal(urgent.kind, 'study', '快到点的待办仍优先于随口闲聊');

  assert.equal(P.proactivePick(baseFacts({ h: 10, idleMin: 19 }), { said: [] }), null);
  assert.equal(P.proactivePick(baseFacts({ h: 10, idleMin: 20 }), { said: [] }).kind, 'casual');
});

test('凌晨不推错题；时段与专注由上层 proactiveProbe 把关，纯函数只管事实优先级', () => {
  const f = baseFacts({ h: 2, mistakes: 2, idleMin: 500 });
  const noCasual = P.proactivePick(f, { said: [], idleCasualMin: 99999 });
  assert.equal(noCasual, null, '凌晨不该把错题当学习提醒');
  const casual = P.proactivePick(f, { said: [], idleCasualMin: 90 });
  assert.equal(casual.kind, 'casual', '纯函数不判断时段；顶层会在凌晨拦掉');
});
