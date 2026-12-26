// 学习平台安全 Markdown 子集：先转义，再做白名单内联/块级替换。
// 不支持原始 HTML、链接、图片，避免 XSS 与依赖引入。

const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

function escText(value) {
  return String(value == null ? '' : value).replace(/[&<>"']/g, c => ESC_MAP[c]);
}

export function mdInline(value) {
  const stash = [];
  let text = escText(value);
  text = text.replace(/`([^`\n]+)`/g, (_, code) => {
    stash.push('<code class="mk-code">' + code + '</code>');
    return '\u0001' + (stash.length - 1) + '\u0001';
  });
  text = text.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>');
  text = text.replace(/~~([^~\n]+)~~/g, '<del>$1</del>');
  text = text.replace(/\u0001(\d+)\u0001/g, (_, i) => stash[Number(i)] || '');
  return text;
}

export function mdBlock(value) {
  const lines = String(value == null ? '' : value).replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let para = [];
  let list = null;
  let code = null;

  function flushPara() {
    if (!para.length) return;
    out.push('<p>' + para.join('<br>') + '</p>');
    para = [];
  }
  function flushList() {
    if (!list) return;
    out.push('<' + list.tag + ' class="mk-md-list">' + list.items.join('') + '</' + list.tag + '>');
    list = null;
  }
  function flush() {
    flushPara();
    flushList();
  }

  for (const raw of lines) {
    const line = String(raw || '');
    if (/^```/.test(line.trim())) {
      if (code !== null) {
        out.push('<pre class="code mk-codeblock"><code>' + code.join('\n') + '</code></pre>');
        code = null;
      } else {
        flush();
        code = [];
      }
      continue;
    }
    if (code !== null) {
      code.push(escText(line));
      continue;
    }
    if (!line.trim()) { flush(); continue; }
    const heading = line.match(/^\s*(#{1,6})\s+(.+)$/);
    if (heading) {
      flush();
      out.push('<div class="mk-md-h">' + mdInline(heading[2].trim()) + '</div>');
      continue;
    }
    const ul = line.match(/^\s*[-*]\s+(.+)$/);
    const ol = line.match(/^\s*\d+[.)]\s+(.+)$/);
    if (ul || ol) {
      flushPara();
      const tag = ul ? 'ul' : 'ol';
      if (!list || list.tag !== tag) { flushList(); list = { tag, items: [] }; }
      list.items.push('<li>' + mdInline((ul || ol)[1].trim()) + '</li>');
      continue;
    }
    flushList();
    para.push(mdInline(line.trim()));
  }
  if (code !== null) {
    out.push('<pre class="code mk-codeblock"><code>' + code.join('\n') + '</code></pre>');
  }
  flush();
  return out.join('');
}
