/* 视图 3：打卡与习惯（列表 + 每个打卡独立的按计划时间线页面；保留详情说明、提醒、历史、专注）。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import { S, ymd, WD, setFocusPlan } from '../state.js';
import { apply, applyQuiet, refresh } from '../api.js';
import { toast, modal, closeModal } from '../ui.js';
import { switchView } from '../router.js';

let detailId = '';
let addOpen = false;
let editingPlan = false;
let planDraft = [];
let scrollToCur = false;

function fmtDur(sec) {
  const s = Math.max(0, Number(sec) || 0);
  if (!s) return '';
  const m = Math.floor(s / 60);
  return m >= 1 ? (s % 60 ? `${m}分${s % 60}秒` : `${m}分钟`) : `${s}秒`;
}

function fmtHm(iso) {
  const s = String(iso || '');
  return s.length >= 16 && s.includes('T') ? s.slice(11, 16) : '';
}

function dowLabel(day) {
  const d = new Date(day + 'T00:00:00');
  return isNaN(d.getTime()) ? '' : '周' + WD[(d.getDay() + 6) % 7];
}

function todayStr() {
  return (S.now && S.now.date) || ymd(new Date());
}

function planOf(c) {
  return Array.isArray(c.plan)
    ? c.plan
      .filter(p => p && typeof p === 'object' && p.id && p.text)
      .map(p => ({ id: String(p.id), text: String(p.text) }))
    : [];
}

function doneIdsOf(c, today) {
  const pd = c.planDays && typeof c.planDays === 'object' ? c.planDays : {};
  const arr = pd[today];
  const plan = planOf(c);
  const ids = new Set(plan.map(p => p.id));
  return Array.isArray(arr) ? arr.map(String).filter(x => ids.has(x)) : [];
}

async function startCheckinFocus(cid) {
  const cks = S.checkinTasks || [];
  const c = cks.find(x => x.id === cid);
  const x = await applyQuiet('focus_start', { ck_id: cid, countup: true });
  if (x && x.ok) {
    closeModal();
    setFocusPlan('');
    toast(x.summary || ('开始打卡专注「' + (c ? c.name : '') + '」'));
    await refresh();
    switchView('focus');
  } else if (x && x.code === 'E_RUNNING') {
    closeModal();
    toast('已有一轮专注在进行');
    switchView('focus');
  } else {
    toast((x && (x.err || x.summary)) || '开始打卡专注失败');
  }
}

function openCheckinDetail(id) {
  const cks = S.checkinTasks || [];
  const c = cks.find(x => x.id === id);
  if (!c) { toast('这个打卡已经不在了'); return; }
  const today = todayStr();
  const days = c.days || {};
  const notes = c.notes || {};
  const todayNote = notes[today] || {};
  const allDates = Array.from(new Set([
    ...Object.keys(days).filter(k => days[k]),
    ...Object.keys(notes)
  ])).sort().reverse();
  const recRows = allDates.length ? allDates.map(d => {
    const n = notes[d] || {};
    const dur = fmtDur(n.focusSec);
    const atTxt = fmtHm(n.at);
    return `<div class="pd-rec ck-note-row" data-day="${esc(d)}">
      <div class="row" style="align-items:center;gap:6px;flex-wrap:wrap">
        <b>${esc(d)}</b><span class="muted" style="font-size:12px">${esc(dowLabel(d))}</span>
        ${days[d] ? '<span class="tag ok">已打卡</span>' : '<span class="tag">未打卡</span>'}
        ${dur ? `<span class="tag">专注 ${esc(dur)}</span>` : ''}
        ${atTxt ? `<span class="muted" style="font-size:11.5px;margin-left:auto">打卡于 ${esc(atTxt)}</span>` : ''}
      </div>
      <div class="row" style="margin-top:7px;gap:6px">
        <input class="grow ck-hist-note" data-day="${esc(d)}" placeholder="写这天的打卡详情，如背了多少词、做了什么…" value="${esc(n.text || '')}" maxlength="1000">
        <button class="btn sm ck-hist-save" data-day="${esc(d)}">保存</button>
      </div>
    </div>`;
  }).join('') : '<div class="muted">还没有打卡记录；打过卡或补卡后，每一天的详情都会保存在这里</div>';

  modal(`<h3>打卡详情 · ${esc(c.name)} ${c.done ? '<span class="tag ok">今天已打</span>' : '<span class="tag">今天待打卡</span>'}</h3>
    <div class="meta" style="margin-top:6px">
      <span class="tag${c.streak ? ' ok' : ''}">连续 ${c.streak} 天</span>
      <span>累计 ${c.total} 天</span><span>始于 ${esc(c.since)}</span>
    </div>
    <div class="pd-sec">
      <div class="pd-sec-h"><b>习惯设置</b><span>详情与每日提醒时间</span></div>
      <div class="field" style="margin-bottom:8px">
        <label class="muted" style="display:block;font-size:12px;margin-bottom:4px">详情说明（打卡要求、具体做什么）</label>
        <textarea id="ckd-detail" rows="2" placeholder="例如：用不背单词 App 背 50 个新词，复习旧词不限" style="width:100%;box-sizing:border-box">${esc(c.detail || '')}</textarea>
      </div>
      <div class="row" style="align-items:center;gap:8px;flex-wrap:wrap">
        <label class="muted" style="font-size:12.5px">每天提醒时间</label>
        <input id="ckd-remind" type="time" value="${esc(c.remindAt || '')}">
        <span class="muted" style="font-size:12px">留空则不提醒；到点还没打卡时桌宠会提醒你</span>
      </div>
      <div class="row" style="margin-top:8px;justify-content:flex-end">
        <button class="btn pri sm" id="ckd-save">保存详情与提醒</button>
      </div>
    </div>
    <div class="pd-sec">
      <div class="pd-sec-h"><b>今日打卡与专注</b><span>${esc(today)}</span></div>
      <div class="row" style="gap:6px">
        <input id="ckd-today-note" class="grow" placeholder="今天的打卡详情（可选），打卡时一起记下" value="${esc(todayNote.text || '')}" maxlength="1000">
        <button class="btn sm${c.done ? '' : ' pri'}" id="ckd-mark">${c.done ? '更新今天详情' : '打卡'}</button>
      </div>
      ${todayNote.focusSec ? `<div class="muted" style="font-size:12px;margin-top:5px">今天已累计专注 ${esc(fmtDur(todayNote.focusSec))}（结束专注后选「完成」会自动累加并打卡）</div>` : ''}
    </div>
    <div class="pd-sec">
      <div class="pd-sec-h"><b>补记某天打卡</b><span>给过去某天补卡并写详情</span></div>
      <div class="row" style="gap:6px;flex-wrap:wrap">
        <input id="ckd-back-date" type="date" value="${esc(today)}">
        <input id="ckd-back-note" class="grow" placeholder="那天的打卡详情（可选）" maxlength="1000" style="min-width:160px">
        <button class="btn sm" id="ckd-back-btn">补打卡</button>
      </div>
    </div>
    <div class="pd-sec">
      <div class="pd-sec-h"><b>历史打卡详情</b><span>共 ${allDates.length} 条记录</span></div>
      <div class="pd-recs ck-hist-box" style="display:flex;flex-direction:column;gap:8px;max-height:300px;overflow-y:auto">${recRows}</div>
    </div>
    <div class="foot">
      <button class="btn sm" id="ckd-open-plan">按计划打卡页 ›</button>
      <button class="btn danger" id="ckd-del">删除打卡</button>
      <button class="btn" id="ckd-close">关闭</button>
      <button class="btn pri" id="ckd-focus">进入专注</button>
    </div>`, 'modal-wide');

  $('#ckd-close').onclick = closeModal;
  $('#ckd-focus').onclick = () => startCheckinFocus(id);
  $('#ckd-open-plan').onclick = () => { closeModal(); openPlanPage(id); };
  $('#ckd-del').onclick = async () => {
    if (!confirm('删掉这个打卡习惯？历史打卡记录也会一起删。')) return;
    const r = await apply('checkin_delete', { id });
    if (r.ok) { closeModal(); detailId = ''; toast(r.summary); await refresh(); }
  };
  $('#ckd-save').onclick = async () => {
    const detail = ($('#ckd-detail').value || '').trim();
    const remindAt = $('#ckd-remind').value || '';
    const r = await apply('checkin_update', { id, detail, remindAt });
    if (r.ok) { toast(r.summary || '已保存'); await refresh(); openCheckinDetail(id); }
  };
  $('#ckd-mark').onclick = async () => {
    const note = $('#ckd-today-note').value || '';
    // 已打卡时只更新当天记录（checkin_update 不动勾选与步骤）；未打卡才真正打卡
    const r = c.done
      ? await apply('checkin_update', { id, date: today, note })
      : await apply('checkin_mark', { id, note });
    if (r.ok) { toast(r.summary || (c.done ? '已保存' : '已打卡')); await refresh(); openCheckinDetail(id); }
  };
  $('#ckd-back-btn').onclick = async () => {
    const date = ($('#ckd-back-date').value || '').trim();
    const note = $('#ckd-back-note').value || '';
    if (!date) { toast('先选要补的日期'); return; }
    const r = await apply('checkin_mark', { id, date, note });
    if (r.ok) { toast(r.summary || '已补打卡'); await refresh(); openCheckinDetail(id); }
  };
  $$('#modal-box .ck-hist-save').forEach(b => b.onclick = async () => {
    const day = b.dataset.day;
    const inp = $(`#modal-box input.ck-hist-note[data-day="${day}"]`);
    const note = inp ? inp.value : '';
    const r = await apply('checkin_update', { id, date: day, note });
    if (r.ok) { toast('已保存 ' + day + ' 的详情'); await refresh(); openCheckinDetail(id); }
  });
}

/* ---------- 每个打卡的独立页面：左侧时间线向下流动，顺着计划打卡 ---------- */
function openPlanPage(id) {
  detailId = id;
  editingPlan = false;
  planDraft = [];
  scrollToCur = true;
  renderCheckin();
}

