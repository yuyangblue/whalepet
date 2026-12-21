const test = require('node:test');
const assert = require('node:assert/strict');

const P = require('../../pure.js');

test('工具承诺：只说要查/看看/稍等且无结果才识别，结果句和闲聊不误伤', () => {
  for (const s of [
    '好的，我去查一下课表。',
    '稍等，我帮你看看。',
    '让我先看看你的记忆',
    '我这就去帮你查一下',
    '我先查一下',
    '帮我看一下',
    '我去查一下，马上回来',
    '我查一下，好了告诉你',
  ]) {
    assert.equal(P.looksLikeToolPromise(s), true, s);
  }
  for (const s of [
    '我去休息了',
    '我看了你的记忆，里面写着高数',
    '我已经查到了，明天没课',
    '我查了一下，明天没课',
    '今天天气不错',
    '我看了一下代码',
    '我帮你找到了',
    '我确认一下，你是说明天吗？',
    '让我看看，你今天没有待办。',
    '查好了，一切正常。',
  ]) {
    assert.equal(P.looksLikeToolPromise(s), false, s);
  }
});

test('流式轮遇到“我去查一下”会升级到带工具的 Agent 重跑', () => {
  assert.equal(P.escalateOnReply('好的，我去查一下你的待办。'), true);
  assert.equal(P.escalateOnReply('稍等，我帮你看看。'), true);
  assert.equal(P.escalateOnReply('我今天有点累，先陪你聊会儿。'), false);
});

test('v245: 没工具时“切到工具模式才能写设置，我这就去试试”也升级到 Agent', () => {
  const text = '想给群 1007681145 开免打扰。我得切到工具模式，才能把这条设置写进去，我这就去试试。';
  assert.equal(P.escalateOnReply(text), true);
  assert.equal(P.looksLikeToolPromise(text), true);
  assert.equal(P.escalateOnReply('已经帮你把群免打扰开好了。'), false);
});

test('工具意图覆盖看看/画像/安排/换装等自然说法', () => {
  assert.equal(P.wantsTools('帮我看看我的画像'), true);
  assert.equal(P.wantsTools('今天有什么安排'), true);
  assert.equal(P.wantsTools('帮我换装'), true);
  assert.equal(P.wantsTools('今天天气不错'), false);
  assert.equal(P.toolIntentTag('帮我看看我的画像'), 'memory');
  assert.equal(P.toolIntentTag('明天有什么课'), 'course');
});
