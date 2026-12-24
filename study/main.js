/* 鲸鱼娘 · 星海手账 —— 应用入口：注册视图、配置接口、主题与定时刷新。 */
import { $, $$, ICON } from './dom.js';
import { S } from './state.js';
import { configureApi, refresh } from './api.js';
import { toast, askToken, closeModal } from './ui.js';
import { registerView, render, switchView } from './router.js';
import { renderReview } from './views/plan.js';
import { renderCalendarBoard } from './views/calendar.js';
import { renderTodo } from './views/todo.js';
import { renderCheckin } from './views/checkin.js';
import { renderMistake } from './views/mistake.js';
import { renderFocus, updateFocusCountdown } from './views/focus.js';
import { renderPlan } from './views/course.js';
import { renderAI } from './views/ai.js';

registerView('review', renderReview);
registerView('calendar', renderCalendarBoard);
registerView('todo', renderTodo);
registerView('checkin', renderCheckin);
registerView('mistake', renderMistake);
registerView('focus', renderFocus);
registerView('plan', renderPlan);
registerView('ai', renderAI);
configureApi({ toast, askToken, onRender: render });

$$('#nav .nav-i').forEach(b => b.onclick = () => switchView(b.dataset.v));
const statsEl = $('#stats');
if (statsEl) {
  const goCard = el => {
    const card = el && el.closest ? el.closest('[data-go]') : null;
    if (card && statsEl.contains(card)) switchView(card.dataset.go);
  };
  statsEl.addEventListener('click', e => goCard(e.target));
  statsEl.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const card = e.target.closest && e.target.closest('[data-go]');
    if (card && statsEl.contains(card)) { e.preventDefault(); goCard(card); }
  });
}
$('#refresh-btn').onclick = () => refresh(true);
window.addEventListener('focus', () => { if (S.now) refresh(false); });
document.addEventListener('visibilitychange', () => { if (!document.hidden && S.now) refresh(false); });

// 主题：auto（默认，跟随系统）/ dark / light，三态循环
let THEME_MODE = 'auto';
try { THEME_MODE = localStorage.getItem('study-theme') || 'auto'; } catch (e) {}
const darkMQ = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
function applyTheme() {
  const dark = THEME_MODE === 'dark' || (THEME_MODE === 'auto' && !!(darkMQ && darkMQ.matches));
  document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
  const btn = $('#theme-btn');
  if (btn) {
    const icon = THEME_MODE === 'auto' ? 'auto' : (dark ? 'moon' : 'sun');
    const label = THEME_MODE === 'auto' ? '跟随系统' : (dark ? '暗色' : '浅色');
    btn.innerHTML = `${ICON(icon, 'ico-sm')}<span>${label}</span>`;
    btn.title = '点击切换：跟随系统 → 暗色 → 浅色';
  }
}
$('#theme-btn').onclick = () => {
  THEME_MODE = THEME_MODE === 'auto' ? 'dark' : (THEME_MODE === 'dark' ? 'light' : 'auto');
  try { localStorage.setItem('study-theme', THEME_MODE); } catch (e) {}
  applyTheme();
};
if (darkMQ) {
  const onSysChange = () => { if (THEME_MODE === 'auto') applyTheme(); };
  if (darkMQ.addEventListener) darkMQ.addEventListener('change', onSysChange);
  else if (darkMQ.addListener) darkMQ.addListener(onSysChange);
}
applyTheme();
$('#modal').onclick = e => { if (e.target.id === 'modal') closeModal(); };

refresh();
setInterval(() => { if (!document.hidden) refresh(false); }, 30000);
setInterval(updateFocusCountdown, 500);