function scrollCurrentIntoView() {
  const host = $('#ck2-scroll');
  if (!host) return;
  const node = host.querySelector('.ck2-node.current') || host.querySelector('.ck2-node');
  if (node && typeof node.scrollIntoView === 'function') {
    node.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }
}

function editorHtml() {
  const rows = planDraft.map((row, i) => `<div class="ck2-erow">
      <span class="ck2-eno">${i + 1}</span>
      <input class="ck2-einput" data-i="${i}" maxlength="80" value="${esc(row.text || '')}" placeholder="第 ${i + 1} 步做什么…">
      <button type="button" class="btn sm ck2-ebtn" data-eact="up" data-i="${i}" title="上移" ${i === 0 ? 'disabled' : ''}>↑</button>
      <button type="button" class="btn sm ck2-ebtn" data-eact="down" data-i="${i}" title="下移" ${i === planDraft.length - 1 ? 'disabled' : ''}>↓</button>
      <button type="button" class="btn sm ck2-ebtn" data-eact="del" data-i="${i}" title="删除">×</button>
    </div>`).join('');
  return `<div class="ck2-editor">
      <p class="ck2-etip">提前把这次打卡要做的事按顺序排好；每天顺着这份计划一步步打卡，全部做完自动算今天已打卡。</p>
      ${rows || '<p class="muted" style="font-size:12.5px">还没有步骤，点下面「＋ 加一步」</p>'}
      <div class="row" style="gap:8px;flex-wrap:wrap;margin-top:10px">
        <button type="button" class="btn sm" id="ck2-add-step" ${planDraft.length >= 30 ? 'disabled' : ''}>${ICON('plus')}加一步</button>
        <button type="button" class="btn pri sm" id="ck2-save-plan">保存计划</button>
        <button type="button" class="btn sm" id="ck2-cancel-plan">收起</button>
      </div>
    </div>`;
}

