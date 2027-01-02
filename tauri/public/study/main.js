/* 鲸鱼娘 · 星海手账 —— 应用入口：注册视图、配置接口、主题与定时刷新。 */
import { $, $$, ICON } from './dom.js';
import { S } from './state.js';
import { configureApi, refresh, api } from './api.js';
import { toast, askToken, closeModal } from './ui.js';
import { registerView, render, switchView } from './router.js';
import { renderReview } from './views/plan.js?v=22';
import { renderCalendarBoard } from './views/calendar.js';
import { renderTodo } from './views/todo.js';
import { renderCheckin } from './views/checkin.js?v=22';
import { renderHistory } from './views/history.js?v=1';
import { renderMistake } from './views/mistake.js?v=3';
import { renderFocus, updateFocusCountdown } from './views/focus.js';
import { renderPlan } from './views/course.js?v=2';
import { renderAI } from './views/ai.js';

registerView('review', renderReview);
registerView('calendar', renderCalendarBoard);
registerView('todo', renderTodo);
registerView('checkin', renderCheckin);
registerView('history', renderHistory);
registerView('mistake', renderMistake);
registerView('focus', renderFocus);
registerView('plan', renderPlan);
registerView('ai', renderAI);
configureApi({ toast, askToken, onRender: render });

$$('#nav .nav-i').forEach(b => b.onclick = () => switchView(b.dataset.v));
try {
  if (window.__TAURI__ && window.__TAURI__.event && window.__TAURI__.event.listen) {
    window.__TAURI__.event.listen('open-study-view', ev => {
      const v = ev && ev.payload;
      if (v && v !== 'settings') switchView(String(v));
    });
  }
} catch (e) { /* ignore */ }
// 按需创建学习窗时，Jump 事件可能早于脚本加载；就绪后主动拉取一次待处理跳转。
try {
  if (window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke) {
    window.__TAURI__.core.invoke('study_ready').then(pending => {
      if (!pending || !pending.event) return;
      if (pending.event === 'open-study-view' && pending.payload) switchView(String(pending.payload));
      if (pending.event === 'open-study-settings') {
        window.dispatchEvent(new CustomEvent('open-study-settings-pending'));
      }
    }).catch(() => {});
  }
} catch (e) { /* ignore */ }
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
// 设置页「手账外观」与左下角主题按钮共用同一个开关
window.__setStudyTheme = (mode) => {
  THEME_MODE = mode === 'dark' || mode === 'light' ? mode : 'auto';
  try { localStorage.setItem('study-theme', THEME_MODE); } catch (e) {}
  applyTheme();
};
$('#theme-btn').onclick = () => {
  window.__setStudyTheme(THEME_MODE === 'auto' ? 'dark' : (THEME_MODE === 'dark' ? 'light' : 'auto'));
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

// v278：专注状态双向同步。桌宠/外部接口在另一进程暂停、继续或结束专注时，
// 轻量轮询只盯状态签名，有变化才重拉完整状态；正计时推进不触发重绘。
let FOCUS_PROBING = false;
function focusSigOf(f, e) {
  const a = f ? [f.at || 0, f.status || '', f.paused ? 1 : 0, f.countup ? 1 : 0,
    f.todo || '', f.kind || '', f.planId || '', f.minutes || 0, f.totalSec || 0].join('|') : '';
  const b = e ? [e.recAt || 0, e.todo || '', e.kind || '', e.mins || 0].join('|') : '';
  return a + ';' + b;
}
async function probeFocusSync() {
  if (document.hidden || !S.now || FOCUS_PROBING) return;
  FOCUS_PROBING = true;
  try {
    const r = await api('GET', '/api/study/focus?ts=' + Date.now());
    if (!r || !r.ok) return;
    if (focusSigOf(r.focus || null, r.ended || null) !== focusSigOf(S.focus || null, S.ended || null)) {
      await refresh(false);
    }
  } catch (e) { /* ignore */ } finally { FOCUS_PROBING = false; }
}
setInterval(probeFocusSync, 2000);
