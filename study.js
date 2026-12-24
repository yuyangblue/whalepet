/* 鲸鱼娘 · 星海手账 v267
 * 所有写入统一走 /api/study/apply -> DomainService.apply，与桌宠/外部 AI 同一份数据。
 */
(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const ICON = (name, cls) => `<svg class="ico${cls ? ' ' + cls : ''}" aria-hidden="true"><use href="#i-${name}"></use></svg>`;
  const emptyHtml = (text, sub) => `<div class="empty"><div class="empty-art">${ICON('whale-sleep')}</div><div class="empty-t">${esc(text)}</div>${sub ? `<div class="empty-s">${esc(sub)}</div>` : ''}</div>`;
  const uid = () => 'ui:' + Date.now().toString(36) + ':' + Math.random().toString(36).slice(2, 8);
  const pad = (n) => String(n).padStart(2, '0');
  const ymd = (d) => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  const WD = ['一', '二', '三', '四', '五', '六', '日'];

  let TOKEN = new URLSearchParams(location.search).get('token') || '';
  if (!TOKEN) { try { TOKEN = localStorage.getItem('study-token') || ''; } catch (e) {} }
  if (TOKEN) { try { localStorage.setItem('study-token', TOKEN); } catch (e) {} }
  function askToken() {
    modal(`<h3>需要本机 token</h3>
      <p class="muted">正常情况下入口会自动带上。若你是用浏览器直接打开，请到桌宠「更多设置 → 学习平台接口」复制 token 填在下面。</p>
      <div class="field" style="margin-top:10px"><label>本机 token</label><input id="tk-in" type="text" placeholder="粘贴 token"></div>
      <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">确定</button></div>`);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = () => {
      const v = ($('#tk-in').value || '').trim();
      if (!v) { toast('请填 token'); return; }
      TOKEN = v;
      try { localStorage.setItem('study-token', TOKEN); } catch (e) {}
      closeModal();
      refresh();
    };
    const inp = $('#tk-in'); if (inp) inp.focus();
  }
  let S = {};          // 完整状态
  let VIEW = 'review';
  let CAL_VIEW = new Date(); // 日历总览当前月
  let SEL_DAY = '';     // 日历总览选中日期
  let REVIEW_MODE = 'date'; // 学习计划查看方式：date 按日期 / subject 按科目
  let SUBJECT = '';     // 错题/疑惑科目筛选
  let MK_KIND = '';     // ''=全部, mistake=错题, doubt=疑惑
  let MK_CATEGORY = ''; // 分类筛选
  let MK_TAG = '';      // 标签筛选
  let MK_ADD_KIND = 'mistake';
  const MK_CATEGORY_DEFAULTS = ['概念', '计算', '审题', '思路', '公式', '记忆', '其他'];
  let TODO_SORT = 'time-asc'; // 待办排序：time-asc / time-desc / default
  let PLAN_WEEK = null; // 课表查看第几周；null=跟随当前周
  let FOCUS_PLAN_ID = '';
  try { FOCUS_PLAN_ID = localStorage.getItem('study-focus-plan') || ''; } catch (e) {}
  let REFRESHING = null, REFRESH_PENDING = false;
  let FX_ENDING = false, FX_AUTO_AT = 0;
  const pad2 = (n) => String(n).padStart(2, '0');
  const fmtClock = (d) => pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':' + pad2(d.getSeconds());

  async function api(method, path, body) {
    const r = await fetch(path, {
      method, cache: 'no-store',
      headers: { 'X-Study-Token': TOKEN, 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined
    });
    return r.json().catch(() => ({ ok: false, err: '服务没返回合法数据' }));
  }
  async function apply(kind, payload) {
    const res = await api('POST', '/api/study/apply',
      Object.assign({ kind, op_id: uid() }, payload || {}));
    if (!res.ok) toast(res.err || '没写成，稍后再试');
    return res;
  }
  async function applyQuiet(kind, payload) {
    return api('POST', '/api/study/apply', Object.assign({ kind, op_id: uid() }, payload || {}));
  }
  // 刷新：真实重新拉取 /api/study/state（带防缓存时间戳），有可见反馈与并发保护
  async function refresh(manual) {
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
          S = r.state;
          if (!TOKEN && S.token) TOKEN = S.token;
          const st = fmtClock(new Date());
          if (syncEl) {
            syncEl.textContent = '已同步 ' + st;
            syncEl.title = '最后刷新 ' + st + '（点右上方 ↻ 可手动刷新）';
          }
          window.__studyRefreshAt = Date.now();
          window.__studyRefreshCount = (window.__studyRefreshCount || 0) + 1;
          if (manual) toast('已刷新（' + st + '）');
          ok = true;
          render();
        } else {
          if (syncEl) syncEl.textContent = r.err || '连接失败';
          if (manual || !window.__studyRefreshFailShown) {
            toast(r.err || '连不上桌宠的数据，请确认桌宠在运行');
            window.__studyRefreshFailShown = true;
          }
          if (r.err && /token/.test(r.err)) askToken();
        }
      } catch (e) {
        if (syncEl) syncEl.textContent = '刷新失败（点 ↻ 重试）';
        if (manual) toast('刷新失败，请检查桌宠是否在运行');
      } finally {
        REFRESHING = null;
        if (manual && btn) { btn.classList.remove('spin'); btn.disabled = false; }
        if (REFRESH_PENDING) { REFRESH_PENDING = false; setTimeout(() => refresh(false), 30); }
      }
      return ok;
    })();
    return REFRESHING;
  }
  let toastTimer;
  function toast(msg) {
    const el = $('#toast');
    el.innerHTML = `${ICON('whale', 'toast-ico')}<span>${esc(msg)}</span>`;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
  }
  function modal(html, cls) {
    const box = $('#modal-box');
    box.className = 'modal' + (cls ? ' ' + cls : '');
    box.innerHTML = `<button class="modal-x" id="modal-x" type="button" title="关闭" aria-label="关闭">${ICON('close')}</button><div class="modal-body">${html}</div>`;
    $('#modal').hidden = false;
    const mx = $('#modal-x'); if (mx) mx.onclick = closeModal;
  }
  function closeModal() { $('#modal').hidden = true; }

  // 公共：新增条目弹窗
  function formModal(title, fields, onOk) {
    const f = fields.map(x => {
      const id = 'f_' + x.name;
      let ctl;
      if (x.type === 'textarea') ctl = `<textarea id="${id}" placeholder="${esc(x.ph || '')}">${esc(x.val || '')}</textarea>`;
      else if (x.type === 'select') ctl = `<select id="${id}">${x.options.map(o =>
        `<option value="${esc(o.v)}"${String(o.v) === String(x.val) ? ' selected' : ''}>${esc(o.t)}</option>`).join('')}</select>`;
      else ctl = `<input id="${id}" type="${x.type || 'text'}" value="${esc(x.val || '')}" placeholder="${esc(x.ph || '')}">`;
      return `<div class="field"><label>${esc(x.label)}</label>${ctl}</div>`;
    }).join('');
    modal(`<h3>${esc(title)}</h3>${f}<div class="foot">
      <button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">保存</button></div>`);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = async () => {
      const data = {};
      fields.forEach(x => { data[x.name] = $('#f_' + x.name).value.trim(); });
      const r = await onOk(data);
      if (r && r.ok !== false) { closeModal(); toast(r.summary || '已保存'); await refresh(); }
    };
  }

  // ---------- 通用头部统计 ----------
  function renderStats() {
    const rp = S.reviewPlans || { items: [], dueCount: 0, doneCount: 0 };
    const todos = (S.todos || []).filter(t => !t.done);
    const cks = S.checkinTasks || [];
    const cksDone = cks.filter(c => c.done).length;
    const focus = S.focusToday || { mins: 0, rounds: 0 };
    const mkDue = (S.mistakes || []).filter(m => m.due).length;
    const cards = [
      { k: '今日该复习', v: rp.dueCount, u: '条', c: 'sky', i: 'book' },
      { k: '未完成待办', v: todos.length, u: '件', c: 'cream', i: 'todo' },
      { k: '今日打卡', v: cksDone + '/' + cks.length, u: '', c: 'mint', i: 'stamp' },
      { k: '今日专注', v: focus.mins, u: '分钟', c: 'coral', i: 'focus' },
      { k: '今日到期错题/疑惑', v: mkDue, u: '道', c: 'lilac', i: 'starfish' }
    ];
    $('#stats').innerHTML = cards.map((c, idx) =>
      `<div class="stat ${c.c}" style="--i:${idx}"><span class="stat-ico">${ICON(c.i)}</span><div class="k">${c.k}</div><div class="v">${c.v}${c.u ? `<small>${c.u}</small>` : ''}</div></div>`).join('');
    const badges = {
      review: rp.dueCount || '', todo: todos.length || '', checkin: cksDone + '/' + cks.length,
      mistake: mkDue || '', focus: focus.mins ? focus.mins + '′' : '', plan: ''
    };
    Object.keys(badges).forEach(k => { const e = $('#nav-' + k); if (e) e.textContent = badges[k]; });
  }

  // ---------- 视图 1：学习计划（手动排期日历 + 拖拽 + AI 帮排） ----------
  function planSortByImportance(a, b) {
    return (Number(a.priority || 0) - Number(b.priority || 0)) * -1;
  }
  function renderPlanGroups(items, today) {
    const byDate = REVIEW_MODE !== 'subject';
    const groups = {};
    items.forEach(r => {
      const key = byDate ? (r.date || '未排期') : (r.subject || '未分类');
      (groups[key] = groups[key] || []).push(r);
    });
    const keys = Object.keys(groups);
    if (byDate) keys.sort((a, b) => (a === '未排期' ? 1 : b === '未排期' ? -1 : a.localeCompare(b)));
    else keys.sort((a, b) => (a === '未分类' ? 1 : b === '未分类' ? -1 : a.localeCompare(b, 'zh')));
    return keys.map(k => {
      const arr = groups[k].slice();
      if (byDate) {
        arr.sort((a, b) => (Number(b.priority || 0) - Number(a.priority || 0))
          || (String(a.subject || '')).localeCompare(String(b.subject || ''), 'zh'));
      } else {
        arr.sort((a, b) => (String(a.date || '9999')).localeCompare(String(b.date || '9999'))
          || (Number(b.priority || 0) - Number(a.priority || 0)));
      }
      let head;
      if (byDate) {
        const d = new Date(k === '未排期' ? today : k + 'T00:00:00');
        const wd = k === '未排期' ? '' : '周' + WD[(d.getDay() + 6) % 7];
        const due = k !== '未排期' && k <= today;
        head = `<div class="grp-h"><b>${esc(k)}</b>${wd ? `<span class="muted">${wd}</span>` : ''}${k === today ? '<span class="tag warn">今天</span>' : (due ? '<span class="tag danger">已到期</span>' : '')}<em>${arr.length} 条</em></div>`;
      } else {
        head = `<div class="grp-h"><b>${esc(k)}</b><em>${arr.length} 条</em></div>`;
      }
      return `<div class="plan-group">${head}${arr.map(r => itemRow(r, 'review-full')).join('')}</div>`;
    }).join('');
  }
  function renderReview() {
    const rp = S.reviewPlans || { items: [], due: [], dueCount: 0, overdueCount: 0, doneCount: 0 };
    const items = rp.items || [];
    const today = (S.now && S.now.date) || ymd(new Date());
    let html = `<div class="card"><h2>今日该过 <span class="hint">${rp.dueCount} 条到期${rp.overdueCount ? ' · ' + rp.overdueCount + ' 条逾期' : ''}，点圆圈标完成</span></h2>`;
    if (!rp.due || !rp.due.length) html += emptyHtml('今天没有到期的复习，先排点计划吧', '喝口水，或者翻开下面的计划便签');
    else html += rp.due.map(r => itemRow(r, 'review')).join('');
    html += `</div>`;

    const modes = [['date', '按日期'], ['subject', '按科目']];
    html += `<div class="card"><h2>全部学习计划 <span class="hint">共 ${items.length} 条 · 已完成 ${rp.doneCount} 条 · 点条目看详情与小阶段</span></h2>
      <div class="plan-bar">
        <div class="chips plan-modes">${modes.map(([v, t]) =>
          `<span class="chip${REVIEW_MODE === v ? ' on' : ''}" data-mode="${v}">${t}</span>`).join('')}</div>
        <div class="row"><button class="btn pri sm" id="rp-add">${ICON('plus')}添加任务</button><button class="btn sm" id="rp-ai">${ICON('magic')}AI 帮排期</button><button class="btn sm" id="rp-overdue" title="把所有逾期的未完成学习计划顺延到今天">${ICON('refresh')}逾期顺延到今天</button></div>
      </div>`;
    if (!items.length) html += emptyHtml('还没有学习计划，点「添加任务」排一条', '把第一张便签贴进星海手账吧');
    else html += renderPlanGroups(items, today);
    html += `</div>`;
    $('#view').innerHTML = html;

    $('#rp-add').onclick = () => reviewForm(null, today);
    $('#rp-ai').onclick = aiReviewForm;
    $('#rp-overdue').onclick = async () => {
      const r = await apply('review_shift', { days: 0, only_overdue: true });
      if (r && r.ok) { toast(r.summary || '已顺延'); await refresh(); } else if (r) toast(r.err || '顺延失败');
    };
    $$('.plan-modes .chip').forEach(c => c.onclick = () => { REVIEW_MODE = c.dataset.mode; renderReview(); });
    bindItemOps('review');
  }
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
  function setFocusPlan(id) {
    FOCUS_PLAN_ID = id || '';
    try { localStorage.setItem('study-focus-plan', FOCUS_PLAN_ID); } catch (e) {}
  }
  function switchView(v) {
    VIEW = v;
    $$('#nav .nav-i').forEach(x => x.classList.toggle('on', x.dataset.v === v));
    render();
  }
  function gotoFocusPlan(id) { setFocusPlan(id || ''); switchView('focus'); }
  function openPlanDetail(id, keepStageText) {
    const r = byDateFlat(id);
    if (!r) { closeModal(); toast('这条学习计划已经不在了'); return; }
    const today = (S.now && S.now.date) || ymd(new Date());
    const stages = Array.isArray(r.stages) ? r.stages : [];
    const doneN = stages.filter(s => s.done).length;
    const pct = stages.length ? Math.round(doneN / stages.length * 100) : 0;
    const records = Array.isArray(r.records) ? r.records : [];
    const recHtml = records.length ? records.slice().reverse().slice(0, 15).map(e => {
      const ftext = String(e.text || '').trim();
      const defaultFocusText = e.type === 'focus' && /^专注 \d+ (秒|分钟)$/.test(ftext);
      const er = e.type === 'focus' ? focusResultNorm(e.result) : null;
      const hasEr = er && hasFocusResult(er);
      return `<div class="pd-rec">
        <span class="tag ${e.type === 'focus' || e.type === 'stage_done' ? 'ok' : ''}">${esc(REC_LABEL[e.type] || e.type || '记录')}</span>
        ${e.type === 'focus' && e.sec !== undefined ? `<span class="tag">${fmtDur(e.sec, e.min)}</span>` : ''}
        ${defaultFocusText ? '' : `<span class="pd-rec-t">${esc(ftext)}</span>`}
        <span class="pd-rec-at">${esc(fmtStamp(e.at))}</span>
        ${hasEr ? `<div class="pd-rec-result">
          ${er.text.trim() ? `<div class="fx-result-text">${esc(er.text)}</div>` : ''}
          ${er.images.length ? resultImagesHtml(er.images, false) : ''}
        </div>` : ''}
      </div>`;
    }).join('') : '<div class="muted">还没有记录；完成小阶段或做一轮专注后会自动记下</div>';
    modal(`<h3>${esc(planLabel(r))} ${r.done ? '<span class="tag ok">已完成</span>' : ''}</h3>
      ${planMetaLine(r, today)}
      ${r.note ? `<div class="pd-note">${esc(r.note)}</div>` : '<div class="muted">（没有备注）</div>'}
      <div class="pd-sec">
        <div class="pd-sec-h"><b>小阶段</b><span class="muted">${doneN}/${stages.length}${stages.length ? ' · ' + pct + '%' : ''}</span></div>
        ${stages.length ? `<div class="bar"><i style="width:${pct}%"></i></div>` : ''}
        <div class="pd-stages">${planStageList(r, 'pd-stage', true)}</div>
        <div class="row" style="margin-top:8px"><input id="pd-stage-input" class="grow" placeholder="加一个小阶段，如「看例题」「默写公式」" value="${esc(keepStageText || '')}">
          <button class="btn pri sm" id="pd-stage-add">添加</button></div>
      </div>
      <div class="pd-sec">
        <div class="pd-sec-h"><b>记录</b><span class="muted">${records.length} 条</span></div>
        <div class="pd-recs">${recHtml}</div>
      </div>
      <div class="foot"><button class="btn danger" id="pd-del">删除</button><button class="btn" id="pd-edit">编辑</button><button class="btn" id="pd-close">关闭</button><button class="btn pri" id="pd-focus">进入专注</button></div>`, 'modal-wide');
    const keepVal = () => { const i = $('#pd-stage-input'); return i ? i.value : ''; };
    $('#pd-close').onclick = closeModal;
    $('#pd-focus').onclick = () => { closeModal(); gotoFocusPlan(id); };
    $('#pd-edit').onclick = () => { closeModal(); reviewForm(r); };
    $('#pd-del').onclick = async () => {
      if (!confirm('删掉这条学习计划？')) return;
      const x = await apply('review_delete', { id });
      if (x && x.ok) { closeModal(); toast(x.summary || '已删除'); await refresh(); }
    };
    $('#pd-stage-add').onclick = async () => {
      const text = ($('#pd-stage-input').value || '').trim();
      if (!text) { toast('先写小阶段内容'); return; }
      const x = await apply('review_stage_add', { id, text });
      if (x && x.ok) { toast(x.summary || '已添加'); await refresh(); openPlanDetail(id); }
    };
    $('#pd-stage-input').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('#pd-stage-add').click(); } };
    $$('#modal-box [data-op="pd-stage"]').forEach(b => b.onclick = async () => {
      const keep = keepVal();
      const x = await apply('review_stage_toggle', { id, stage_id: b.dataset.stage });
      if (x && x.ok) { toast(x.summary || '已记录'); await refresh(); openPlanDetail(id, keep); }
    });
    $$('#modal-box [data-op="pd-stage-del"]').forEach(b => b.onclick = async () => {
      if (!confirm('删掉这个小阶段？')) return;
      const keep = keepVal();
      const x = await apply('review_stage_delete', { id, stage_id: b.dataset.stage });
      if (x && x.ok) { toast(x.summary || '已删除'); await refresh(); openPlanDetail(id, keep); }
    });
  }
  // 内嵌月历日期选择器（用于添加/编辑学习任务弹窗）
  function bindDatePicker(initial) {
    let picked = initial || '';
    let view = new Date((picked || ((S.now && S.now.date) || ymd(new Date()))) + 'T00:00:00');
    const draw = () => {
      const today = (S.now && S.now.date) || ymd(new Date());
      $('#dp-title').textContent = view.getFullYear() + ' 年 ' + (view.getMonth() + 1) + ' 月';
      const first = new Date(view.getFullYear(), view.getMonth(), 1);
      const start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7));
      let html = WD.map(w => `<div class="dow">周${w}</div>`).join('');
      for (let i = 0; i < 42; i++) {
        const d = new Date(start); d.setDate(start.getDate() + i);
        const k = ymd(d);
        html += `<div class="dcell${d.getMonth() !== view.getMonth() ? ' out' : ''}${k === today ? ' today' : ''}${k === picked ? ' sel' : ''}" data-day="${k}">${d.getDate()}</div>`;
      }
      $('#dp-grid').innerHTML = html;
      $$('#dp-grid .dcell').forEach(el => {
        el.onclick = () => { picked = el.dataset.day; draw(); };
      });
      const cur = $('#dp-cur');
      if (cur) cur.textContent = picked ? '已选 ' + picked + '（周' + WD[(new Date(picked + 'T00:00:00').getDay() + 6) % 7] + '）' : '点日期选择';
    };
    $('#dp-prev').onclick = () => { view = new Date(view.getFullYear(), view.getMonth() - 1, 1); draw(); };
    $('#dp-next').onclick = () => { view = new Date(view.getFullYear(), view.getMonth() + 1, 1); draw(); };
    $('#dp-today').onclick = () => {
      const tk = (S.now && S.now.date) || ymd(new Date());
      picked = tk; view = new Date(tk + 'T00:00:00'); draw();
    };
    draw();
    return { get: () => picked };
  }
  function reviewForm(r, date) {
    const today = (S.now && S.now.date) || ymd(new Date());
    const initDate = (r && r.date) || date || today;
    modal(`<h3>${r ? '编辑学习计划' : '添加学习任务'}</h3>
      <div class="field"><label>科目</label><input id="f_subject" value="${esc(r ? r.subject : '')}" placeholder="如 高数 / 英语"></div>
      <div class="field"><label>章节 / 主题</label><input id="f_chapter" value="${esc(r ? r.chapter : '')}" placeholder="如 第三章 积分"></div>
      <div class="field"><label>日期 <span class="muted" id="dp-cur"></span></label>
        <div class="dpick">
          <div class="dpick-head">
            <div class="row"><button class="btn sm" type="button" id="dp-prev" aria-label="上个月">${ICON('chev-left')}</button><b id="dp-title"></b><button class="btn sm" type="button" id="dp-next" aria-label="下个月">${ICON('chev-right')}</button></div>
            <button class="btn sm" type="button" id="dp-today">今天</button>
          </div>
          <div class="cal dpick-grid" id="dp-grid"></div>
        </div>
      </div>
      <div class="field"><label>提醒时间（可选）</label><input id="f_at" type="time" value="${r && r.at ? esc(String(r.at).slice(11, 16)) : ''}" style="width:150px"></div>
      <div class="field"><label>优先级</label><select id="f_priority">
        <option value="0">普通</option><option value="1">重要</option><option value="2">紧急</option></select></div>
      <div class="field"><label>备注</label><textarea id="f_note" placeholder="要复习什么、做哪几道题…">${esc(r ? r.note : '')}</textarea></div>
      ${r ? '' : `<div class="field"><label>小阶段（可选，一行一个）</label><textarea id="f_stages" placeholder="看例题\n默写公式\n做课后题"></textarea>
        <div class="muted" style="margin-top:4px">加好后在任务详情里也能继续添加、打勾完成或删除。</div></div>`}
      <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">保存</button></div>`);
    $('#f_priority').value = String(r ? (r.priority || 0) : 0);
    const picker = bindDatePicker(initDate);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = async () => {
      const subject = $('#f_subject').value.trim(), chapter = $('#f_chapter').value.trim();
      if (!subject && !chapter) { toast('科目或章节至少填一个'); return; }
      const d = { subject, chapter, date: picker.get(), at: $('#f_at').value || '',
        priority: Number($('#f_priority').value || 0), note: $('#f_note').value.trim() };
      if (!r) {
        const stages = ($('#f_stages').value || '').split(/\r?\n/).map(s => s.trim()).filter(Boolean).slice(0, 30);
        if (stages.length) d.stages = stages;
      }
      const res = r ? await apply('review_update', Object.assign({ id: r.id }, d)) : await apply('review_add', d);
      if (res && res.ok) { closeModal(); toast(res.summary || '已保存'); await refresh(); }
      else if (res) toast(res.err || res.summary || '保存失败');
    };
  }
  function todoForm(r) {
    const x = todoDateTime(r);
    modal(`<h3>改待办</h3>
      <div class="field"><label>内容</label><input id="f_td_text" value="${esc(r.text || '')}"></div>
      <div class="field"><label>日期</label><input id="f_td_date" type="date" value="${esc(x.day)}"></div>
      <div class="field"><label>具体时间（可选）</label><input id="f_td_time" type="time" value="${esc(x.hm)}"></div>
      <div class="muted">只填日期就是当天待办；填了时间才精确到分钟；两个都空就是无日期待办。</div>
      <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">保存</button></div>`);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = async () => {
      const text = $('#f_td_text').value.trim(), d = $('#f_td_date').value, tm = $('#f_td_time').value;
      if (!text) { toast('待办内容不能空着'); return; }
      if (tm && !d) { toast('填具体时间前先选日期'); return; }
      const payload = { id: r.id, text, date: tm ? '' : d, at: tm ? d + 'T' + tm : '', clear_at: !tm };
      const res = await apply('todo_update', payload);
      if (res && res.ok) { closeModal(); toast(res.summary || '已保存'); await refresh(); }
      else if (res) toast(res.err || res.summary || '保存失败');
    };
  }
  function aiReviewForm() {
    const today = (S.now && S.now.date) || ymd(new Date());
    modal(`<h3>${ICON('magic')} AI 帮排学习计划</h3>
      <p class="muted">把你想复习的科目/章节交给桌宠或外部 AI（Cursor、GPT、豆包等），让它生成下面的 JSON 再粘贴进来；也可以直接填一条。</p>
      <div class="field"><label>排期 JSON（数组）</label>
        <textarea id="ai-items" style="min-height:120px" placeholder='[{"subject":"高数","chapter":"第三章 积分","date":"${today}","stages":["看例题","默写公式"]}]'></textarea></div>
      <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">排进去</button></div>`);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = async () => {
      let items;
      try { items = JSON.parse($('#ai-items').value); }
      catch (e) { toast('JSON 格式不对'); return; }
      if (!Array.isArray(items)) { toast('要是一个数组 []'); return; }
      const r = await apply('review_plan_ai', { items });
      if (r && r.ok) { closeModal(); toast(r.summary || '排好了'); await refresh(); }
      else if (r) toast(r.err || r.summary || '没排进去');
    };
  }

  // ---------- 视图 2：任务与待办 ----------
  function renderTodo() {
    const all = S.todos || [];
    const open = sortTodosByTime(all.filter(t => !t.done), TODO_SORT);
    const done = sortTodosByTime(all.filter(t => t.done), TODO_SORT);
    const today = (S.now && S.now.date) || ymd(new Date());
    const overdue = open.filter(t => { const x = todoDateTime(t); return !!x.day && x.day < today; });
    let html = `<div class="card"><h2>新增待办</h2>
      <div class="row td-addbar"><input id="td-text" class="grow" placeholder="写下新愿望…"><input id="td-date" type="date" style="width:150px"><button class="btn pri" id="td-add">${ICON('plus')}添加</button></div></div>`;
    html += `<div class="card"><h2>待完成 <span class="hint">${open.length} 件${overdue.length ? ' · ' + overdue.length + ' 件逾期' : ''}</span></h2>
      <div class="row td-toolbar"><span class="muted">排序</span>
        <select id="td-sort" style="width:auto">
          <option value="time-asc"${TODO_SORT === 'time-asc' ? ' selected' : ''}>按时间：最早在前</option>
          <option value="time-desc"${TODO_SORT === 'time-desc' ? ' selected' : ''}>按时间：最晚在前</option>
          <option value="default"${TODO_SORT === 'default' ? ' selected' : ''}>添加顺序</option>
        </select>
        <span class="muted">只写日期的排当天最前，写了具体时间按时分排；没写日期/提醒的排最后</span></div>`;
    html += open.length ? open.map(t => itemRow(t, 'todo')).join('') : emptyHtml('暂无待办', '在便签条上写下第一件想做的事');
    html += `</div>`;
    html += `<div class="card"><h2>已完成 <span class="hint">${done.length} 件</span></h2>`;
    html += done.length ? done.map(t => itemRow(t, 'todo')).join('') : emptyHtml('还没有完成的', '盖下第一枚 DONE 印章吧');
    html += `</div>`;
    $('#view').innerHTML = html;
    const ts = $('#td-sort');
    if (ts) ts.onchange = () => { TODO_SORT = ts.value || 'time-asc'; renderTodo(); };
    $('#td-add').onclick = async () => {
      const text = $('#td-text').value.trim(), date = $('#td-date').value;
      if (!text) { toast('先写要做的事'); return; }
      const r = await apply('todo_add', { text, date });
      if (r.ok) { $('#td-text').value = ''; toast(r.summary || '加好了'); await refresh(); }
    };
    $('#td-text').onkeydown = e => { if (e.key === 'Enter') $('#td-add').click(); };
    bindItemOps('todo');
  }

  // ---------- 视图 3：打卡与习惯 ----------
  function renderCheckin() {
    const cks = S.checkinTasks || [];
    const ckToday = (S.now && S.now.date) || ymd(new Date());
    const cksDone = cks.filter(c => c.done).length;
    const ckPct = cks.length ? Math.round(cksDone / cks.length * 100) : 0;
    const last7 = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date(ckToday + 'T00:00:00'); d.setDate(d.getDate() - i);
      last7.push({ k: ymd(d), lb: WD[(d.getDay() + 6) % 7], today: i === 0 });
    }
    let html = `<div class="card"><h2>新增打卡习惯</h2>
      <div class="row"><input id="ck-name" class="grow" placeholder="如 每天背单词"><button class="btn pri" id="ck-add">${ICON('plus')}添加</button></div></div>`;
    html += `<div class="card"><h2>每日打卡 <span class="hint">${cksDone}/${cks.length} 今天已打 · 点「专注」进入打卡专注模式并跳到专注页</span></h2>
      <div class="ck-hero">
        <div class="ck-ring" style="--pct:${ckPct}%"><div class="ck-ring-in">${ICON('whale')}<b>${cksDone}/${cks.length}</b><span>今日完成</span></div></div>
        <div class="ck-hero-tx"><span class="ck-kicker">${ICON('stamp')}今日打卡集章册</span>
          <b>${cks.length ? (cksDone >= cks.length ? '今天全部盖章完成啦！' : '今天还有 ' + (cks.length - cksDone) + ' 枚小星星等你盖') : '还没有打卡习惯'}</b>
          <p>每完成一天就盖一颗星，连续的小火苗会越长越旺；点「专注」还能边计时边打卡。</p></div>
      </div>`;
    html += cks.length ? cks.map(c => {
      const stamps = last7.map(d => {
        const done = !!(c.days && c.days[d.k]);
        return `<span class="ck-stamp${done ? ' done' : ''}${d.today ? ' today' : ''}" title="${esc(d.k)} ${done ? '已打卡' : '未打卡'}"><i>${done ? ICON('star') : ''}</i><small>${d.lb}</small></span>`;
      }).join('');
      return `<div class="item${c.done ? ' done' : ''}">
      <button class="chk${c.done ? ' on' : ''}" data-op="ck-mark" data-id="${esc(c.id)}">${ICON('check')}</button>
      <div class="body"><div class="t">${esc(c.name)}</div>
        <div class="meta"><span class="tag${c.streak ? ' ok' : ''} ck-streak-tag">${ICON('crown')}连续 ${c.streak} 天</span><span>累计 ${c.total} 天</span><span>始于 ${esc(c.since)}</span>
          ${c.done ? '<span class="tag ok">今天已打</span>' : '<span class="tag">今天待打卡</span>'}</div>
        <div class="ck-stamps">${stamps}</div>
      </div><div class="ops">
        <button class="btn sm" data-op="ck-focus" data-id="${esc(c.id)}" title="以这个打卡习惯开始正计时专注（打卡模式），并跳到专注页">${ICON('focus')}专注</button>
        <button class="btn sm danger" data-op="ck-del" data-id="${esc(c.id)}">${ICON('trash')}删</button></div></div>`;
    }).join('')
      : emptyHtml('还没有打卡习惯，上面加一个', '从早睡、背单词或喝水开始');
    html += `</div>`;
    $('#view').innerHTML = html;
    $('#ck-add').onclick = async () => {
      const name = $('#ck-name').value.trim();
      if (!name) return;
      const r = await apply('checkin_add', { name });
      if (r.ok) { $('#ck-name').value = ''; toast(r.summary); await refresh(); }
    };
    $('#ck-name').onkeydown = e => { if (e.key === 'Enter') $('#ck-add').click(); };
    $$('[data-op="ck-mark"]').forEach(b => b.onclick = async () => {
      const r = await apply('checkin_mark', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
    $$('[data-op="ck-focus"]').forEach(b => b.onclick = async () => {
      const c = cks.find(x => x.id === b.dataset.id);
      const x = await applyQuiet('focus_start', { ck_id: b.dataset.id, countup: true });
      if (x && x.ok) {
        setFocusPlan('');
        toast(x.summary || ('开始打卡专注「' + (c ? c.name : '') + '」'));
        await refresh();
        switchView('focus');
      } else if (x && x.code === 'E_RUNNING') {
        toast('已有一轮专注在进行');
        switchView('focus');
      } else {
        toast((x && (x.err || x.summary)) || '开始打卡专注失败');
      }
    });
    $$('[data-op="ck-del"]').forEach(b => b.onclick = async () => {
      if (!confirm('删掉这个打卡习惯？历史打卡记录也会一起删。')) return;
      const r = await apply('checkin_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
  }

  // ---------- 视图 4：错题与疑惑（标签/分类/详情/编辑） ----------
  function mistakeKind(m) { return m && m.kind === 'doubt' ? 'doubt' : 'mistake'; }
  function mistakeKindLabel(m) { return mistakeKind(m) === 'doubt' ? '疑惑' : '错题'; }
  function mistakeCategory(m) { return (m && m.category) || '未分类'; }
  function mistakeTags(m) { return Array.isArray(m && m.tags) ? m.tags : []; }
  function mkCatOptions(selected) {
    const list = Array.from(new Set(MK_CATEGORY_DEFAULTS.concat(selected ? [selected] : [])));
    return list.map(c => `<option value="${esc(c)}"></option>`).join('');
  }
  function mkTagsHtml(tags) {
    return tags.length ? `<div class="mk-tags">${tags.map(t => `<span class="mk-tag">#${esc(t)}</span>`).join('')}</div>` : '';
  }
  function renderMistake() {
    const all = S.mistakes || [];
    const active = all.filter(m => !m.archived);
    const nMis = active.filter(m => mistakeKind(m) === 'mistake').length;
    const nDou = active.filter(m => mistakeKind(m) === 'doubt').length;
    const nArch = all.filter(m => m.archived).length;
    const subjects = Array.from(new Set(all.map(m => m.subject))).sort();
    const categories = Array.from(new Set(all.map(m => mistakeCategory(m)))).sort((a, b) => {
      if (a === '未分类') return 1; if (b === '未分类') return -1; return a.localeCompare(b, 'zh');
    });
    const allTags = Array.from(new Set(all.reduce((acc, m) => acc.concat(mistakeTags(m)), []))).sort((a, b) => a.localeCompare(b, 'zh'));
    const list = all.filter(m => (!MK_KIND || mistakeKind(m) === MK_KIND)
      && (!SUBJECT || m.subject === SUBJECT)
      && (!MK_CATEGORY || mistakeCategory(m) === MK_CATEGORY)
      && (!MK_TAG || mistakeTags(m).indexOf(MK_TAG) >= 0));
    const addDoubt = MK_ADD_KIND === 'doubt';
    const filtering = !!(MK_KIND || SUBJECT || MK_CATEGORY || MK_TAG);
    let html = `<div class="card"><h2>记一条错题或疑惑</h2>
      <div class="row"><span class="chips" style="margin:0"><span class="chip${!addDoubt ? ' on' : ''}" data-add-kind="mistake">错题</span><span class="chip${addDoubt ? ' on' : ''}" data-add-kind="doubt">疑惑</span></span>
        <input id="mk-subject" style="width:120px" placeholder="科目"><input id="mk-text" class="grow" placeholder="${addDoubt ? '哪里没弄懂/卡在哪' : '题目/错在哪'}"><button class="btn pri" id="mk-add">${ICON('starfish')}记下</button></div>
      <div class="row" style="margin-top:8px">
        <input id="mk-why" class="grow" placeholder="${addDoubt ? '我的疑问/想查什么（可选）' : '原因 / 正确思路（可选）'}">
        <input id="mk-category" list="mk-cat-list" style="width:130px" placeholder="分类（可选）">
        <datalist id="mk-cat-list">${mkCatOptions('')}</datalist>
        <input id="mk-tags" style="width:230px" placeholder="标签，逗号分隔（如 极限,易错）">
      </div>
      <div class="muted" style="margin-top:6px">${addDoubt ? '疑惑也按 1/3/7/15/30 天提醒回看，弄懂一遍推一档。' : '错题按 1/3/7/15/30 天提醒复习，过一遍推一档。'}填了分类/标签后可按它们筛选，点条目可看详情、编辑。</div></div>`;
    html += `<div class="card"><h2>错题与疑惑 <span class="hint">${nMis} 道错题 · ${nDou} 条疑惑在复习 · ${nArch} 道已记住${filtering ? ' · 当前筛出 ' + list.length + ' 条' : ''}</span></h2>
      <div class="chips"><span class="chip${!MK_KIND ? ' on' : ''}" data-kind="">全部</span><span class="chip${MK_KIND === 'mistake' ? ' on' : ''}" data-kind="mistake">错题 ${nMis}</span><span class="chip${MK_KIND === 'doubt' ? ' on' : ''}" data-kind="doubt">疑惑 ${nDou}</span></div>
      <div class="chips" style="margin-top:0"><span class="muted mk-filter-lb">科目</span><span class="chip${!SUBJECT ? ' on' : ''}" data-sub="">全部</span>${subjects.map(s =>
        `<span class="chip${SUBJECT === s ? ' on' : ''}" data-sub="${esc(s)}">${esc(s)}</span>`).join('')}</div>
      <div class="chips" style="margin-top:0"><span class="muted mk-filter-lb">分类</span><span class="chip${!MK_CATEGORY ? ' on' : ''}" data-cat="">全部</span>${categories.map(c =>
        `<span class="chip${MK_CATEGORY === c ? ' on' : ''}" data-cat="${esc(c)}">${esc(c)}</span>`).join('')}</div>
      <div class="chips" style="margin-top:0"><span class="muted mk-filter-lb">标签</span><span class="chip${!MK_TAG ? ' on' : ''}" data-tag="">全部</span>${allTags.length ? allTags.map(t =>
        `<span class="chip${MK_TAG === t ? ' on' : ''}" data-tag="${esc(t)}">#${esc(t)}</span>`).join('') : '<span class="muted">还没有标签</span>'}</div>`;
    html += list.length ? list.map((m, idx) => {
      const kind = mistakeKind(m), label = mistakeKindLabel(m), tags = mistakeTags(m);
      return `<div class="item mk-card mk-tone-${idx % 5}${m.archived ? ' done' : ''}">
        <div class="body mk-body" data-op="mk-open" data-id="${esc(m.id)}" role="button" tabindex="0" title="点开看详情">
          <span class="mk-sticker">${ICON(kind === 'doubt' ? 'shell' : 'starfish')}</span>
          <div class="t">${esc(m.text)}</div>
          ${m.why ? `<div class="muted mk-why">${esc(m.why)}</div>` : ''}
          <div class="meta"><span class="tag${kind === 'doubt' ? ' warn' : ''}">${label}</span><span class="tag">${esc(m.subject)}</span>
            <span class="tag cat">${esc(mistakeCategory(m))}</span>
            ${m.archived ? '<span class="tag ok">已记住</span>' : `<span class="tag${m.due ? ' warn' : ''}">${ICON('bell')}${m.due ? '今天该过' : (m.next ? m.next + ' 再过' : '待排')}</span>`}
            <span>第 ${m.stage} 档 · 过了 ${m.hits} 次</span></div>
          ${mkTagsHtml(tags)}
        </div><div class="ops">
          ${m.archived ? '' : `<button class="btn sm" data-op="mk-review" data-id="${esc(m.id)}">${ICON('refresh')}过一遍</button>`}
          <button class="btn sm" data-op="mk-detail" data-id="${esc(m.id)}">${ICON('eye')}详情</button>
          <button class="btn sm danger" data-op="mk-del" data-id="${esc(m.id)}">${ICON('trash')}删</button></div></div>`;
    }).join('') : emptyHtml(all.length ? (filtering ? '这个筛选下还没有记录' : '还没有错题或疑惑') : '还没有错题或疑惑', '把错过的小海星收进收藏卡里吧');
    html += `</div>`;
    $('#view').innerHTML = html;
    $$('.chip[data-add-kind]').forEach(c => c.onclick = () => {
      MK_ADD_KIND = c.dataset.addKind === 'doubt' ? 'doubt' : 'mistake';
      const doubt = MK_ADD_KIND === 'doubt';
      $$('.chip[data-add-kind]').forEach(x => x.classList.toggle('on', x.dataset.addKind === MK_ADD_KIND));
      $('#mk-text').placeholder = doubt ? '哪里没弄懂/卡在哪' : '题目/错在哪';
      $('#mk-why').placeholder = doubt ? '我的疑问/想查什么（可选）' : '原因 / 正确思路（可选）';
    });
    $('#mk-add').onclick = async () => {
      const subject = $('#mk-subject').value.trim(), text = $('#mk-text').value.trim(), why = $('#mk-why').value.trim();
      const category = $('#mk-category').value.trim(), tags = $('#mk-tags').value.trim();
      if (!text) { toast(MK_ADD_KIND === 'doubt' ? '先写清哪里没弄懂' : '先写清是哪道题'); return; }
      const r = await apply('mistake_add', { subject, text, why, category, tags, item_kind: MK_ADD_KIND });
      if (r.ok) {
        $('#mk-text').value = ''; $('#mk-why').value = ''; $('#mk-category').value = ''; $('#mk-tags').value = '';
        MK_KIND = '';
        if (SUBJECT && SUBJECT !== (subject || '未分类')) SUBJECT = '';
        if (MK_CATEGORY && MK_CATEGORY !== ((category || '').trim() || '未分类')) MK_CATEGORY = '';
        if (MK_TAG && tags.toUpperCase().indexOf(MK_TAG.toUpperCase()) < 0 && tags.indexOf(MK_TAG) < 0) MK_TAG = '';
        toast(r.summary); await refresh();
      } else if (r) toast(r.err || r.summary || '没记上');
    };
    $$('.chip[data-kind]').forEach(c => c.onclick = () => { MK_KIND = c.dataset.kind; renderMistake(); });
    $$('.chip[data-sub]').forEach(c => c.onclick = () => { SUBJECT = c.dataset.sub; renderMistake(); });
    $$('.chip[data-cat]').forEach(c => c.onclick = () => { MK_CATEGORY = c.dataset.cat; renderMistake(); });
    $$('.chip[data-tag]').forEach(c => c.onclick = () => { MK_TAG = c.dataset.tag; renderMistake(); });
    $$('[data-op="mk-open"], [data-op="mk-detail"]').forEach(el => {
      const open = e => {
        if (e) { e.stopPropagation(); if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return; e.preventDefault(); }
        openMistakeDetail(el.dataset.id);
      };
      el.onclick = open;
      if (el.dataset.op === 'mk-open') el.onkeydown = open;
    });
    $$('[data-op="mk-review"]').forEach(b => b.onclick = async () => {
      const r = await apply('mistake_review', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
    $$('[data-op="mk-del"]').forEach(b => b.onclick = async () => {
      const m = (S.mistakes || []).find(x => x.id === b.dataset.id);
      const label = m ? mistakeKindLabel(m) : '记录';
      if (!confirm('删掉这条' + label + '？')) return;
      const r = await apply('mistake_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
  }
  function openMistakeDetail(id) {
    const m = (S.mistakes || []).find(x => x.id === id);
    if (!m) { toast('这条记录找不到了'); return; }
    const kind = mistakeKind(m), label = mistakeKindLabel(m), tags = mistakeTags(m);
    const status = m.archived ? '<span class="tag ok">已记住</span>'
      : `<span class="tag${m.due ? ' warn' : ''}">${m.due ? '今天该过' : (m.next ? esc(m.next) + ' 再过' : '待排')}</span>`;
    modal(`<h3>${label}详情</h3>
      <div class="mk-detail-hero"><span class="tag${kind === 'doubt' ? ' warn' : ''}">${label}</span>
        <span class="tag">${esc(m.subject || '未分类')}</span><span class="tag cat">${esc(mistakeCategory(m))}</span>${status}</div>
      <div class="spread-book">
        <section class="spread-page left">
          <div class="mk-section-t">${ICON(kind === 'doubt' ? 'shell' : 'starfish')}${kind === 'doubt' ? '疑惑内容' : '题目 / 错处'}</div>
          <div class="mk-detail-block">${esc(m.text || '')}</div>
          <div class="field"><label>标签</label><div class="mk-detail-tags">${tags.length ? tags.map(t => `<span class="tag">#${esc(t)}</span>`).join('') : '<span class="muted">暂无标签</span>'}</div></div>
        </section>
        <section class="spread-page right">
          <div class="mk-section-t">${ICON('magic')}${kind === 'doubt' ? '疑问 / 卡点' : '错因 / 正确思路'}</div>
          <div class="mk-detail-block${m.why ? '' : ' muted'}">${m.why ? esc(m.why) : '还没写'}</div>
          <div class="field"><label>复习进度</label><div class="mk-detail-progress"><span>第 ${Number(m.stage) || 0} 档</span><span>过了 ${Number(m.hits) || 0} 次</span>${m.next ? `<span>下次 ${esc(m.next)}</span>` : ''}${m.at ? `<span>记于 ${esc(String(m.at).slice(0, 10))}</span>` : ''}${m.lastAt ? `<span>上次 ${esc(String(m.lastAt).replace('T', ' ').slice(0, 16))}</span>` : ''}</div></div>
        </section>
      </div>
      <div class="foot mk-detail-foot">
        ${m.archived ? '' : `<button class="btn" id="mkd-review">${ICON('refresh')}过一遍</button>`}
        <button class="btn" id="mkd-edit">${ICON('edit')}编辑</button>
        <button class="btn danger" id="mkd-del">${ICON('trash')}删除</button>
        <button class="btn" id="mkd-close">关闭</button></div>`, 'modal-wide spread-modal');
    $('#mkd-close').onclick = closeModal;
    $('#mkd-edit').onclick = () => openMistakeEdit(id);
    $('#mkd-del').onclick = async () => {
      if (!confirm('删掉这条' + label + '？')) return;
      const r = await apply('mistake_delete', { id });
      if (r.ok) { closeModal(); toast(r.summary); await refresh(); }
    };
    if ($('#mkd-review')) $('#mkd-review').onclick = async () => {
      const r = await apply('mistake_review', { id });
      if (r.ok) { toast(r.summary); await refresh(); openMistakeDetail(id); }
    };
  }
  function openMistakeEdit(id) {
    const m = (S.mistakes || []).find(x => x.id === id);
    if (!m) { toast('这条记录找不到了'); return; }
    const kind = mistakeKind(m), label = mistakeKindLabel(m), tags = mistakeTags(m);
    modal(`<h3>编辑${label}</h3>
      <div class="f2"><div class="field"><label>类型</label><select id="mke-kind">
          <option value="mistake"${kind === 'mistake' ? ' selected' : ''}>错题</option>
          <option value="doubt"${kind === 'doubt' ? ' selected' : ''}>疑惑</option></select></div>
        <div class="field"><label>科目</label><input id="mke-subject" value="${esc(m.subject || '')}" placeholder="未分类"></div></div>
      <div class="f2"><div class="field"><label>分类</label><input id="mke-cat" list="mke-cat-list" value="${esc(m.category || '')}" placeholder="未分类"><datalist id="mke-cat-list">${mkCatOptions(m.category || '')}</datalist></div>
        <div class="field"><label>标签（逗号分隔）</label><input id="mke-tags" value="${esc(tags.join(', '))}" placeholder="如 极限, 易错"></div></div>
      <div class="field"><label>${kind === 'doubt' ? '疑惑内容' : '题目 / 错处'}</label><textarea id="mke-text" placeholder="写清内容">${esc(m.text || '')}</textarea></div>
      <div class="field"><label>${kind === 'doubt' ? '疑问 / 想查什么（可选）' : '错因 / 正确思路（可选）'}</label><textarea id="mke-why" placeholder="可选">${esc(m.why || '')}</textarea></div>
      <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">保存修改</button></div>`);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = async () => {
      const text = $('#mke-text').value.trim();
      if (!text) { toast('内容不能空着'); return; }
      const r = await apply('mistake_update', {
        id, text, why: $('#mke-why').value.trim(),
        subject: $('#mke-subject').value.trim() || '未分类',
        item_kind: $('#mke-kind').value, category: $('#mke-cat').value.trim(),
        tags: $('#mke-tags').value.trim()
      });
      if (r.ok) { toast(r.summary || '已保存'); await refresh(); openMistakeDetail(id); }
      else if (r) toast(r.err || r.summary || '保存失败');
    };
  }

  // ---------- 视图 5：专注与统计（任务关联 + 计时 + 结束反馈） ----------
  function fxRemain(live) {
    if (!live) return 0;
    if (live.status === 'paused' || live.paused) return Math.max(0, Number(live.left) || 0);
    if (live.endsAt) return Math.max(0, Math.ceil((Number(live.endsAt) - Date.now()) / 1000));
    return Math.max(0, Number(live.left) || 0);
  }
  function fxIsCountup(live) { return !!(live && (live.countup || live.mode === 'countup')); }
  // 正计时：服务端下发累计毫秒 + 快照时刻，前端按本地时钟往前推；暂停时冻结
  function fxElapsedSec(live) {
    if (!live) return 0;
    if (fxIsCountup(live)) {
      let ms = Math.max(0, Number(live.elapsedMs) || 0);
      if (live.status !== 'paused' && !live.paused) {
        const synced = Number(live.syncedAt) || 0;
        ms += Math.max(0, Date.now() - (synced || Date.now()));
      }
      return Math.floor(ms / 1000);
    }
    const total = Number(live.totalSec || 0);
    return Math.max(0, total - fxRemain(live));
  }
  // ---------- v264：专注成果（可选文字 + 图片） ----------
  const RESULT_DRAFTS = {};
  const RESULT_MAX_IMGS = 6;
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
      + '?token=' + encodeURIComponent(TOKEN);
  }
  function resultDraft(key, saved) {
    if (!RESULT_DRAFTS[key]) {
      const x = focusResultNorm(saved);
      RESULT_DRAFTS[key] = { text: x.text, images: x.images.slice(), dirty: false };
    } else if (!RESULT_DRAFTS[key].dirty) {
      const x = focusResultNorm(saved);
      RESULT_DRAFTS[key].text = x.text;
      RESULT_DRAFTS[key].images = x.images.slice();
    }
    return RESULT_DRAFTS[key];
  }
  function resultImagesHtml(images, preview) {
    return `<div class="fx-thumbs">${(images || []).map(im => {
      const src = mediaUrl(im.file);
      return `<div class="fx-thumb-wrap"><img class="fx-thumb" src="${esc(src)}" alt="${esc(im.name || '成果图片')}"${preview ? ` data-preview-src="${esc(src)}"` : ''}></div>`;
    }).join('')}</div>`;
  }
  function resultThumbsHtml(prefix, draft) {
    const arr = draft.images || [];
    if (!arr.length) return '';
    return arr.map((im, i) => {
      const src = im.file ? mediaUrl(im.file) : (im.dataUrl || '');
      return `<div class="fx-thumb-wrap"><img class="fx-thumb" src="${esc(src)}" alt="${esc(im.name || '成果图片')}" data-preview-src="${esc(src)}"><button type="button" class="fx-thumb-del" data-result-del="${i}" title="移除这张图片" aria-label="移除这张图片">${ICON('close')}</button></div>`;
    }).join('');
  }
  function resultEditorHtml(prefix, draft) {
    return `<div class="fx-result" id="${prefix}-wrap">
      <div class="fx-result-h"><b>记录成果</b><span class="muted">可选：写文字、上传或拖入图片，也可以留空</span></div>
      <textarea id="${prefix}-text" placeholder="记下这轮专注学到了什么、做完了哪些题…（也可以留空）">${esc(draft.text || '')}</textarea>
      <div class="fx-thumbs" id="${prefix}-thumbs">${resultThumbsHtml(prefix, draft)}</div>
      <div class="fx-result-actions">
        <input type="file" id="${prefix}-file" accept="image/*" multiple hidden>
        <button class="btn sm" type="button" data-result-pick="${prefix}">${ICON('upload')}上传图片</button>
        <span class="muted">最多 ${RESULT_MAX_IMGS} 张，自动压缩；图片可直接拖进来</span>
        <button class="btn pri sm" type="button" id="${prefix}-save">保存成果</button>
      </div>
    </div>`;
  }
  function previewResultImage(src) {
    if (!src) return;
    modal(`<h3>成果图片</h3><img class="fx-img-full" src="${esc(src)}" alt="成果图片"><div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
    $('#m_cancel').onclick = closeModal;
  }
  function readResultImage(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error('read'));
      reader.onload = () => {
        const dataUrl = String(reader.result || '');
        const img = new Image();
        img.onload = () => {
          try {
            const maxDim = 1600;
            const w = img.naturalWidth || img.width || 0, h = img.naturalHeight || img.height || 0;
            if (!w || !h) { resolve(dataUrl); return; }
            const scale = Math.min(1, maxDim / Math.max(w, h));
            const cw = Math.max(1, Math.round(w * scale)), ch = Math.max(1, Math.round(h * scale));
            const cv = document.createElement('canvas'); cv.width = cw; cv.height = ch;
            const ctx = cv.getContext('2d');
            ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, cw, ch);
            ctx.drawImage(img, 0, 0, cw, ch);
            const out = cv.toDataURL('image/jpeg', 0.84);
            resolve(out.length <= dataUrl.length ? out : dataUrl);
          } catch (e) { resolve(dataUrl); }
        };
        img.onerror = () => reject(new Error('decode'));
        img.src = dataUrl;
      };
      reader.readAsDataURL(file);
    });
  }
  function wireResultThumbs(prefix, draft, allowPreview) {
    const wrap = $('#' + prefix + '-thumbs');
    if (!wrap) return;
    $$('[data-result-del]', wrap).forEach(btn => btn.onclick = () => {
      const i = Number(btn.dataset.resultDel);
      if (isNaN(i)) return;
      draft.images.splice(i, 1);
      draft.dirty = true;
      wrap.innerHTML = resultThumbsHtml(prefix, draft);
      wireResultThumbs(prefix, draft, allowPreview);
    });
    if (allowPreview) $$('img.fx-thumb', wrap).forEach(img => img.onclick = () =>
      previewResultImage(img.dataset.previewSrc || img.getAttribute('src')));
  }
  async function addResultImageFiles(draft, files, setBusy, redraw) {
    const list = Array.from(files || []);
    if (!list.length) return;
    if ((draft.images || []).length >= RESULT_MAX_IMGS) {
      toast('最多放 ' + RESULT_MAX_IMGS + ' 张图片'); return;
    }
    if (setBusy) setBusy(true);
    try {
      for (const f of list) {
        if ((draft.images || []).length >= RESULT_MAX_IMGS) {
          toast('最多放 ' + RESULT_MAX_IMGS + ' 张图片'); break;
        }
        if (!/^image\//.test(String(f.type || ''))) { toast('只能放图片文件'); continue; }
        if (f.size > 20 * 1024 * 1024) { toast('「' + (f.name || '图片') + '」太大了（20MB 内）'); continue; }
        try {
          const dataUrl = await readResultImage(f);
          if (Math.floor(dataUrl.length * 3 / 4) > 6 * 1024 * 1024) {
            toast('「' + (f.name || '图片') + '」压缩后还是太大，换一张或截图小一点'); continue;
          }
          draft.images.push({ name: f.name || 'image', mime: 'image/jpeg', dataUrl });
          draft.dirty = true;
          redraw();
        } catch (e) { toast('「' + (f.name || '图片') + '」读不出来，换一张试试'); }
      }
    } finally { if (setBusy) setBusy(false); }
  }
  function bindResultEditor(prefix, draft, saveFn, opts) {
    const ta = $('#' + prefix + '-text'), fileIn = $('#' + prefix + '-file'),
      pick = $('[data-result-pick="' + prefix + '"]'), save = $('#' + prefix + '-save');
    const thumbs = $('#' + prefix + '-thumbs'), wrap = $('#' + prefix + '-wrap');
    const allowPreview = !(opts && opts.noPreview);
    const redraw = () => {
      if (!thumbs) return;
      thumbs.innerHTML = resultThumbsHtml(prefix, draft);
      wireResultThumbs(prefix, draft, allowPreview);
    };
    const addFiles = files => addResultImageFiles(draft, files, busy => {
      if (pick) pick.disabled = busy;
      if (wrap) wrap.classList.toggle('fx-busy', busy);
    }, redraw);
    if (ta) ta.oninput = () => { draft.text = ta.value; draft.dirty = true; };
    if (thumbs) wireResultThumbs(prefix, draft, allowPreview);
    if (pick && fileIn) pick.onclick = () => fileIn.click();
    if (fileIn) fileIn.onchange = async () => {
      const files = Array.from(fileIn.files || []);
      fileIn.value = '';
      await addFiles(files);
    };
    if (wrap) {
      const hasFiles = e => {
        const dt = e && e.dataTransfer;
        if (!dt) return false;
        try { return Array.from(dt.types || []).indexOf('Files') >= 0; } catch (err) { return false; }
      };
      let dragDepth = 0;
      wrap.ondragenter = e => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        dragDepth += 1;
        wrap.classList.add('fx-drag');
      };
      wrap.ondragover = e => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        e.stopPropagation();
        try { e.dataTransfer.dropEffect = 'copy'; } catch (err) {}
        wrap.classList.add('fx-drag');
      };
      wrap.ondragleave = () => {
        dragDepth = Math.max(0, dragDepth - 1);
        if (!dragDepth) wrap.classList.remove('fx-drag');
      };
      wrap.ondrop = async e => {
        if (!hasFiles(e)) return;
        e.preventDefault();
        e.stopPropagation();
        dragDepth = 0;
        wrap.classList.remove('fx-drag');
        await addFiles(e.dataTransfer ? e.dataTransfer.files : []);
      };
    }
    if (save) save.onclick = async () => {
      if (!saveFn) return;
      const old = save.textContent;
      save.disabled = true; save.textContent = '保存中…';
      try { await saveFn(draft); } finally {
        if (document.body.contains(save)) { save.disabled = false; save.textContent = old; }
      }
    };
  }
  async function saveResultDraft(prefix, at, draft, opts) {
    const allowPreview = !(opts && opts.noPreview);
    const images = [];
    for (const im of (draft.images || [])) {
      if (im.file) {
        images.push({ file: im.file, name: im.name || '', mime: im.mime || '' });
        continue;
      }
      const up = await api('POST', '/api/study/upload_image', { name: im.name || 'image', data: im.dataUrl });
      if (!up || !up.ok || !up.image) {
        toast((up && up.err) || '图片上传失败');
        return false;
      }
      images.push({ file: up.image.file, name: up.image.name || im.name || '', mime: up.image.mime || '' });
    }
    const text = String(draft.text || '').trim();
    const res = await applyQuiet('focus_result_save', { at, text, images });
    if (!res || !res.ok) {
      toast((res && res.err) || '成果保存失败');
      return false;
    }
    const saved = focusResultNorm(res.result || { text, images });
    draft.text = saved.text;
    draft.images = saved.images.slice();
    draft.dirty = false;
    const wrap = $('#' + prefix + '-thumbs');
    if (wrap) {
      wrap.innerHTML = resultThumbsHtml(prefix, draft);
      wireResultThumbs(prefix, draft, allowPreview);
    }
    toast(res.summary || '成果已保存');
    return true;
  }
  function openFocusResultEditor(at) {
    at = Number(at);
    const r = (S.focusRounds || []).find(x => Number(x.at) === at);
    if (!r) { toast('这一轮专注记录找不到了'); return; }
    const key = 'round:' + at;
    const draft = resultDraft(key, r.result);
    modal(`<h3>${hasFocusResult(r.result) ? '改专注成果' : '记录专注成果'}</h3>
      <div class="meta" style="margin-bottom:10px"><span class="tag">${fmtDur(r.sec, r.min)}</span><span>${esc(r.todo || '自由专注')}</span></div>
      ${resultEditorHtml('mres', draft)}
      <div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
    $('#m_cancel').onclick = closeModal;
    bindResultEditor('mres', draft, async d => {
      const ok = await saveResultDraft('mres', at, d, { noPreview: true });
      if (ok) { delete RESULT_DRAFTS[key]; closeModal(); await refresh(); }
    }, { noPreview: true });
  }
  function focusRoundResultHtml(r) {
    const res = focusResultNorm(r.result);
    if (!hasFocusResult(res)) return '';
    return `<div class="fx-round-result">
      ${res.text.trim() ? `<div class="fx-result-text">${esc(res.text)}</div>` : ''}
      ${res.images.length ? resultImagesHtml(res.images, true) : ''}
    </div>`;
  }

  function renderFocus() {
    const ft = S.focusToday || { mins: 0, rounds: 0, week: 0 };
    const rounds = S.focusRounds || [];
    const wk = S.weekRounds || [];
    const days = {};
    wk.forEach(r => { days[r.d] = (days[r.d] || 0) + (r.min || 0); });
    const today = (S.now && S.now.date) || ymd(new Date());
    const live = S.focus || null;
    const plans = ((S.reviewPlans || {}).items || []);
    if (FOCUS_PLAN_ID && !byDateFlat(FOCUS_PLAN_ID)) setFocusPlan('');
    const sel = FOCUS_PLAN_ID ? byDateFlat(FOCUS_PLAN_ID) : null;
    const bars = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date(today + 'T00:00:00'); d.setDate(d.getDate() - i);
      const k = ymd(d), m = days[k] || 0;
      bars.push({ k, lb: WD[(d.getDay() + 6) % 7], m, today: k === today });
    }
    const max = Math.max(30, ...bars.map(b => b.m));
    let fxDraft = null;
    let html = '';
    if (live) {
      const livePlan = live.planId ? byDateFlat(live.planId) : null;
      const liveTodo = live.kind !== 'ck' && live.id ? (S.todos || []).find(t => t.id === live.id) : null;
      const liveCheckin = live.kind === 'ck'
        ? (S.checkinTasks || []).find(c => c.id === (live.todoId || live.id)) : null;
      const isCk = live.kind === 'ck';
      const up = fxIsCountup(live);
      const paused = !!(live.paused || live.status === 'paused');
      const shown = up ? fxElapsedSec(live) : fxRemain(live);
      const total = Number(live.totalSec || 0);
      const pct = !up && total ? Math.max(0, Math.min(100, (1 - shown / total) * 100)) : 0;
      fxDraft = resultDraft('live:' + live.at, live.result);
      if (!FX_ENDING && FX_AUTO_AT && FX_AUTO_AT !== live.at) FX_AUTO_AT = 0;
      html += `<div class="card fx-card fx-running"><h2>专注中 <span class="hint">${paused ? '已暂停，点「继续」接着计时' : (up ? '正计时中，不暂停会一直累计' : '正在计时')}${live.kind === 'plan' ? ' · 学习计划' : (isCk ? ' · 打卡专注' : '')}</span></h2>
        <div class="fx-layout">
          <div class="fx-clock">
            <div class="fx-bubble${paused ? ' paused' : ''}">
              <span class="bubble-fish bf1">${ICON('fish')}</span>
              <span class="bubble-fish bf2">${ICON('fish')}</span>
              <span class="bubble-spark bs1">${ICON('sparkle')}</span>
              <span class="bubble-spark bs2">${ICON('sparkle')}</span>
              <div class="fx-bubble-core">${ICON('whale', 'fx-bubble-whale')}<div class="fx-count" id="fc-countdown">${fmtMMSS(shown)}</div></div>
            </div>
            ${up ? '' : `<div class="bar fx-bar"><i id="fc-progress" style="width:${pct.toFixed(1)}%"></i></div>`}
            <div class="meta"><span class="tag">${esc(live.todo || '自由专注')}</span>${up ? `<span>正计时${paused ? '已暂停' : '中'}</span>` : `<span>本轮 ${esc(String(live.minutes || Math.round(total / 60)))} 分钟</span>`}${paused ? '<span class="tag warn">已暂停</span>' : ''}${isCk ? '<span class="tag warn">打卡模式</span>' : ''}</div>
            <div class="row" style="margin-top:12px">
              <button class="btn" id="fx-pause">${ICON(paused ? 'play' : 'pause')}${paused ? '继续' : '暂停'}</button>
              <button class="btn pri" id="fx-stop">${isCk ? '结束并打卡' : '结束专注'}</button>
              ${isCk ? `<button class="btn" id="fx-stop-lite" title="只记录专注时长，不给打卡习惯打今天的卡">${ICON('edit')}只结束不打卡</button>` : ''}
            </div>
            <div class="muted" style="margin-top:8px">${isCk ? '本轮是「打卡专注」：点「结束并打卡」会按实际时长记进专注统计，并顺手打上今天的卡；「只结束不打卡」只记时长。' : `正计时不暂停就一直往上加，可随时暂停或结束；结束会按实际专注时长记进专注统计${live.kind === 'plan' ? '和任务记录' : ''}里。`}</div>
          </div>
          <div class="fx-task${livePlan ? '' : ' fx-task-lite'}">
            <div class="fx-plan-kicker">${livePlan ? '正在学的计划' : (isCk ? '本轮打卡' : (liveTodo ? '本轮待办' : '本轮专注'))}</div>
            ${livePlan ? `<div class="fx-task-title">${esc(planLabel(livePlan))}</div>
              ${planMetaLine(livePlan, today)}
              <div class="fx-plan-content">
                <div class="pd-sec-h"><b>计划内容</b></div>
                ${livePlan.note ? `<div class="pd-note fx-plan-note">${esc(livePlan.note)}</div>` : '<div class="muted">这条计划没有写备注内容</div>'}
              </div>
              <div class="pd-sec-h"><b>小阶段</b><span class="muted">${stageStat(livePlan)}</span></div>
              ${planStageList(livePlan, 'fx-stage', false)}
              <div class="muted" style="margin-top:8px">打勾会立刻记录完成时间，并写进任务记录。</div>`
              : liveCheckin ? `<div class="fx-task-title">${esc(liveCheckin.name)}</div>
                <div class="meta"><span class="tag${liveCheckin.done ? ' ok' : ''}">${liveCheckin.done ? '今天已打卡' : '今天待打卡'}</span><span class="tag">连续 ${Number(liveCheckin.streak) || 0} 天</span><span>累计 ${Number(liveCheckin.total) || 0} 天</span></div>
                <div class="muted" style="margin-top:10px">这是「打卡专注」：结束后点「结束并打卡」，会把这轮专注时长记下来，并顺手打上今天的卡；也可以先去打卡页。</div>
                <div class="row" style="margin-top:10px"><button class="btn sm" id="fx-go-checkin">${ICON('stamp')}去打卡页</button></div>`
              : liveTodo ? `<div class="fx-task-title">${esc(liveTodo.text || live.todo || '')}</div>
                <div class="meta">${todoDateTime(liveTodo).day ? `<span class="tag">${esc(todoDateTime(liveTodo).day)}</span>` : ''}${todoDateTime(liveTodo).hm ? `<span>${esc(todoDateTime(liveTodo).hm)}</span>` : ''}<span class="tag ok">待办专注中</span></div>
                <div class="muted" style="margin-top:10px">本轮从待办开始，结束后回待办列表勾完成即可；下方可以顺手记下成果。</div>`
              : `<div class="fx-task-title">${esc(live.todo || '自由专注')}</div>
                <div class="muted">本轮没有关联学习计划或待办，自由专注；下方可以记下这轮成果。</div>`}
          </div>
        </div>
        ${resultEditorHtml('fxres', fxDraft)}
      </div>`;
    } else {
      if (sel) {
        html += `<div class="card fx-card fx-standby"><h2>准备专注 <span class="hint">任务已就绪，点「开始专注」开始正计时</span></h2>
          <div class="fx-layout">
            <div class="fx-task">
              <div class="fx-plan-kicker">计划详情</div>
              <div class="fx-task-title">${esc(planLabel(sel))}</div>
              ${planMetaLine(sel, today)}
              <div class="fx-plan-content">
                <div class="pd-sec-h"><b>计划内容</b></div>
                ${sel.note ? `<div class="pd-note fx-plan-note">${esc(sel.note)}</div>` : '<div class="muted">这条计划没有写备注内容</div>'}
              </div>
              <div class="pd-sec-h"><b>小阶段</b><span class="muted">${stageStat(sel)}</span></div>
              ${planStageList(sel, 'fx-stage', false)}
              <div class="muted" style="margin-top:8px">开始前后都可以打勾小阶段；打勾会记下完成时间。</div>
            </div>
            <div class="fx-start-side">
              <button class="btn pri" id="fx-start-plan">${ICON('play')}开始专注</button>
              <button class="btn" id="fx-cancel-pick">${ICON('refresh')}换个任务</button>
              <button class="btn" id="fx-detail-btn">${ICON('book')}看完整详情</button>
              <div class="muted">开始后从 00:00 正计时，不暂停就一直增加；可随时暂停或结束，结束时按实际时长记录。</div>
            </div>
          </div></div>`;
      } else if (plans.some(p => !p.done)) {
        const open = plans.filter(p => !p.done).slice().sort((a, b) =>
          String(a.date || '9999').localeCompare(String(b.date || '9999'))
          || (Number(b.priority || 0) - Number(a.priority || 0)));
        html += `<div class="card fx-card"><h2>选择任务进入专注 <span class="hint">也可以去「学习计划」点任务上的「专注」或进入详情</span></h2>
          <div class="row"><select id="fx-pick" class="grow">${open.map(p =>
            `<option value="${esc(p.id)}">${esc(planLabel(p))}${p.date ? ' · ' + esc(p.date) : ''}${p.at ? ' ' + esc(String(p.at).slice(11, 16)) : ''}</option>`).join('')}</select>
            <button class="btn pri" id="fx-pick-go">${ICON('check')}选定任务</button></div></div>`;
      } else {
        html += `<div class="card fx-card"><h2>开始专注 <span class="hint">还没有未完成的学习计划，可以先自由专注</span></h2>
          <div class="muted">去「学习计划」加一条任务后，点任务上的「专注」或「详情 → 进入专注」，就能带着任务细节和小阶段开始计时。</div></div>`;
      }
      html += `<div class="card fx-card"><h2>自由专注 / 其他待办 <span class="hint">留空=自由专注；填内容会绑定一条待办，开始后正计时</span></h2>
        <div class="row"><input id="fc-task" class="grow" placeholder="这次专注做什么（可留空）">
          <button class="btn pri" id="fc-start">${ICON('play')}开始</button></div></div>`;
    }
    const maxReal = Math.max(0, ...bars.map(b => b.m));
    html += `<div class="card wk-wrap"><h2>近 7 天专注 <span class="hint">今日 ${ft.mins} 分钟 · 本周 ${ft.week} 分钟</span></h2>
      <div class="wk">${bars.map(b => `<div class="wk-col${b.today ? ' today' : ''}"><div class="b" style="height:${Math.max(3, Math.round(b.m / max * 100))}%" title="${b.k} ${b.m} 分钟">${b.m > 0 && b.m === maxReal ? `<span class="wk-whale">${ICON('whale')}</span>` : ''}</div><div class="wk-lb">${b.lb} ${b.m || ''}</div></div>`).join('')}</div></div>`;
    html += `<div class="card"><h2>今天的专注轮次 <span class="hint">${rounds.length} 轮 · 按实际专注时长记录</span></h2>`;
    html += rounds.length ? rounds.map(r => {
      const rp = r.planId ? byDateFlat(r.planId) : null;
      const isCk = r.kind === 'ck';
      const hasRes = hasFocusResult(r.result);
      return `<div class="item fx-round"><div class="body">
        <div class="t">${esc(r.todo || '自由专注')}${rp ? ' <span class="tag">学习计划</span>' : ''}${isCk ? ' <span class="tag warn">打卡</span>' : ''}</div>
        <div class="meta"><span class="tag">${ICON('clock')}${fmtDur(r.sec, r.min)}</span>
          ${rp ? `<button class="btn sm" data-op="fx-open-plan" data-id="${esc(rp.id)}">${ICON('book')}看任务</button>` : ''}
          ${isCk ? `<button class="btn sm" data-op="fx-open-checkin">${ICON('stamp')}去打卡页</button>` : ''}
          <button class="btn sm" data-op="fx-result-edit" data-at="${esc(String(r.at))}">${ICON('edit')}${hasRes ? '改成果' : '记成果'}</button></div>
        ${focusRoundResultHtml(r)}
        </div></div>`;
    }).join('') : emptyHtml('今天还没开始专注', '点上面的「开始」或挑一条任务出发');
    html += `</div>`;
    const typingId = document.activeElement && document.activeElement.id === 'fxres-text' ? 'fxres-text' : '';
    const typingStart = typingId ? document.activeElement.selectionStart : 0;
    const typingEnd = typingId ? document.activeElement.selectionEnd : 0;
    $('#view').innerHTML = html;

    if (live) {
      $('#fx-pause').onclick = async () => {
        const paused = !!(live.paused || live.status === 'paused');
        const x = paused ? await apply('focus_resume', { at: live.at })
          : await apply('focus_pause', { at: live.at });
        if (x && x.ok) { toast(paused ? '继续专注，正计时接着走' : '已暂停，点「继续」接着计时'); await refresh(); }
      };
      $('#fx-stop').onclick = () => stopFocus(live, live.kind === 'ck');
      if ($('#fx-stop-lite')) $('#fx-stop-lite').onclick = () => stopFocus(live, false);
      if ($('#fx-go-checkin')) $('#fx-go-checkin').onclick = () => switchView('checkin');
      if (fxDraft) bindResultEditor('fxres', fxDraft, async d => {
        const ok = await saveResultDraft('fxres', live.at, d, {});
        if (ok) await refresh();
      }, {});
    } else {
      if ($('#fx-pick-go')) $('#fx-pick-go').onclick = () => {
        const id = $('#fx-pick').value;
        if (id) { setFocusPlan(id); renderFocus(); }
      };
      if ($('#fx-start-plan')) {
        $('#fx-start-plan').onclick = async () => {
          if (S.focus) { toast('已有一轮专注在进行'); return; }
          if (!sel) return;
          const r = await apply('focus_start', { plan_id: sel.id, countup: true });
          if (r && r.ok) { toast('专注开始，正计时中'); await refresh(); }
        };
        $('#fx-cancel-pick').onclick = () => { setFocusPlan(''); renderFocus(); };
        $('#fx-detail-btn').onclick = () => openPlanDetail(sel.id);
      }
      if ($('#fc-start')) {
        $('#fc-start').onclick = async () => {
          if (S.focus) { toast('已有一轮专注在进行'); return; }
          const task = ($('#fc-task').value || '').trim();
          const r = await apply('focus_start', { free: !task, text: task, countup: true });
          if (r && r.ok) { toast('专注开始，正计时中'); await refresh(); }
        };
        if ($('#fc-task')) $('#fc-task').onkeydown = e => { if (e.key === 'Enter') $('#fc-start').click(); };
      }
    }
    $$('[data-op="fx-stage"]').forEach(b => b.onclick = async () => {
      const x = await apply('review_stage_toggle', { id: b.dataset.plan, stage_id: b.dataset.stage });
      if (x && x.ok) { toast(x.summary || '已记录'); await refresh(); }
    });
    $$('[data-op="fx-open-plan"]').forEach(b => b.onclick = () => openPlanDetail(b.dataset.id));
    $$('[data-op="fx-open-checkin"]').forEach(b => b.onclick = () => switchView('checkin'));
    $$('[data-op="fx-result-edit"]').forEach(b => b.onclick = () => openFocusResultEditor(b.dataset.at));
    $$('#view .fx-round-result img.fx-thumb').forEach(img => img.onclick = () =>
      previewResultImage(img.dataset.previewSrc || img.getAttribute('src')));
    if (typingId) {
      const ta = $('#' + typingId);
      if (ta) {
        ta.focus();
        try { ta.setSelectionRange(typingStart, typingEnd); } catch (e) {}
      }
    }
  }
  async function stopFocus(live, markCheckin) {
    if (FX_ENDING || !live) return;
    FX_ENDING = true;
    const btn = $('#fx-stop'), lite = $('#fx-stop-lite');
    if (btn) btn.disabled = true;
    if (lite) lite.disabled = true;
    try {
      const draft = RESULT_DRAFTS['live:' + live.at];
      if (draft && draft.dirty) {
        const saved = await saveResultDraft('fxres', live.at, draft, {});
        if (!saved) return;
      }
      const r = await applyQuiet('focus_end', { at: live.at });
      if (r && r.ok) {
        let extra = '';
        if (r.rec) {
          if (markCheckin) {
            const dec = await applyQuiet('focus_decide', { action: 'done', at: r.rec.at });
            if (dec && dec.ok) extra = '，' + (dec.summary || '打卡已打上');
            else extra = '，打卡没打上' + (dec && dec.err ? '：' + dec.err : '');
          } else {
            await applyQuiet('focus_decide', { action: 'later', at: r.rec.at });
          }
        }
        const sec = Number((r.rec && r.rec.sec) != null ? r.rec.sec : (r.seconds || 0)) || 0;
        toast('专注已记录' + (sec > 0 ? '（' + fmtDur(sec, Math.floor(sec / 60)) + '）' : '') + extra);
        await refresh();
      } else if (r && (r.code === 'E_NO_ROUND' || r.code === 'E_NO_END' || r.code === 'E_STALE')) {
        await refresh();
      } else if (r) toast(r.err || '结束专注失败');
    } catch (e) { toast('结束专注失败，请稍后再试'); }
    finally {
      FX_ENDING = false;
      if (btn) btn.disabled = false;
      if (lite) lite.disabled = false;
    }
  }
  function updateFocusCountdown() {
    if (VIEW !== 'focus' || FX_ENDING) return;
    const live = S.focus;
    if (!live) return;
    const el = $('#fc-countdown');
    if (fxIsCountup(live)) {
      if (el) el.textContent = fmtMMSS(fxElapsedSec(live));
      return;
    }
    if (!live.endsAt || live.status === 'paused' || live.paused) return;
    const left = fxRemain(live);
    if (el) el.textContent = fmtMMSS(left);
    const total = Number(live.totalSec || 0);
    const bar = $('#fc-progress');
    if (bar && total) bar.style.width = Math.max(0, Math.min(100, (1 - left / total) * 100)).toFixed(1) + '%';
    if (left <= 0) autoEndFocus(live);
  }
  async function autoEndFocus(live) {
    if (FX_ENDING || !live || FX_AUTO_AT === live.at) return;
    FX_AUTO_AT = live.at;
    FX_ENDING = true;
    try {
      const draft = RESULT_DRAFTS['live:' + live.at];
      if (draft && draft.dirty) await saveResultDraft('fxres', live.at, draft, { quiet: true });
      const r = await applyQuiet('focus_end', { at: live.at });
      if (r && r.ok) {
        if (r.rec) await applyQuiet('focus_decide', { action: 'later', at: r.rec.at });
        toast('专注已记录');
        await refresh();
      } else if (r && (r.code === 'E_NO_END' || r.code === 'E_NOTFOUND')) {
        await refresh();
      } else {
        toast((r && r.err) || '结束专注失败');
        FX_AUTO_AT = 0;
      }
    } catch (e) { FX_AUTO_AT = 0; } finally { FX_ENDING = false; }
  }

  // ---------- 视图 6：课表与目标 ----------
  function renderPlan() {
    const courses = S.courses || [], goals = S.goals || [], dues = S.dues || [];
    const today = (S.now && S.now.date) || ymd(new Date());
    const week1 = String(S.week1 || '');
    const curWeek = Number(S.currentWeek) || (week1 ? weekOfDate(week1, today) : null);
    const maxCourseWeek = courses.reduce((m, c) => {
      const ws = Array.isArray(c.weeks) ? c.weeks.map(Number) : [];
      return Math.max(m, ws.length ? Math.max.apply(null, ws) : 0);
    }, 0);
    const maxWeek = Math.min(30, Math.max(18, maxCourseWeek, Number(curWeek) || 0));
    const viewWeek = week1 ? (PLAN_WEEK != null ? Math.min(maxWeek, Math.max(1, PLAN_WEEK)) : (curWeek || 1)) : null;
    const activeCourses = courses.filter(c => !c.tba && c.start
      && (viewWeek == null || courseActiveInWeek(c, viewWeek)));
    const tbaCourses = courses.filter(c => c.tba || !c.start);
    const term = String(S.term || '');
    let html = `<div class="card"><h2>加课程 / 倒数日</h2>
      <div class="row"><input id="co-name" style="width:150px" placeholder="课程名"><select id="co-day" style="width:90px">${WD.map((w, i) => `<option value="${i + 1}">周${w}</option>`).join('')}</select>
      <input id="co-start" type="time" style="width:110px"><input id="co-weeks" style="width:160px" placeholder="1-8周（留空=每周）"><input id="co-place" style="width:120px" placeholder="地点"><button class="btn pri" id="co-add">加课</button></div>
      <div class="muted" style="margin-top:6px">周次可填「1-8周」「1-4周,6-8周」「1-8周(单)」或「每周」；导入的教务课程会保留各自实际周次。</div>
      <div class="row" style="margin-top:8px"><input id="du-name" style="width:180px" placeholder="倒数日事件"><input id="du-date" type="date" style="width:150px"><button class="btn" id="du-add">加倒数日</button></div></div>`;
    html += `<div class="card"><h2>课表${viewWeek != null ? ' · 第 ' + viewWeek + ' 周' : ''} <span class="hint">${term ? esc(term) + ' · ' : ''}${viewWeek != null ? (viewWeek === curWeek ? '本周' : '查看周次') + ' ' : ''}${activeCourses.length} 门${tbaCourses.length ? ' · 另 ' + tbaCourses.length + ' 门待安排' : ''}</span></h2>`;
    if (week1) {
      html += `<div class="row co-weekbar"><button class="btn sm" id="co-prev"${viewWeek <= 1 ? ' disabled' : ''}>${ICON('chev-left')}上一周</button>
        <select id="co-week" style="width:150px">${Array.from({ length: maxWeek }, (_, i) => i + 1).map(w =>
          `<option value="${w}"${w === viewWeek ? ' selected' : ''}>第 ${w} 周${w === curWeek ? '（本周）' : ''}</option>`).join('')}</select>
        <button class="btn sm" id="co-next"${viewWeek >= maxWeek ? ' disabled' : ''}>下一周${ICON('chev-right')}</button>
        <button class="btn sm" id="co-now"${curWeek == null || viewWeek === curWeek ? ' disabled' : ''}>回到本周${curWeek ? '（第 ' + curWeek + ' 周）' : ''}</button>
        <span class="muted">第 1 周周一：${esc(week1)} · 只显示所选周实际要上的课</span></div>`;
    } else {
      html += `<div class="muted" style="margin-bottom:8px">还没设置第 1 周日期，课表暂时按所有周显示；在桌宠课表页填好「第 1 周」后会按周自动过滤，已导入课程都带自己的周次范围。</div>`;
    }
    html += courses.length ? (activeCourses.length ? WD.map((w, i) => {
      const cs = activeCourses.filter(c => Number(c.day) === i + 1);
      if (!cs.length) return '';
      return `<div class="row" style="margin-top:6px"><span class="tag co-day">周${w}</span><div class="grow">${cs.map(c => {
        const tone = Math.max(0, courses.indexOf(c)) % 6;
        return `<div class="item co-item co-t${tone}" style="margin-bottom:5px"><div class="body"><div class="t">${esc(c.name)}</div>
          <div class="meta"><span class="tag">${ICON('clock')}${esc(c.start || '')}${c.end ? '–' + esc(c.end) : ''}</span><span class="tag">${esc(courseWeekText(c))}</span>${c.place ? `<span>${esc(c.place)}</span>` : ''}</div></div>
          <div class="ops"><button class="btn sm danger" data-op="co-del" data-id="${esc(c.id)}">${ICON('trash')}删</button></div></div>`;
      }).join('')}</div></div>`;
    }).join('') : emptyHtml(`第 ${viewWeek} 周没有要上的课`, '可切换其他周查看，或享受这一周的空白页')) : emptyHtml('课表是空的', '把课表贴进手账，就不会忘记上课啦');
    if (tbaCourses.length) {
      html += `<div class="muted" style="margin-top:10px">未排时间/待安排（${tbaCourses.length} 门）：${tbaCourses.slice(0, 8).map(c => esc(c.name)).join('、')}${tbaCourses.length > 8 ? ' 等' : ''}</div>`;
    }
    html += `</div>`;
    html += `<div class="card"><h2>目标 <span class="hint">${goals.length} 个</span></h2>`;
    html += `<div class="row" style="margin-bottom:10px"><input id="go-title" class="grow" placeholder="新目标…"><button class="btn pri" id="go-add">加目标</button></div>`;
    html += goals.length ? goals.map(g => `<div class="item goal-item${g.status === 'done' ? ' done' : ''}"><div class="body">
      <div class="t">${esc(g.title)}${g.status === 'done' ? ' <span class="tag ok">已完成</span>' : (g.status === 'paused' ? ' <span class="tag warn">搁置</span>' : '')}</div>
      ${g.steps && g.steps.length ? `<div class="meta">步骤 ${g.doneSteps}/${g.totalSteps}</div><div class="bar"><i style="width:${Math.round(g.doneSteps / g.totalSteps * 100)}%"></i></div>
        <div class="goal-steps">${g.steps.map(s => `<span class="goal-step${s.done ? ' done' : ''}">${ICON('star')}${esc(s.text)}</span>`).join('')}</div>` : ''}
      </div><div class="ops"><button class="btn sm" data-op="go-step" data-id="${esc(g.id)}">${ICON('plus')}步骤</button>
        <button class="btn sm" data-op="go-done" data-id="${esc(g.id)}" data-done="${g.status === 'done' ? 0 : 1}">${ICON(g.status === 'done' ? 'refresh' : 'check')}${g.status === 'done' ? '重开' : '完成'}</button>
        <button class="btn sm danger" data-op="go-del" data-id="${esc(g.id)}">${ICON('trash')}删</button></div></div>`).join('')
      : emptyHtml('还没有目标', '把愿望装进漂流瓶，一步一步点亮星星');
    html += `</div>`;
    html += `<div class="card"><h2>倒数日</h2>`;
    html += dues.length ? dues.map(d => `<div class="item due-item"><span class="due-ico">${ICON('bottle')}</span><div class="body"><div class="t">${esc(d.name)}</div>
      <div class="meta"><span class="tag">${esc(d.date)}</span><span class="tag${d.diff >= 0 && d.diff <= 7 ? ' warn' : ''}">${d.diff >= 0 ? '还有 ' + d.diff + ' 天' : '已过 ' + (-d.diff) + ' 天'}</span></div></div>
      <div class="ops"><button class="btn sm danger" data-op="du-del" data-id="${esc(d.id)}">${ICON('trash')}删</button></div></div>`).join('')
      : emptyHtml('没有倒数日', '放一只漂流瓶，记住重要日子');
    html += `</div>`;
    $('#view').innerHTML = html;
    $('#co-add').onclick = async () => {
      const name = $('#co-name').value.trim(), day = Number($('#co-day').value),
        start = $('#co-start').value, place = $('#co-place').value.trim();
      if (!name || !start) { toast('课程名和时间要填'); return; }
      const weekText = $('#co-weeks').value.trim();
      const weeks = parseWeekTextInput(weekText);
      if (weeks === null) { toast('周次格式不对，如 1-8周、1-4,6-8周 或 单周'); return; }
      const payload = { name, day, start, place };
      if (weekText) { payload.rawWeek = weekText; payload.weeks = weeks; }
      const r = await apply('course_add', payload);
      if (r.ok) {
        $('#co-name').value = ''; $('#co-place').value = ''; $('#co-weeks').value = '';
        toast(r.summary); await refresh();
      } else toast(r.err || '添加课程失败');
    };
    if ($('#co-prev')) $('#co-prev').onclick = () => { PLAN_WEEK = Math.max(1, viewWeek - 1); renderPlan(); };
    if ($('#co-next')) $('#co-next').onclick = () => { PLAN_WEEK = Math.min(maxWeek, viewWeek + 1); renderPlan(); };
    if ($('#co-week')) $('#co-week').onchange = () => { PLAN_WEEK = Number($('#co-week').value) || 1; renderPlan(); };
    if ($('#co-now')) $('#co-now').onclick = () => { PLAN_WEEK = null; renderPlan(); };
    $('#du-add').onclick = async () => {
      const name = $('#du-name').value.trim(), date = $('#du-date').value;
      if (!name || !date) { toast('事件和日期要填'); return; }
      const r = await apply('due_add', { name, date });
      if (r.ok) { $('#du-name').value = ''; toast(r.summary); await refresh(); }
    };
    $('#go-add').onclick = async () => {
      const title = $('#go-title').value.trim();
      if (!title) return;
      const r = await apply('goal_add', { title });
      if (r.ok) { $('#go-title').value = ''; toast(r.summary); await refresh(); }
    };
    $$('[data-op="co-del"]').forEach(b => b.onclick = async () => {
      if (!confirm('从课表删掉这门？')) return;
      const r = await apply('course_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
    $$('[data-op="du-del"]').forEach(b => b.onclick = async () => {
      if (!confirm('删掉这个倒数日？')) return;
      const r = await apply('due_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
    $$('[data-op="go-step"]').forEach(b => b.onclick = () => {
      formModal('给目标加一步', [{ name: 'step', label: '步骤' }], async d =>
        apply('goal_update', { id: b.dataset.id, add_step: d.step }));
    });
    $$('[data-op="go-done"]').forEach(b => b.onclick = async () => {
      const r = await apply('goal_done', { id: b.dataset.id, done: b.dataset.done === '1' });
      if (r.ok) { toast(r.summary); await refresh(); } else toast(r.err || '操作失败');
    });
    $$('[data-op="go-del"]').forEach(b => b.onclick = async () => {
      if (!confirm('删掉这个目标？')) return;
      const r = await apply('goal_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); } else toast(r.err || '删除失败');
    });
  }

  // ---------- 视图 7：AI 与外部接入 ----------
  function renderAI() {
    const base = S.apiBase || ('http://127.0.0.1:' + (S.port || 18761));
    let html = `<div class="card"><h2>接口与 AI 接入</h2>
      <div class="contract-hero"><span class="contract-seal">${ICON('whale')}</span><div><b>鲸鱼娘的魔法契约书</b><span>把本机接口交给值得信赖的 AI 伙伴，一起照看星海手账。</span></div></div>
      <p class="muted">学习平台和桌宠共用同一份数据。桌宠的模型可以只做简单提醒和陪伴（读「今日提醒」即可），不用根据笔记生成整份计划；所有功能也都能通过本机 REST / MCP 接口读写。</p>
      <div class="field" style="margin-top:12px"><label>MCP 地址（支持 MCP 的客户端直接挂这个）</label><div class="code">${esc(base)}/mcp</div></div>
      <div class="field"><label>本机 token（请求头 X-Study-Token，重置后旧的立即失效）</label><div class="code">${esc(TOKEN)}</div></div>
      <div class="row" style="margin-top:8px"><button class="btn" id="ai-export">${ICON('download')}导出计划 JSON</button><button class="btn" id="ai-import">${ICON('upload')}粘贴导入计划</button><button class="btn" id="ai-skill">${ICON('book')}查看 AI 接入说明</button></div></div>`;
    html += `<div class="card"><h2>接口速查 <span class="hint">完整清单：GET /api/study/capabilities（REST + MCP 工具）</span></h2><div class="code">GET  ${esc(base)}/api/study/today     今日提醒汇总（待办/打卡/错题/计划/倒数日/课程/专注）
GET  ${esc(base)}/api/study/state     读取全部学习数据
GET  ${esc(base)}/api/study/review    只读学习计划（含小阶段 stages / 记录 records）
POST ${esc(base)}/api/study/review/add|update|done|delete        学习计划增改/完成/删
POST ${esc(base)}/api/study/review/plan|shift               让 AI 排计划 / 顺延逾期
POST ${esc(base)}/api/study/review/stage_add|stage_toggle|stage_delete 小阶段
GET  ${esc(base)}/api/study/todos     只读待办（含今天/逾期）
GET  ${esc(base)}/api/study/todo/detail?id=  待办详情（全部子项）
POST ${esc(base)}/api/study/todo/add|update|done|delete          待办增改/完成/删
POST ${esc(base)}/api/study/todo/entry_add|entry_toggle|entry_delete 待办子项
GET  ${esc(base)}/api/study/checkins  只读打卡（?id= 看单个详情）
POST ${esc(base)}/api/study/checkin/add|mark|rename|delete       打卡习惯
POST ${esc(base)}/api/study/checkin/focus   用打卡习惯开始专注模式（正计时）
GET  ${esc(base)}/api/study/mistakes  错题与疑惑（?kind=mistake|doubt&category=&tag=&q=&due=1）
GET  ${esc(base)}/api/study/mistake/detail?id=  或 /api/study/mistakes/&lt;id&gt; 看详情
POST ${esc(base)}/api/study/mistake/add|update|review|delete     错题/疑惑（可带 category/tags）
GET  ${esc(base)}/api/study/focus     专注状态、今日轮次与成果
POST ${esc(base)}/api/study/focus/start|pause|resume|end|cancel|result_save|decide
GET  ${esc(base)}/api/study/courses|goals|dues|daylog             其他模块只读
POST ${esc(base)}/api/study/apply     统一写入（带 op_id 幂等；也可直接走上面便捷路径）
GET  ${esc(base)}/api/study/export    导出学习计划与待办
POST ${esc(base)}/api/study/import    一键导入计划 JSON
POST ${esc(base)}/mcp                 MCP（tools/list、tools/call；含 study_today 等）
GET  ${esc(base)}/api/study/capabilities  查看所有 REST 路径和 MCP 工具说明</div>
      <p class="muted" style="margin-top:10px">只监听 127.0.0.1，不联网；token 在桌宠「更多设置 → 学习平台接口」里可重置。</p></div>`;
    $('#view').innerHTML = html;
    $('#ai-skill').onclick = async () => {
      const r = await fetch('/study_skill.md?v=10');
      const txt = r.ok ? await r.text() : '（读取失败，请确认 study_skill.md 在程序目录里）';
      modal(`<h3>AI 接入说明（可直接复制给外部 AI）</h3>
        <div class="code" style="max-height:340px">${esc(txt)}</div>
        <div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
      $('#m_cancel').onclick = closeModal;
    };
    $('#ai-export').onclick = async () => {
      const r = await api('GET', '/api/study/export');
      modal(`<h3>导出计划 JSON</h3><div class="code">${esc(JSON.stringify(r.plan, null, 2))}</div>
        <div class="foot"><button class="btn" id="m_cancel">关闭</button></div>`);
      $('#m_cancel').onclick = closeModal;
    };
    $('#ai-import').onclick = () => {
      modal(`<h3>导入计划 JSON</h3><p class="muted">粘贴 AI 生成的学习平台计划 JSON，幂等合入，不会重复。</p>
        <textarea id="im-json" style="min-height:160px" placeholder='{"format":"whalepet-study-plan","reviewPlans":[...],"todos":[...]}'></textarea>
        <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">导入</button></div>`);
      $('#m_cancel').onclick = closeModal;
      $('#m_ok').onclick = async () => {
        let plan; try { plan = JSON.parse($('#im-json').value); } catch (e) { toast('JSON 格式不对'); return; }
        const r = await api('POST', '/api/study/import', { plan });
        if (r.ok) { closeModal(); toast('导入完成'); await refresh(); }
        else {
          if (r.review && r.review.ok) await refresh();
          const msg = r.err || ((r.errors || []).join('；') || '导入失败');
          toast(msg.slice(0, 140));
        }
      };
    };
  }

  // ---------- 列表条目渲染与操作 ----------
  function itemRow(r, scope) {
    if (scope === 'review' || scope === 'review-full') {
      const today = (S.now && S.now.date) || ymd(new Date());
      const due = !r.done && r.date && r.date <= today;
      const stages = Array.isArray(r.stages) ? r.stages : [];
      const stageDone = stages.filter(s => s.done).length;
      const focusN = (Array.isArray(r.records) ? r.records : []).filter(e => e.type === 'focus').length;
      return `<div class="item plan-item${r.done ? ' done' : ''}">
        <button class="chk${r.done ? ' on' : ''}" data-op="rp-done" data-id="${esc(r.id)}" data-done="${r.done ? 0 : 1}">${ICON('check')}</button>
        <div class="body plan-body" data-op="rp-open" data-id="${esc(r.id)}" title="点开看详情、小阶段与记录">
          <div class="t">${esc(planLabel(r))}</div>
          <div class="meta">${r.date ? `<span class="tag${due ? ' warn' : ''}">${esc(r.date)}</span>` : ''}
            ${r.at ? `<span class="tag">${ICON('bell')}提醒 ${esc(String(r.at).replace('T', ' '))}</span>` : ''}
            ${r.priority ? `<span class="tag ${r.priority === 2 ? 'danger' : 'warn'}">${r.priority === 2 ? '紧急' : '重要'}</span>` : ''}
            ${stages.length ? `<span class="tag${stageDone === stages.length ? ' ok' : ''}">小阶段 ${stageDone}/${stages.length}</span>` : ''}
            ${focusN ? `<span class="tag">${ICON('focus')}专注 ${focusN} 次</span>` : ''}
            ${r.note ? `<span class="note-one">${esc(r.note)}</span>` : ''}</div></div>
        <div class="ops"><button class="btn sm" data-op="rp-focus" data-id="${esc(r.id)}" title="选这条任务进入专注模式">${ICON('play')}专注</button>
          <button class="btn sm" data-op="rp-detail" data-id="${esc(r.id)}">${ICON('eye')}详情</button>
          <button class="btn sm" data-op="rp-edit" data-id="${esc(r.id)}">${ICON('edit')}改</button>
          <button class="btn sm danger" data-op="rp-del" data-id="${esc(r.id)}">${ICON('trash')}删</button></div></div>`;
    }
    const today = (S.now && S.now.date) || ymd(new Date());
    const tx = todoDateTime(r);
    const overdue = !r.done && !!tx.day && tx.day < today;
    return `<div class="item todo-item${r.done ? ' done' : ''}">
      <button class="chk${r.done ? ' on' : ''}" data-op="td-done" data-id="${esc(r.id)}" data-done="${r.done ? 0 : 1}" title="${r.done ? '点一下恢复为未完成' : '标记完成'}">${ICON('check')}</button>
      <div class="body"><div class="t">${esc(r.text)}</div>
        <div class="meta">${tx.day ? `<span class="tag${overdue ? ' danger' : ''}">${esc(tx.day)}</span>` : ''}
          ${tx.hm ? `<span>${esc(tx.hm)}</span>` : (tx.day ? '<span class="muted">只填日期</span>' : '')}
          ${!tx.day && r.at ? `<span>${esc(String(r.at).replace('T', ' '))}</span>` : ''}
          ${r.entryTotal ? `<span class="tag cat">子项 ${r.entryDone}/${r.entryTotal}</span>` : ''}</div></div>
      <div class="ops">${r.done ? '' : `<button class="btn sm" data-op="td-focus" data-id="${esc(r.id)}" title="用这条待办开始正计时专注">${ICON('play')}专注</button>`}
        <button class="btn sm" data-op="td-entry" data-id="${esc(r.id)}">${ICON('plus')}子项</button>
        <button class="btn sm" data-op="td-edit" data-id="${esc(r.id)}">${ICON('edit')}改</button>
        <button class="btn sm danger" data-op="td-del" data-id="${esc(r.id)}">${ICON('trash')}删</button></div></div>`;
  }
  function bindItemOps(scope) {
    $$('[data-op^="rp-"]').forEach(b => {
      const op = b.dataset.op, id = b.dataset.id;
      if (op === 'rp-open') {
        b.onclick = e => {
          if (e.target.closest('button')) return;
          if (window.getSelection && String(window.getSelection()).trim()) return;
          e.stopPropagation();
          openPlanDetail(id);
        };
        return;
      }
      b.onclick = async () => {
        const r = byDateFlat(id);
        if (op === 'rp-done') { const x = await apply('review_done', { id, done: b.dataset.done === '1' }); if (x.ok) { toast(x.summary); await refresh(); } }
        else if (op === 'rp-detail') openPlanDetail(id);
        else if (op === 'rp-focus') gotoFocusPlan(id);
        else if (op === 'rp-edit') { if (r) reviewForm(r); else toast('这条学习计划已经不在了'); }
        else if (op === 'rp-del') { if (confirm('删掉这条学习计划？')) { const x = await apply('review_delete', { id }); if (x.ok) { toast(x.summary); await refresh(); } } }
      };
    });
    $$('[data-op^="td-"]').forEach(b => b.onclick = async () => {
      const op = b.dataset.op, id = b.dataset.id;
      if (op === 'td-done') { const x = await apply('todo_done', { id, done: b.dataset.done === '1' }); if (x.ok) { toast(x.summary); await refresh(); } }
      else if (op === 'td-focus') {
        const t = (S.todos || []).find(x => x.id === id);
        const x = await applyQuiet('focus_start', { id, countup: true });
        if (x && x.ok) {
          setFocusPlan('');
          toast(x.summary || '开始专注，正计时中');
          await refresh();
          switchView('focus');
        } else if (x && x.code === 'E_RUNNING') {
          toast('已有一轮专注在进行');
          switchView('focus');
        } else {
          toast((x && (x.err || x.summary)) || ('开始专注失败' + (t ? '' : '，这条待办可能已经不在了')));
        }
      }
      else if (op === 'td-edit') {
        const t = (S.todos || []).find(x => x.id === id);
        if (t) todoForm(t); else toast('这条待办已经不在了');
      }
      else if (op === 'td-del') { if (confirm('删掉这条待办？')) { const x = await apply('todo_delete', { id }); if (x.ok) { toast(x.summary); await refresh(); } } }
      else if (op === 'td-entry') formModal('加一条子项 / 进展', [{ name: 'text', label: '内容' }], d => apply('todo_entry_add', { id, text: d.text }));
    });
  }

  // ---------- 视图 7：日历总览（只读，按天查看全部安排） ----------
  const WD_IDX = w => ((w + 6) % 7) + 1; // JS getDay(0=日) -> 周一=1..周日=7
  function dayBuckets(day) {
    const b = { review: [], todo: [], checkin: [], mistake: [], course: [], due: [], focus: [], log: [] };
    const d = new Date(day + 'T00:00:00');
    const dow = WD_IDX(d.getDay());
    ((S.reviewPlans || {}).items || []).forEach(r => { if (r.date === day) b.review.push(r); });
    (S.todos || []).forEach(t => {
      if (t.date === day || (t.at && t.at.slice(0, 10) === day)) b.todo.push(t);
    });
    b.todo = sortTodosByTime(b.todo, 'time-asc');
    (S.checkinTasks || []).forEach(c => { if (c.days && c.days[day]) b.checkin.push(c); });
    (S.mistakes || []).forEach(m => { if (!m.archived && m.next === day) b.mistake.push(m); });
    (S.courses || []).forEach(c => {
      if (!c.tba && c.start && Number(c.day) === dow && courseActiveOnDate(c, day)) b.course.push(c);
    });
    (S.dues || []).forEach(x => { if (x.date === day) b.due.push(x); });
    (S.weekRounds || []).forEach(r => { if (r.d === day) b.focus.push(r); });
    const log = (S.daylog || {})[day];
    if (log) b.log.push(log);
    return b;
  }
  function dayCount(b) {
    return b.review.length + b.todo.length + b.checkin.length + b.mistake.length
      + b.course.length + b.due.length + b.focus.length + b.log.length;
  }
  function renderCalendarBoard() {
    const today = (S.now && S.now.date) || ymd(new Date());
    if (!SEL_DAY) SEL_DAY = today;
    let html = `<div class="card">
      <h2>日历总览 <span class="hint">点某天看当天安排，点「添加任务」或双击日期都能给那天加任务</span></h2>
      <div class="cal-head">
        <div class="row"><button class="btn sm" id="cb-prev" aria-label="上个月">${ICON('chev-left')}</button><b id="cb-title"></b><button class="btn sm" id="cb-next" aria-label="下个月">${ICON('chev-right')}</button></div>
        <div class="row"><button class="btn sm" id="cb-today">${ICON('calendar')}回到今天</button></div>
      </div>
      <div class="cal-board"><div class="cal" id="cb-cal"></div><div class="day-pane" id="cb-day"></div></div>
    </div>`;
    $('#view').innerHTML = html;
    const draw = () => {
      $('#cb-title').textContent = CAL_VIEW.getFullYear() + ' 年 ' + (CAL_VIEW.getMonth() + 1) + ' 月';
      const first = new Date(CAL_VIEW.getFullYear(), CAL_VIEW.getMonth(), 1);
      const start = new Date(first); start.setDate(1 - ((first.getDay() + 6) % 7));
      let cells = WD.map(w => `<div class="dow">周${w}</div>`).join('');
      for (let i = 0; i < 42; i++) {
        const dt = new Date(start); dt.setDate(start.getDate() + i);
        const key = ymd(dt);
        const out = dt.getMonth() !== CAL_VIEW.getMonth();
        const b = dayBuckets(key);
        const n = dayCount(b);
        const dots = [
          b.review.length ? 'b' : '', b.todo.length ? 'v' : '', b.mistake.length ? 'w' : '',
          b.course.length ? 'c' : '', (b.checkin.length || b.due.length || b.focus.length) ? 'g' : ''
        ].filter(Boolean).slice(0, 4).map(c => `<i class="cdot ${c}"></i>`).join('');
        cells += `<div class="cb-cell${out ? ' out' : ''}${key === today ? ' today' : ''}${key === SEL_DAY ? ' sel' : ''}" data-day="${key}">
          <div class="dnum">${dt.getDate()}</div>
          <div class="cb-dots">${dots}</div>${n ? `<span class="cb-n">${n}</span>` : ''}${key === today ? `<span class="whale-stamp">${ICON('whale')}</span>` : ''}</div>`;
      }
      $('#cb-cal').innerHTML = cells;
      $$('.cb-cell', $('#cb-cal')).forEach(el => {
        el.onclick = () => { SEL_DAY = el.dataset.day; draw(); };
        el.ondblclick = () => reviewForm(null, el.dataset.day);
      });
      renderDayPane(SEL_DAY, today);
    };
    $('#cb-prev').onclick = () => { CAL_VIEW = new Date(CAL_VIEW.getFullYear(), CAL_VIEW.getMonth() - 1, 1); draw(); };
    $('#cb-next').onclick = () => { CAL_VIEW = new Date(CAL_VIEW.getFullYear(), CAL_VIEW.getMonth() + 1, 1); draw(); };
    $('#cb-today').onclick = () => { CAL_VIEW = new Date(); SEL_DAY = today; draw(); };
    draw();
  }
  function renderDayPane(day, today) {
    const b = dayBuckets(day);
    const d = new Date(day + 'T00:00:00');
    const wd = '周' + WD[(d.getDay() + 6) % 7];
    const n = dayCount(b);
    let html = `<div class="dp-head"><div><b>${esc(day)}</b> <span class="muted">${wd}${day === today ? ' · 今天' : ''}</span></div>
      <div class="row"><span class="tag">${n} 项</span><button class="btn pri sm" id="cb-add">${ICON('plus')}添加任务</button></div></div>`;
    const secs = [];
    if (b.review.length) secs.push(['学习计划', 'b', b.review.map(r => {
      const st = Array.isArray(r.stages) ? r.stages : [];
      const stDone = st.filter(s => s.done).length;
      return `<div class="dp-row dp-plan" data-plan-id="${esc(r.id)}" title="点开看详情、小阶段与记录">
        <div class="t${r.done ? ' done' : ''}">${esc([r.subject, r.chapter].filter(Boolean).join(' · ') || '复习')}</div>
        <div class="meta">${r.done ? '<span class="tag ok">已完成</span>' : ''}
          ${r.at ? `<span class="tag">提醒 ${esc(String(r.at).replace('T', ' '))}</span>` : ''}
          ${r.priority === 2 ? '<span class="tag danger">紧急</span>' : (r.priority === 1 ? '<span class="tag warn">重要</span>' : '')}
          ${st.length ? `<span class="tag${stDone === st.length ? ' ok' : ''}">小阶段 ${stDone}/${st.length}</span>` : ''}
          ${r.note ? `<span>${esc(r.note)}</span>` : ''}</div></div>`;
    }).join('')]);
    if (b.todo.length) secs.push(['待办', 'v', b.todo.map(t => {
      const tx = todoDateTime(t);
      return `<div class="dp-row"><div class="t${t.done ? ' done' : ''}">${esc(t.text)}</div>
       <div class="meta">${t.done ? '<span class="tag ok">已完成</span>' : ''}
         ${tx.hm ? `<span class="tag">${esc(tx.hm)}</span>` : '<span class="muted">只填日期</span>'}
         ${t.entryTotal ? `<span>子项 ${t.entryDone}/${t.entryTotal}</span>` : ''}</div></div>`;
    }).join('')]);
    if (b.course.length) secs.push(['课程（按周次）', 'c', b.course.map(c =>
      `<div class="dp-row"><div class="t">${esc(c.name)}</div>
       <div class="meta"><span class="tag">${esc(c.start || '')}${c.end ? '–' + esc(c.end) : ''}</span>
         <span class="tag">${esc(courseWeekText(c))}</span>${c.place ? `<span>${esc(c.place)}</span>` : ''}</div></div>`).join('')]);
    if (b.mistake.length) secs.push(['错题与疑惑复习', 'w', b.mistake.map(m =>
      `<div class="dp-row"><div class="t">${esc(m.text)}</div>
       <div class="meta"><span class="tag${mistakeKind(m) === 'doubt' ? ' warn' : ''}">${mistakeKindLabel(m)}</span><span class="tag">${esc(m.subject)}</span><span>第 ${m.stage} 档 · 过了 ${m.hits} 次</span></div></div>`).join('')]);
    if (b.checkin.length) secs.push(['当日打卡', 'g', b.checkin.map(c =>
      `<div class="dp-row"><div class="t">${ICON('check')} ${esc(c.name)}</div><div class="meta"><span class="tag ok">已打卡</span></div></div>`).join('')]);
    if (b.focus.length) secs.push(['专注', 'w', b.focus.map(r =>
      `<div class="dp-row"><div class="t">${esc(r.todo || '自由专注')}</div>
       <div class="meta"><span class="tag">${r.min} 分钟</span></div></div>`).join('')]);
    if (b.due.length) secs.push(['倒数日', 'r', b.due.map(x =>
      `<div class="dp-row"><div class="t">${esc(x.name)}</div>
       <div class="meta"><span class="tag${x.diff >= 0 && x.diff <= 7 ? ' warn' : ''}">${x.diff >= 0 ? '还有 ' + x.diff + ' 天' : '已过 ' + (-x.diff) + ' 天'}</span></div></div>`).join('')]);
    if (b.log.length) secs.push(['当日记录', 'b', b.log.map(l =>
      `<div class="dp-row"><div class="t">${esc(typeof l === 'string' ? l : (l.text || l.title || JSON.stringify(l)))}</div></div>`).join('')]);
    if (!secs.length) html += emptyHtml('这一天还没有安排', '撕一张小纸条，写下第一件想做的事');
    else html += secs.map(s => `<div class="dp-sec"><h4 class="${s[1]}">${s[0]}</h4>${s[2]}</div>`).join('');
    $('#cb-day').innerHTML = html;
    const addBtn = $('#cb-add');
    if (addBtn) addBtn.onclick = () => reviewForm(null, day);
    $$('#cb-day .dp-plan').forEach(el => el.onclick = () => {
      if (window.getSelection && String(window.getSelection()).trim()) return;
      openPlanDetail(el.dataset.planId);
    });
  }

  // ---------- 路由 ----------
  const TITLES = {
    review: ['学习计划', '按日期或科目查看，同日期按重要程度排序，可让 AI 帮排'],
    calendar: ['日历总览', '查看每天安排，并可给某一天添加学习任务'],
    todo: ['任务与待办', '和桌宠、模型共用同一份待办'],
    checkin: ['打卡与习惯', '连续天数与完成率，和桌宠同步'],
    mistake: ['错题与疑惑', '错题和没弄懂的疑惑共用间隔复习，到期提醒'],
    focus: ['专注与统计', '学习时长与近 7 天趋势'],
    plan: ['课表与目标', '课程表、目标步骤、倒数日'],
    ai: ['AI 与外部接入', 'MCP 与计划导入导出']
  };
  const RENDER = { review: renderReview, calendar: renderCalendarBoard, todo: renderTodo, checkin: renderCheckin,
    mistake: renderMistake, focus: renderFocus, plan: renderPlan, ai: renderAI };
  function render() {
    const t = TITLES[VIEW] || TITLES.review;
    $('#view-title').textContent = t[0];
    $('#view-sub').textContent = t[1];
    $('#side-today').textContent = (S.now ? S.now.date : '') + (S.now ? ' ' + S.now.hm : '') + ' · 数据已与桌宠互通';
    const viewEl = $('#view');
    if (viewEl) viewEl.className = 'view page page-' + VIEW;
    document.body.dataset.view = VIEW;
    renderStats();
    (RENDER[VIEW] || renderReview)();
  }

  $$('#nav .nav-i').forEach(b => b.onclick = () => switchView(b.dataset.v));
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
})();