function renderCheckinPage(c) {
  const today = todayStr();
  const plan = planOf(c);
  const doneIds = doneIdsOf(c, today);
  const doneCount = plan.filter(p => doneIds.includes(p.id)).length;
  const todayDone = !!(c.days && c.days[today]);
  let curIndex = plan.findIndex(p => !doneIds.includes(p.id));
  if (curIndex < 0) curIndex = plan.length;
  const allSteps = plan.length > 0 && doneCount >= plan.length;
  const notes = c.notes && typeof c.notes === 'object' ? c.notes : {};
  const noteText = (notes[today] && notes[today].text) || '';

  const stepNodes = plan.map((step, i) => {
    const done = doneIds.includes(step.id);
    const cur = i === curIndex && !todayDone;
    const state = done ? '已完成' : cur ? '当前这一步' : (i < curIndex ? '待补上' : '还没到');
    const hint = done ? '已勾上 · 再点可以取消这一步' : cur ? '顺着计划，点这里完成这一步' : '也可以先点；没到顺序的会记为待补';
    return `<div class="ck2-node${done ? ' done' : ''}${cur ? ' current' : ''}">
      <span class="ck2-dot" aria-hidden="true">${done ? '✓' : (i + 1)}</span>
      <button type="button" class="ck2-card" data-step="${esc(step.id)}">
        <span class="ck2-step-top"><em>第 ${i + 1} 步</em><span class="ck2-state">${state}</span></span>
        <span class="ck2-step-text">${esc(step.text)}</span>
        <span class="ck2-hint">${hint}</span>
      </button>
    </div>`;
  }).join('');

  const progressText = plan.length
    ? (allSteps ? '计划全部走完，今天的卡已经打上啦。' : `计划进度 ${doneCount}/${plan.length}，全部完成会自动打上今天的卡。`)
    : '还没有订计划：可以直接打卡，也可以点右上角「订计划」提前排好步骤。';

  const html = `<div class="card ck2-head-card">
      <div class="ck2-head">
        <button type="button" class="btn sm" id="ck2-back">‹ 返回</button>
        <div class="ck2-title">
          <h2>${esc(c.name)}</h2>
          <p>连续 ${c.streak || 0} 天 · 累计 ${c.total || 0} 天 · ${todayDone ? '今天已打卡' : '今天待打卡'}</p>
        </div>
        <button type="button" class="btn pri sm" id="ck2-plan-btn">${editingPlan ? '收起' : (plan.length ? '改计划' : '＋ 订计划')}</button>
      </div>
      ${editingPlan ? editorHtml() : ''}
    </div>
    <div class="card ck2-tl-card">
      <div class="ck2-scroll" id="ck2-scroll">
        <div class="ck2-timeline">
          <div class="ck2-line" aria-hidden="true"><i class="ck2-flow"></i></div>
          ${stepNodes}
          <div class="ck2-node ck2-final${todayDone ? ' done' : ''}${todayDone || !plan.length ? ' current' : ''}">
            <span class="ck2-dot" aria-hidden="true">★</span>
            <div class="ck2-card ck2-card-final">
              <div class="ck2-step-top"><em>本次打卡</em><span class="ck2-state">${todayDone ? '✓ 今天已完成' : '待完成'}</span></div>
              <p class="ck2-step-text">${progressText}</p>
              <textarea id="ck2-note" rows="2" maxlength="1000" placeholder="今天做了什么 / 感想（可选）">${esc(noteText)}</textarea>
              <div class="row ck2-final-actions">
                <button type="button" class="btn pri sm" id="ck2-save-note">${todayDone ? '保存今日记录' : (plan.length ? '保存今日记录' : '完成打卡')}</button>
                ${todayDone ? '<button type="button" class="btn sm" id="ck2-undo">撤销今日打卡</button>' : ''}
                <button type="button" class="btn sm" id="ck2-focus">进入专注</button>
                <button type="button" class="btn sm" id="ck2-more">设置与历史</button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>`;
  $('#view').innerHTML = html;

  $('#ck2-back').onclick = () => { detailId = ''; editingPlan = false; planDraft = []; renderCheckin(); };
  $('#ck2-plan-btn').onclick = () => {
    editingPlan = !editingPlan;
    if (editingPlan) planDraft = plan.length ? plan.map(p => ({ id: p.id, text: p.text })) : [{ text: '' }];
    scrollToCur = false;
    renderCheckin();
  };
  if (editingPlan) bindEditor(c);
  $$('#view .ck2-card[data-step]').forEach(btn => {
    btn.onclick = async () => {
      const sid = btn.dataset.step;
      const next = !doneIds.includes(sid);
      const r = await apply('checkin_step', { id: c.id, step_id: sid, done: next });
      if (r.ok) {
        toast(r.summary || '');
        scrollToCur = true;
        await refresh();
      }
    };
  });
  $('#ck2-save-note').onclick = async () => {
    const text = ($('#ck2-note').value || '').trim();
    // 没计划且今天还没打卡：这是「完成打卡」；有计划或已打卡：只保存今日记录，不动步骤/打卡状态
    const r = (!todayDone && !plan.length)
      ? await apply('checkin_mark', { id: c.id, note: text })
      : await apply('checkin_update', { id: c.id, date: today, note: text });
    if (r.ok) { toast(r.summary || (text ? '记录已保存' : '已打卡')); await refresh(); }
  };
  const undoBtn = $('#ck2-undo');
  if (undoBtn) undoBtn.onclick = async () => {
    const r = await apply('checkin_mark', { id: c.id, done: false });
    if (r.ok) { toast(r.summary || '已撤销今日打卡'); await refresh(); }
  };
  $('#ck2-focus').onclick = () => startCheckinFocus(c.id);
  $('#ck2-more').onclick = () => openCheckinDetail(c.id);

  if (scrollToCur) {
    scrollToCur = false;
    requestAnimationFrame(() => requestAnimationFrame(scrollCurrentIntoView));
  }
}

