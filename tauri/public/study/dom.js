/* 鲸鱼娘 · 星海手账 —— DOM / 转义 / 统一内联 SVG 图标 */
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ICON = (name, cls) => `<svg class="ico${cls ? ' ' + cls : ''}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  const emptyHtml = (text, sub) => `<div class="empty"><div class="empty-art">${ICON('whale-sleep')}</div><div class="empty-t">${esc(text)}</div>${sub ? `<div class="empty-s">${esc(sub)}</div>` : ''}</div>`;
export { $, $$, esc, ICON, emptyHtml };
