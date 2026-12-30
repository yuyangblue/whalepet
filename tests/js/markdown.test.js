const assert = require('node:assert/strict');
const path = require('node:path');
const test = require('node:test');
const { pathToFileURL } = require('node:url');

const mdUrl = pathToFileURL(path.join(__dirname, '../../tauri/public/study/md.js')).href;

test('Markdown 渲染：粗体/代码/列表可用，原始 HTML 被转义', async () => {
  const { mdInline, mdBlock } = await import(mdUrl);
  const inline = mdInline('**粗体** <img src=x onerror=alert(1)>');
  assert.match(inline, /<strong>粗体<\/strong>/);
  assert.ok(inline.includes('&lt;img'));
  assert.ok(!inline.includes('<img'));

  const block = mdBlock('- **第一步**\n- `x=1`\n\n> 引用');
  assert.match(block, /<ul class="mk-md-list">/);
  assert.match(block, /<strong>第一步<\/strong>/);
  assert.match(block, /<code class="mk-code">x=1<\/code>/);
});

test('Markdown 渲染：不解析链接/图片，避免协议注入', async () => {
  const { mdInline } = await import(mdUrl);
  const text = mdInline('[x](javascript:alert(1)) ![x](https://a/b.png)');
  assert.ok(!text.includes('<a '));
  assert.ok(!text.includes('<img '));
  assert.ok(text.includes('[x](javascript:alert(1))'));
});
