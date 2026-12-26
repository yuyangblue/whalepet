/* 鲸鱼娘 · 星海手账 —— 全局状态、格式化与纯数据辅助函数。
 * 状态对象 S 保持同一引用，refresh() 用 replaceState 原地更新，模块间共享 live binding。
 */
import { esc, ICON } from './dom.js';

  const uid = () => 'ui:' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2, 8);
  const pad = (n) => String(n).padStart(2, '0');
  const ymd = (d) => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  const WD = ['一', '二', '三', '四', '五', '六', '日'];

let token = '';
try { token = new URLSearchParams(location.search).get('token') || ''; } catch (e) {}
if (!token) { try { token = localStorage.getItem('study-token') || ''; } catch (e) {} }
if (token) { try { localStorage.setItem('study-token', token); } catch (e) {} }

export function getToken() { return token; }
export function setToken(v) {
  token = String(v == null ? '' : v);
  try { if (token) localStorage.setItem('study-token', token); } catch (e) {}
}

export const S = {};
export const RESULT_MAX_IMGS = 6;
export let VIEW = 'review';
export let FOCUS_PLAN_ID = '';
try { FOCUS_PLAN_ID = localStorage.getItem('study-focus-plan') || ''; } catch (e) {}

export function setView(v) { VIEW = v; }
export function setFocusPlan(id) {
  FOCUS_PLAN_ID = id || '';
  try { localStorage.setItem('study-focus-plan', FOCUS_PLAN_ID); } catch (e) {}
}
export function replaceState(next) {
  Object.keys(S).forEach(k => { delete S[k]; });
  Object.assign(S, next || {});
}

  const pad2 = (n) => String(n).padStart(2, '0');
  const fmtClock = (d) => pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());

  function byDateFlat(id) { return ((S.reviewPlans || {}).items || []).find(r => r.id === id) || null; }
  function planLabel(r) { return [r.subject, r.chapter].filter(Boolean).join(' · ') || '学习任务'; }
  // ---------- 课表周次（和桌宠 courseActive 同一套规则） ----------
  function weekOfDate(week1, ds) {
    if (!week1 || !ds) return null;
    const a = new Date(String(week1).slice(0, 10) + 'T00:00:00');
    const b = new Date(String(ds).slice(0, 10) + 'T00:00:00');
    if (isNaN(a.getTime()) || isNaN(b.getTime())) return null;
    const n = Math.floor((b - a) / 86400000 / 7) + 1;
    return n >= 1 && n <= 30 ? n : null;
  }
  function parseWeekTextInput(text) {
    let s = String(text == null ? '' : text).trim();
    if (!s) return [];
    if (s.indexOf('全周') >= 0 || s.indexOf('每周') >= 0) return [];
    s = s.replace(/[，、；;]/g, ',').replace(/[～~—–]/g, '-').replace(/\s+/g, '');
    const odd = s.indexOf('单') >= 0, even = s.indexOf('双') >= 0 && !odd;
    s = s.replace(/[周第()（）单双]/g, '').replace(/星期/g, '');
    if (!s) return [];
    const out = new Set();
    let bad = false;
    s.split(',').forEach(part => {
      if (!part) return;
      let m = part.match(/^(\d+)-(\d+)$/);
      if (m) {
        let a = Number(m[1]), b = Number(m[2]);
        if (b < a) { const t = a; a = b; b = t; }
        for (let w = a; w <= Math.min(b, 30); w++) if (w >= 1) out.add(w);
      } else if (/^\d+$/.test(part)) {
        const w = Number(part);
        if (w >= 1 && w <= 30) out.add(w);
      } else {
        bad = true;
      }
    });
    if (bad) return null;
    let arr = Array.from(out).sort((a, b) => a - b);
    if (odd) arr = arr.filter(w => w % 2 === 1);
    else if (even) arr = arr.filter(w => w % 2 === 0);
    return arr.length ? arr : null;
  }
  function fmtWeeksLabel(ws) {
    const arr = Array.from(new Set((ws || []).map(Number).filter(x => x >= 1 && x <= 30))).sort((a, b) => a - b);
    if (!arr.length) return '';
    const parts = [];
    let a = arr[0], p = arr[0];
    arr.slice(1).concat([null]).forEach(n => {
      if (n !== null && n === p + 1) { p = n; return; }
      parts.push(a === p ? String(a) : a + '-' + p);
      if (n !== null) a = p = n;
    });
    return parts.join(',') + '周';
  }
  function courseWeekText(c) {
    const raw = String((c && (c.rawWeek || c.weekText)) || '').trim();
    if (raw) return /周/.test(raw) ? raw : raw + '周';
    return fmtWeeksLabel(c && c.weeks) || '每周';
  }
  function courseActiveInWeek(c, week) {
    if (!c) return false;
    if (week == null) return true;
    const ws = Array.isArray(c.weeks) ? c.weeks.map(Number).filter(x => x >= 1) : [];
    if (!ws.length) return true;
    return ws.indexOf(Number(week)) >= 0;
  }
  function courseActiveOnDate(c, dateKey) {
    if (!c) return false;
    if (c.onlyDate) return String(c.onlyDate).slice(0, 10) === String(dateKey).slice(0, 10);
    const week1 = S.week1 || '';
    const week = week1 ? weekOfDate(week1, dateKey) : null;
    return courseActiveInWeek(c, week);
  }
  // 待办按时间排序：有具体提醒用提醒时间，否则用日期当天末尾，没有日期排最后
  // 待办时间归一：at 里的日期/时间优先，其次 date；不补 23:59 这类假时间
  function todoDateTime(t) {
    const at = String((t && t.at) || '').trim();
    const d = String((t && t.date) || '').trim();
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(at)) return { day: at.slice(0, 10), hm: at.slice(11, 16) };
    if (/^\d{2}:\d{2}/.test(at) && /^\d{4}-\d{2}-\d{2}$/.test(d)) return { day: d, hm: at.slice(0, 5) };
    if (/^\d{4}-\d{2}-\d{2}$/.test(d)) return { day: d, hm: '' };
    if (/^\d{4}-\d{2}-\d{2}/.test(at)) return { day: at.slice(0, 10), hm: '' };
    return { day: '', hm: '' };
  }
  function todoSortKey(t) {
    const x = todoDateTime(t);
    if (!x.day) return '9999-99-99 99:99';
    // 只写日期的当天排最前（相当于当天 00:00，不是 23:59）；写了具体时间的按时分排
    return x.day + ' ' + (x.hm || '');
  }
  function sortTodosByTime(list, mode) {
    const arr = list.slice();
    if (mode === 'default') return arr;
    const NONE = '9999-99-99 99:99';
    const dated = arr.filter(t => todoSortKey(t) !== NONE);
    const undated = arr.filter(t => todoSortKey(t) === NONE);
    const dir = mode === 'time-desc' ? -1 : 1;
    dated.sort((a, b) => dir * todoSortKey(a).localeCompare(todoSortKey(b)));
    return dated.concat(undated); // 没写日期/提醒的永远排在最后
  }
  function weekdayOf(dateStr) {
    if (!dateStr) return '';
    const d = new Date(dateStr + 'T00:00:00');
    return isNaN(d.getTime()) ? '' : '周' + WD[(d.getDay() + 6) % 7];
  }
  function fmtStamp(iso) {
    if (!iso) return '';
    const s = String(iso);
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(s)) return s.slice(5, 16).replace('T', ' ');
    return s;
  }
  function fmtMMSS(sec) {
    sec = Math.max(0, Math.ceil(Number(sec) || 0));
    return pad2(Math.floor(sec / 60)) + ':' + pad2(sec % 60);
  }
  function fmtDur(sec, min) {
    if (sec === null || sec === undefined) return (Number(min) || 0) + ' 分钟';
    sec = Math.max(0, Math.round(Number(sec) || 0));
    if (sec < 60) return sec + ' 秒';
    const m = Math.floor(sec / 60), s = sec % 60;
    return s ? (m + ' 分 ' + s + ' 秒') : (m + ' 分钟');
  }
  function planMetaLine(r, today) {
    const due = !r.done && r.date && r.date <= today;
    return `<div class="meta pd-meta">
      ${r.done ? '<span class="tag ok">已完成</span>' : ''}
      ${r.date ? `<span class="tag${due ? ' warn' : ''}">${esc(r.date)} ${weekdayOf(r.date)}${due ? ' · 到期' : ''}</span>` : ''}
      ${r.at ? `<span class="tag">提醒 ${esc(String(r.at).replace('T', ' '))}</span>` : ''}
      ${r.priority ? `<span class="tag ${r.priority === 2 ? 'danger' : 'warn'}">${r.priority === 2 ? '紧急' : '重要'}</span>` : ''}
    </div>`;
  }
  function stageStat(r) {
    const st = Array.isArray(r.stages) ? r.stages : [];
    if (!st.length) return '0 个';
    return st.filter(s => s.done).length + '/' + st.length + ' 完成';
  }
  function planStageList(r, opName, withDel) {
    const stages = Array.isArray(r.stages) ? r.stages : [];
    if (!stages.length) return '<div class="muted">还没有小阶段，可以先加一个（比如「看例题」「默写公式」）</div>';
    return stages.map(s => `<div class="pd-stage${s.done ? ' done' : ''}">
      <button class="chk${s.done ? ' on' : ''}" data-op="${opName}" data-plan="${esc(r.id)}" data-stage="${esc(s.id)}" title="${s.done ? '取消完成' : '完成这个小阶段'}">${ICON('check')}</button>
      <div class="grow"><div class="pd-st-text">${esc(s.text)}</div>
        <div class="pd-st-meta">${s.done ? '已完成 ' + esc(fmtStamp(s.doneAt)) : '待完成'}</div></div>
      ${withDel ? `<button class="btn sm danger" data-op="pd-stage-del" data-plan="${esc(r.id)}" data-stage="${esc(s.id)}" title="删掉这个小阶段">${ICON('trash')}删</button>` : ''}
    </div>`).join('');
  }
  const REC_LABEL = { stage_add: '加阶段', stage_done: '完成阶段', stage_undo: '取消完成', stage_del: '删阶段', focus: '专注' };

  function mistakeKind(m) { return m && m.kind === 'doubt' ? 'doubt' : 'mistake'; }
  function mistakeKindLabel(m) { return mistakeKind(m) === 'doubt' ? '疑惑' : '错题'; }
  function mistakeCategory(m) { return (m && m.category) || '未分类'; }
  function mistakeTags(m) { return Array.isArray(m && m.tags) ? m.tags : []; }

  function focusResultNorm(v) {
    const x = v && typeof v === 'object' ? v : {};
    const text = String(x.text || '');
    const images = (Array.isArray(x.images) ? x.images : []).filter(im =>
      im && /^focus\/[a-f0-9]{16,64}\.(jpg|jpeg|png|webp|gif)$/.test(String(im.file || ''))
    ).slice(0, RESULT_MAX_IMGS).map(im => ({
      file: String(im.file), name: String(im.name || ''), mime: String(im.mime || '')
    }));
    return { text, images };
  }
  function hasFocusResult(v) {
    const x = focusResultNorm(v);
    return !!(x.text.trim() || x.images.length);
  }

  function mediaUrl(file) {
    return '/api/study/media/' + String(file || '').split('/').map(encodeURIComponent).join('/')
      + '?token=' + encodeURIComponent(getToken());
  }

  function resultImagesHtml(images, preview) {
    return `<div class="fx-thumbs">${(images || []).map(im => {
      const src = mediaUrl(im.file);
      return `<div class="fx-thumb-wrap"><img class="fx-thumb" src="${esc(src)}" alt="${esc(im.name || '成果图片')}"${preview ? ` data-preview-src="${esc(src)}"` : ''}></div>`;
    }).join('')}</div>`;
  }

export {
  uid, pad, ymd, WD, pad2, fmtClock,
  byDateFlat, planLabel, weekOfDate, parseWeekTextInput, fmtWeeksLabel,
  courseWeekText, courseActiveInWeek, courseActiveOnDate,
  todoDateTime, todoSortKey, sortTodosByTime, weekdayOf, fmtStamp, fmtMMSS, fmtDur,
  planMetaLine, stageStat, planStageList, REC_LABEL,
  mistakeKind, mistakeKindLabel, mistakeCategory, mistakeTags,
  focusResultNorm, hasFocusResult, mediaUrl, resultImagesHtml
};