function bindEditor(c) {
  const syncInputs = () => {
    $$('#view .ck2-einput').forEach(inp => {
      const i = Number(inp.dataset.i);
      if (planDraft[i]) planDraft[i].text = inp.value;
    });
  };
  $$('#view .ck2-einput').forEach(inp => { inp.oninput = syncInputs; });
  $$('#view .ck2-ebtn').forEach(btn => {
    btn.onclick = () => {
      syncInputs();
      const i = Number(btn.dataset.i);
      const act = btn.dataset.eact;
      if (act === 'del') planDraft.splice(i, 1);
      else if (act === 'up' && i > 0) { const t = planDraft[i - 1]; planDraft[i - 1] = planDraft[i]; planDraft[i] = t; }
      else if (act === 'down' && i < planDraft.length - 1) { const t = planDraft[i + 1]; planDraft[i + 1] = planDraft[i]; planDraft[i] = t; }
      renderCheckinPage(c);
    };
  });
  $('#ck2-add-step').onclick = () => {
    syncInputs();
    if (planDraft.length >= 30) return;
    planDraft.push({ text: '' });
    renderCheckinPage(c);
    const inputs = $$('#view .ck2-einput');
    if (inputs.length) inputs[inputs.length - 1].focus();
  };
  $('#ck2-cancel-plan').onclick = () => { editingPlan = false; planDraft = []; renderCheckinPage(c); };
  $('#ck2-save-plan').onclick = async () => {
    syncInputs();
    const plan = planDraft
      .map(r => ({ id: r.id, text: String(r.text || '').trim() }))
      .filter(r => r.text)
      .map(r => (r.id ? { id: r.id, text: r.text } : { text: r.text }));
    const r = await apply('checkin_plan', { id: c.id, plan });
    if (r.ok) {
      editingPlan = false;
      planDraft = [];
      toast(r.summary || '计划已保存');
      scrollToCur = true;
      await refresh();
    }
  };
}

