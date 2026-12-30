/* 鲸鱼娘 · 星海手账 —— 本机接口封装、统一写入与刷新调度。
 * 所有写入统一走 /api/study/apply -> DomainService.apply，与桌宠/外部 AI 同一份数据。
 */
import { $ } from './dom.js';
import { S, uid, fmtClock, replaceState, getToken, setToken } from './state.js';

const hooks = { toast: () => {}, askToken: () => {}, onRender: () => {} };
export function configureApi(next) { if (next) Object.assign(hooks, next); }

export async function api(method, path, body) {
  const r = await fetch(path, {
    method, cache: 'no-store',
    headers: { 'X-Study-Token': getToken(), 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined
  });
  return r.json().catch(() => ({ ok: false, err: '服务没返回合法数据' }));
}
export async function apply(kind, payload) {
  const res = await api('POST', '/api/study/apply',
    Object.assign({ kind, op_id: uid() }, payload || {}));
  if (!res.ok) hooks.toast(res.err || '没写成，稍后再试');
  return res;
}
export async function applyQuiet(kind, payload) {
  return api('POST', '/api/study/apply', Object.assign({ kind, op_id: uid() }, payload || {}));
}

let REFRESHING = null, REFRESH_PENDING = false;
// 刷新：真实重新拉取 /api/study/state（带防缓存时间戳），有可见反馈与并发保护
export async function refresh(manual) {
  if (REFRESHING) {
    if (manual) REFRESH_PENDING = true;
    return REFRESHING;
  }
  const btn = $('#refresh-btn'), syncEl = $('#sync');
  if (manual) {
    if (syncEl) syncEl.textContent = '正在刷新…';
    if (btn) { btn.classList.add('spin'); btn.disabled = true; }
  }
  REFRESHING = (async () => {
    let ok = false;
    try {
      const r = await api('GET', '/api/study/state?ts=' + Date.now());
      if (r.ok && r.state) {
        replaceState(r.state);
        if (!getToken() && S.token) setToken(S.token);
        const st = fmtClock(new Date());
        if (syncEl) {
          syncEl.textContent = '已同步 ' + st;
          syncEl.title = '最后刷新 ' + st + '（点右上方刷新按钮可手动刷新）';
        }
        window.__studyRefreshAt = Date.now();
        window.__studyRefreshCount = (window.__studyRefreshCount || 0) + 1;
        if (manual) hooks.toast('已刷新（' + st + '）');
        ok = true;
        hooks.onRender();
      } else {
        if (syncEl) syncEl.textContent = r.err || '连接失败';
        if (manual || !window.__studyRefreshFailShown) {
          hooks.toast(r.err || '连不上桌宠的数据，请确认桌宠在运行');
          window.__studyRefreshFailShown = true;
        }
        if (r.err && /token/.test(r.err)) hooks.askToken();
      }
    } catch (e) {
      if (syncEl) syncEl.textContent = '刷新失败（点刷新按钮重试）';
      if (manual) hooks.toast('刷新失败，请检查桌宠是否在运行');
    } finally {
      REFRESHING = null;
      if (manual && btn) { btn.classList.remove('spin'); btn.disabled = false; }
      if (REFRESH_PENDING) { REFRESH_PENDING = false; setTimeout(() => refresh(false), 30); }
    }
    return ok;
  })();
  return REFRESHING;
}
