const test = require('node:test');
const assert = require('node:assert/strict');
const P = require('../../pure.js');

test('explicit task creation with a date enters the tool route', () => {
  const text = '添加一个到23号的任务，是操作系统比赛';
  assert.equal(P.wantsTools(text), true);
  assert.equal(P.intentOf(text), 'propose_todo');
});

test('short checkin follow-up is upgraded only with action context', () => {
  assert.equal(
    P.contextActionIntent('你帮我打上', { recent: '每天一道编程题打卡还没点' }),
    'action_followup'
  );
  assert.equal(P.contextActionIntent('你帮我打上', { recent: '今天天气不错' }), '');
});

test('future approval-card promise from a tool-less chat is unsupported', () => {
  const text = '行，这就去帮你点今天那道编程题的打卡，点完弹确认卡你瞄一眼允许就好了。';
  assert.equal(P.unsupportedActionClaim(text), true);
});

test('QQ runtime status questions enter the plugin read route', () => {
  assert.equal(P.pluginActionIntent('qq启动了吗'), 'plugin_read');
  assert.equal(P.pluginActionIntent('QQ现在连上了吗'), 'plugin_read');
  assert.equal(P.pluginActionIntent('qq在线状态'), 'plugin_read');
});

test('bare textual tool XML is detected as a leaked tool call', () => {
  const text = '<tool name="px_qq_status">\n\n</tool>';
  assert.equal(P.textualToolName(text), 'px_qq_status');
  assert.equal(P.textualToolName('好的，我查一下 <tool name="px_qq_status"></tool>'), 'px_qq_status');
});

test('tool XML examples in explanatory answers are not treated as calls', () => {
  const text = '例如 <tool name="px_qq_status"></tool> 这种标签只是示例，不会真的执行。';
  assert.equal(P.textualToolName(text), '');
  assert.equal(P.stripTextualToolCalls(text), text);
});

test('v240: textual tool calls buried in a long answer are detected and stripped', () => {
  const text = '我刚又去试了一遍，空间那边还是同样的毛病，消息能看但空间没登录。\n'
    + '<tool name="px_qq_qzone">{"count": 10}</tool>\n'
    + '<tool name="px_qq_status">{}</tool>\n'
    + '我先把 QQ 空间访问权限说清楚：需要你现在在 LLBot 里完成扫码登录，'
    + '然后我再帮你重新拉一遍说说列表，不会动你的账号设置。';
  assert.equal(P.textualToolName(text), 'px_qq_qzone');
  const clean = P.stripTextualToolCalls(text);
  assert.doesNotMatch(clean, /<tool\b|px_qq_qzone|px_qq_status/);
  assert.match(clean, /我刚又去试了一遍/);
  assert.match(clean, /不会动你的账号设置/);
});

test('authority block marks stale summary subordinate to current facts', () => {
  const block = P.contextAuthorityBlock({
    now: new Date(2026, 11, 18, 15, 0),
    todos: [{ text: '操作系统比赛', date: '2026-12-23' }],
    dues: [],
    checkins: [{ name: '编程题' }]
  });
  assert.match(block, /2026-12-18/);
  assert.match(block, /操作系统比赛（12-23）/);
  assert.match(block, /编程题/);
  assert.match(block, /用户最新明确纠正/);
  assert.doesNotMatch(block, /六级/);
});

test('connection refused explains local proxy/backend possibility', () => {
  const out = P.friendlyNetworkError('<urlopen error [WinError 10061] 由于目标计算机积极拒绝，无法连接。>');
  assert.match(out, /WinError 10061/);
  assert.match(out, /代理|后端/);
});