function renderCheckinList() {
  const cks = S.checkinTasks || [];
  const today = todayStr();
  const cksDone = cks.filter(c => c.done).length;
  const ckPct = cks.length ? Math.round(cksDone / cks.length * 100) : 0;
  const last7 = [];
  for (let i = 6; i >= 0; i--) {
    const d = new Date(today + 'T00:00:00'); d.setDate(d.getDate() - i);
    last7.push({ k: ymd(d), lb: WD[(d.getDay() + 6) % 7], today: i === 0 });
  }
  let html = `<div class="card fold-card${addOpen ? ' open' : ''}"><h2 class="fold-head" role="button" tabindex="0" aria-expanded="${addOpen}">新增打卡习惯<span class="fold-mark"><i>›</i>${addOpen ? '收起' : '展开'}</span></h2>
    <div class="fold-body">
    <div class="row"><input id="ck-name" class="grow" placeholder="如 每天背单词"><button class="btn pri" id="ck-add">${ICON('plus')}添加</button></div>
    <div class="row" style="margin-top:8px;gap:8px;flex-wrap:wrap">
      <input id="ck-detail" class="grow" placeholder="详情说明（可选），如：背 50 个新词 + 复习旧词" style="min-width:200px">
      <label class="muted" style="font-size:12.5px">提醒</label><input id="ck-remind" type="time" title="每日提醒时间（可选，留空不提醒）">
    </div></div></div>`;
  html += `<div class="card"><h2>每日打卡 <span class="hint">${cksDone}/${cks.length} 今天已打 · 点打卡名进入专属打卡页，按计划一步步来</span></h2>
    <div class="ck-hero">
      <div class="ck-ring" style="--pct:${ckPct}%"><div class="ck-ring-in">${ICON('whale')}<b>${cksDone}/${cks.length}</b><span>今日完成</span></div></div>
      <div class="ck-hero-tx"><span class="ck-kicker">${ICON('stamp')}今日打卡集章册</span>
        <b>${cks.length ? (cksDone >= cks.length ? '今天全部盖章完成啦！' : '今天还有 ' + (cks.length - cksDone) + ' 枚小星星等你盖') : '还没有打卡习惯'}</b>
        <p>每个打卡点进去是独立页面：左边一条时间线向下流动，节点就是这次的打卡内容；可以提前订好步骤计划，每天顺着计划打卡。</p></div>
    </div>`;
  html += cks.length ? cks.map(c => {
    const plan = planOf(c);
    const doneIds = doneIdsOf(c, today);
    const planLine = plan.length
      ? `计划 ${plan.length} 步 · 今天已完成 ${plan.filter(p => doneIds.includes(p.id)).length}/${plan.length}`
      : '还没订计划 · 点进去排步骤';
    const stamps = last7.map(d => {
      const done = !!(c.days && c.days[d.k]);
      return `<span class="ck-stamp${done ? ' done' : ''}${d.today ? ' today' : ''}" title="${esc(d.k)} ${done ? '已打卡' : '未打卡'}"><i>${done ? ICON('star') : ''}</i><small>${d.lb}</small></span>`;
    }).join('');
    return `<div class="item${c.done ? ' done' : ''}">
    <button class="chk${c.done ? ' on' : ''}" data-op="ck-mark" data-id="${esc(c.id)}" title="${c.done ? '今天已打卡（取消请到详情页或找 AI）' : '打卡今天'}">${ICON('check')}</button>
    <div class="body"><div class="t ck2-open" data-op="ck-open" data-id="${esc(c.id)}" title="点开按计划打卡">${esc(c.name)} ›</div>
      <div class="meta"><span class="tag${c.streak ? ' ok' : ''} ck-streak-tag">${ICON('crown')}连续 ${c.streak} 天</span><span>累计 ${c.total} 天</span>
        ${c.remindAt ? `<span class="tag">⏰ ${esc(c.remindAt)}</span>` : ''}
        ${c.done ? '<span class="tag ok">今天已打</span>' : '<span class="tag">今天待打卡</span>'}</div>
      ${c.detail ? `<div class="muted" style="font-size:12px;margin-top:3px">${esc(c.detail)}</div>` : ''}
      <button type="button" class="ck2-planline" data-op="ck-open" data-id="${esc(c.id)}">${planLine}</button>
      <div class="ck-stamps">${stamps}</div>
    </div><div class="ops" style="flex-wrap:wrap;justify-content:flex-end">
      <button class="btn sm" data-op="ck-detail" data-id="${esc(c.id)}" title="查看/编辑详情、提醒时间与历史打卡记录">详情</button>
      <button class="btn sm pri" data-op="ck-focus" data-id="${esc(c.id)}" title="以这个打卡习惯开始正计时专注（打卡模式），结束后可自动打卡">${ICON('focus')}专注</button>
      <button class="btn sm danger" data-op="ck-del" data-id="${esc(c.id)}">${ICON('trash')}删</button></div></div>`;
  }).join('')
    : emptyHtml('还没有打卡习惯，上面加一个', '从早睡、背单词或喝水开始');
  html += `</div>`;
  $('#view').innerHTML = html;
  const ckFold = $('#view .fold-head');
  if (ckFold) {
    const toggleFold = () => { addOpen = !addOpen; renderCheckin(); };
    ckFold.onclick = toggleFold;
    ckFold.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggleFold(); } };
  }
  $('#ck-add').onclick = async () => {
    const name = $('#ck-name').value.trim();
    if (!name) return;
    const detail = ($('#ck-detail') && $('#ck-detail').value || '').trim();
    const remindAt = ($('#ck-remind') && $('#ck-remind').value || '').trim();
    const r = await apply('checkin_add', { name, detail, remindAt });
    if (r.ok) {
      $('#ck-name').value = '';
      if ($('#ck-detail')) $('#ck-detail').value = '';
      if ($('#ck-remind')) $('#ck-remind').value = '';
      toast(r.summary); await refresh();
    }
  };
  $('#ck-name').onkeydown = e => { if (e.key === 'Enter') $('#ck-add').click(); };
  $$('[data-op="ck-mark"]').forEach(b => b.onclick = async () => {
    const r = await apply('checkin_mark', { id: b.dataset.id });
    if (r.ok) { toast(r.summary); await refresh(); }
  });
  $$('[data-op="ck-open"]').forEach(b => b.onclick = () => openPlanPage(b.dataset.id));
  $$('[data-op="ck-detail"]').forEach(b => b.onclick = () => openCheckinDetail(b.dataset.id));
  $$('[data-op="ck-focus"]').forEach(b => b.onclick = () => startCheckinFocus(b.dataset.id));
  $$('[data-op="ck-del"]').forEach(b => b.onclick = async () => {
    if (!confirm('删掉这个打卡习惯？历史打卡记录也会一起删。')) return;
    const r = await apply('checkin_delete', { id: b.dataset.id });
    if (r.ok) { toast(r.summary); await refresh(); }
  });
}

function renderCheckin() {
  if (detailId) {
    const c = (S.checkinTasks || []).find(x => x.id === detailId);
    if (c) { renderCheckinPage(c); return; }
    detailId = '';
    editingPlan = false;
  }
  renderCheckinList();
}

export { renderCheckin, openCheckinDetail };
