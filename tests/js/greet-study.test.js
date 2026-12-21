const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

function at(hm) {
  const [h, m] = hm.split(':').map(Number);
  return new Date(2026, 11, 21, h, m, 0);
}

test('早安：上午在电脑前且当天没发过才发；下午/安静/离开/发过都不发', () => {
  const base = { morning: true, night: true, present: true, dayKey: '2026-12-21' };
  assert.equal(P.greetDue(at('07:00'), {}, base), 'morning');
  assert.equal(P.greetDue(at('10:59'), {}, base), 'morning');
  assert.equal(P.greetDue(at('11:00'), {}, base), '');
  assert.equal(P.greetDue(at('06:59'), {}, base), '');
  assert.equal(P.greetDue(at('08:00'), {}, { ...base, quiet: true }), '');
  assert.equal(P.greetDue(at('08:00'), {}, { ...base, present: false }), '');
  assert.equal(P.greetDue(at('08:00'), { m: '2026-12-21' }, base), '');
  assert.equal(P.greetDue(at('08:00'), { m: '2026-12-20' }, base), 'morning');
  // v243 回归：旧存档 lastM 也要能阻止当天重复早安
  assert.equal(P.greetDue(at('08:00'), { lastM: '2026-12-21' }, base), '');
  assert.equal(P.greetDue(at('08:00'), { lastM: '2026-12-20' }, base), 'morning');
});

test('晚安：22:30–23:30 还在电脑前才提醒休息，同一晚只发一次', () => {
  const base = { morning: true, night: true, present: true, dayKey: '2026-12-21' };
  assert.equal(P.greetDue(at('22:29'), {}, base), '');
  assert.equal(P.greetDue(at('22:30'), {}, base), 'night');
  assert.equal(P.greetDue(at('23:29'), {}, base), 'night');
  assert.equal(P.greetDue(at('23:30'), {}, base), '');
  assert.equal(P.greetDue(at('22:45'), { n: '2026-12-21' }, base), '');
  assert.equal(P.greetDue(at('22:45'), { lastN: '2026-12-21' }, base), '');
  assert.equal(P.greetDue(at('22:45'), {}, { ...base, night: false }), '');
});

test('学习回答：课程名、时长与主题会整理成 day_log 参数', () => {
  const r = P.studyAnswerToLog('今天学了高数和线代，大概两小时', {
    courses: [{ name: '线性代数' }, { name: '高等数学' }]
  });
  assert.ok(r);
  assert.match(r.note, /高数/);
  assert.ok(r.topics.includes('高数') || r.topics.includes('高等数学'));
  assert.ok(r.topics.includes('线代') || r.topics.includes('线性代数'));
  assert.equal(r.study_min, 120);
  assert.ok(!r.topics.includes('大概'));
});

test('学习回答：没有课程名时按片段提炼主题；否认学习记一句备注', () => {
  const r = P.studyAnswerToLog('复习了概率论和英语阅读，学了一个半小时', { courses: [] });
  assert.ok(r);
  assert.equal(r.study_min, 90);
  assert.ok(r.topics.includes('概率论'));
  assert.ok(r.topics.some(x => x.indexOf('英语阅读') >= 0));
  const neg = P.studyAnswerToLog('今天没怎么学，就摸鱼了', { courses: [] });
  assert.ok(neg && neg.topics.length === 0);
  assert.match(neg.note, /摸鱼/);
});

test('学习回答：明显是命令/无关话不自动记，太短的闲聊也不记', () => {
  assert.equal(P.studyAnswerToLog('帮我查一下明天课表', { courses: [] }), null);
  assert.equal(P.studyAnswerToLog('嗯', { courses: [] }), null);
  assert.equal(P.studyAnswerToLog('打开微信', { courses: [] }), null);
  const r = P.studyAnswerToLog('背了30个单词', { courses: [] });
  assert.ok(r && r.topics.length > 0);
  assert.equal(r.study_min, undefined, '30个单词不是 30 分钟');
});
