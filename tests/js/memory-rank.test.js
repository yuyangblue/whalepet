const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

const NOW = new Date('2026-12-18T10:00:00+08:00').getTime();
const day = n => new Date(NOW - n * 864e5).toISOString();

function item(over) {
  return Object.assign({
    text: '', kind: 'fact', tags: [], aliases: [], weight: 3, confidence: 0.8,
    uses: 0, createdAt: day(1), expiresAt: null, deleted: false
  }, over);
}

test('同一 query 的评分顺序稳定，过期和低置信条目不自动召回', () => {
  const items = [
    item({ id: 'weak', text: '用户喜欢手账风', confidence: 0.3 }),
    item({ id: 'expired', text: '用户喜欢手账风过期约定', expiresAt: day(1) }),
    item({ id: 'fresh', text: '用户喜欢手账风界面和胶带贴纸', weight: 5, uses: 8, createdAt: day(0) }),
    item({ id: 'old', text: '用户喜欢手账风格', weight: 3, createdAt: day(120) })
  ];
  const opts = { now: NOW, limit: 4 };
  const first = P.rankMemories(items, '手账风界面', opts).map(x => x.item.id);
  const second = P.rankMemories(items, '手账风界面', opts).map(x => x.item.id);
  assert.deepEqual(first, second);
  assert.equal(first[0], 'fresh');
  assert.ok(!first.includes('weak'));
  assert.ok(!first.includes('expired'));
});

test('标签和别名命中参与排序', () => {
  const items = [
    item({ id: 'text', text: '常用 Python 写算法' }),
    item({ id: 'alias', text: '脑电竞赛技术栈', aliases: ['SSVEP', '脑电'] }),
    item({ id: 'tag', text: '某个项目', tags: ['数模', '微电网'] })
  ];
  const ids = P.rankMemories(items, '脑电 SSVEP', { now: NOW }).map(x => x.item.id);
  assert.equal(ids[0], 'alias');
  assert.ok(ids.includes('tag') === false);
});

test('无主题后台任务只兜底高权重长期记忆，不注入全量', () => {
  const items = [
    item({ id: 'low', text: '今天喝了豆浆', weight: 2 }),
    item({ id: 'high', text: '用户是人工智能专业学生，关注算法竞赛', weight: 5, confidence: 0.9 })
  ];
  const block = P.buildMemoryBlock(items, '', { now: NOW, fallback: true });
  assert.match(block, /人工智能/);
  assert.doesNotMatch(block, /豆浆/);
});

test('删除记忆不参与召回', () => {
  const items = [item({ id: 'dead', text: '已删除的偏好', deleted: true })];
  assert.equal(P.rankMemories(items, '偏好', { now: NOW }).length, 0);
});
