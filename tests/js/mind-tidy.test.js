const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const appSrc = fs.readFileSync(path.join(__dirname, '../../app.js'), 'utf8');
const start = appSrc.indexOf('  function mindTidyRule() {');
const end = appSrc.indexOf('  function mindTidyUndo() {');
assert.ok(start >= 0 && end > start, '找不到 mindTidy 频率函数');
const code = appSrc.slice(start, end);

function makeRuntime() {
  const ctx = {
    DB: { sched: [] },
    saved: 0,
    bubbles: [],
    renders: 0,
    schedList() { return ctx.DB.sched; },
    saveDB() { ctx.saved++; },
    showBubble(text) { ctx.bubbles.push(text); },
    renderTasks() {},
    renderMindTidy() { ctx.renders++; }
  };
  vm.createContext(ctx);
  vm.runInContext(code + '\nthis.mindTidyRule = mindTidyRule; this.mindTidyFreq = mindTidyFreq; this.mindTidySetFreq = mindTidySetFreq; this.ensureMindTidyAuto = ensureMindTidyAuto;', ctx);
  return ctx;
}

test('记忆整理频率：无规则默认关闭，设为每天会创建规则', () => {
  const ctx = makeRuntime();
  assert.equal(ctx.mindTidyFreq(), 'off');
  assert.equal(ctx.mindTidySetFreq('daily'), 'daily');
  assert.equal(ctx.DB.sched.length, 1);
  assert.equal(ctx.DB.sched[0].op, 'mindtidy');
  assert.equal(ctx.DB.sched[0].kind, 'daily');
  assert.equal(ctx.DB.sched[0].time, '03:30');
  assert.equal(ctx.DB.sched[0].enabled, true);
});

test('记忆整理频率：周/关切换更新同一规则', () => {
  const ctx = makeRuntime();
  ctx.mindTidySetFreq('weekly');
  const rule = ctx.DB.sched[0];
  assert.equal(rule.kind, 'weekly');
  assert.deepEqual(Array.from(rule.days), [7]);
  assert.equal(ctx.mindTidyFreq(), 'weekly');
  assert.equal(ctx.mindTidySetFreq('off'), 'off');
  assert.equal(rule.enabled, false);
  assert.equal(ctx.mindTidyFreq(), 'off');
  assert.ok(ctx.saved >= 2);
  assert.ok(ctx.renders >= 2);
});

test('自动整理启动自愈：缺失/停用/周规则都恢复为每天 03:30', () => {
  const ctx = makeRuntime();
  ctx.DB.sched.push({ id: 'old', title: '记忆整理', kind: 'weekly', time: '16:00',
                      enabled: false, action: 'say', op: 'mindtidy', quiet: false, days: [1] });
  assert.equal(ctx.ensureMindTidyAuto(), 1);
  const rule = ctx.DB.sched.find(x => x.title === '记忆整理');
  assert.equal(rule.kind, 'daily');
  assert.equal(rule.time, '03:30');
  assert.equal(rule.enabled, true);
  assert.equal(rule.action, 'local');
  assert.equal(rule.quiet, true);
  assert.equal(rule.days, undefined);
  assert.equal(ctx.ensureMindTidyAuto(), 0);
});

const undoStart = appSrc.indexOf('  function mindTidyUndo() {');
const undoEnd = appSrc.indexOf('  function renderMindTidy() {');
assert.ok(undoStart >= 0 && undoEnd > undoStart, '找不到 mindTidyUndo');
const undoCode = appSrc.slice(undoStart, undoEnd);

test('记忆整理撤销：恢复记忆与性格快照，重复撤销被拒绝', () => {
  const snapshot = {
    mem: { items: [{ id: 'old' }] },
    memFile: 'old-file',
    persona: { tone: 'warm', cling: 1, extra: '' }
  };
  const ctx = {
    DB: { mem: { items: [{ id: 'new' }] }, memFile: 'new-file',
          mindTidy: { undo: snapshot, undone: false } },
    calls: [],
    memWriteFile() { ctx.calls.push('memWriteFile'); },
    saveDB() { ctx.calls.push('saveDB'); },
    renderMemo() { ctx.calls.push('renderMemo'); },
    renderMind() { ctx.calls.push('renderMind'); },
    renderMindTidy() { ctx.calls.push('renderMindTidy'); },
    personaApply(patch, quiet, opts) {
      ctx.calls.push(['personaApply', patch, quiet, opts]);
    },
    mindTidyState() { return ctx.DB.mindTidy; }
  };
  vm.createContext(ctx);
  vm.runInContext('let memSyncSeq = 0;\n' + undoCode + '\nthis.undo = mindTidyUndo;', ctx);

  const first = ctx.undo();
  assert.equal(first.ok, true);
  assert.equal(ctx.DB.mem.items[0].id, 'old');
  assert.equal(ctx.DB.memFile, 'old-file');
  assert.equal(ctx.DB.mindTidy.undone, true);
  assert.ok(ctx.calls.includes('memWriteFile'));
  const personaCall = ctx.calls.find(x => Array.isArray(x) && x[0] === 'personaApply');
  assert.ok(personaCall);
  assert.equal(personaCall[1].tone, 'warm');
  assert.equal(personaCall[3].why, '撤销记忆整理');

  const second = ctx.undo();
  assert.equal(second.ok, false);
  assert.match(second.err, /没有可撤销/);
});

const weekStart = appSrc.indexOf('  function mindWeekDigest(week) {');
const weekEnd = appSrc.indexOf('  /* 学习记录摘要：');
assert.ok(weekStart >= 0 && weekEnd > weekStart, '找不到 mindWeekDigest');
const weekCode = appSrc.slice(weekStart, weekEnd);

test('画像整理材料：本周学习总结包含时长和每日内容', () => {
  const ctx = {};
  vm.createContext(ctx);
  vm.runInContext(weekCode + '\nthis.digest = mindWeekDigest;', ctx);
  const text = ctx.digest({
    ok: true, total_min: 120, class_min: 60, study_min: 20, focus_min: 40,
    days: [
      { day: '2026-12-22', topics: [], note: '复习' },
      { day: '2026-12-21', topics: ['数学'], note: '真题' }
    ]
  });
  assert.match(text, /^本周学习总结：合计 120 分钟/);
  assert.match(text, /上课 60 \+ 自述自习 20 \+ 专注 40/);
  assert.match(text, /12-21 数学：真题/);
  assert.match(text, /12-22 复习/);
  assert.equal(ctx.digest(null), '');
  assert.equal(ctx.digest({ ok: false }), '');
});
