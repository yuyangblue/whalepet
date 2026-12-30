/* 视图 3：打卡与习惯（含详情说明、每日提醒、历史打卡详情与进入专注）。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import { S, ymd, WD, setFocusPlan } from '../state.js';
import { apply, applyQuiet, refresh } from '../api.js';
import { toast, modal, closeModal } from '../ui.js';
import { switchView } from '../router.js';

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
  const today = (S.now && S.now.date) || ymd(new Date());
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
      <button class="btn danger" id="ckd-del">删除打卡</button>
      <button class="btn" id="ckd-close">关闭</button>
      <button class="btn pri" id="ckd-focus">进入专注</button>
    </div>`, 'modal-wide');

  $('#ckd-close').onclick = closeModal;
  $('#ckd-focus').onclick = () => startCheckinFocus(id);
  $('#ckd-del').onclick = async () => {
    if (!confirm('删掉这个打卡习惯？历史打卡记录也会一起删。')) return;
    const r = await apply('checkin_delete', { id });
    if (r.ok) { closeModal(); toast(r.summary); await refresh(); }
  };
  $('#ckd-save').onclick = async () => {
    const detail = ($('#ckd-detail').value || '').trim();
    const remindAt = $('#ckd-remind').value || '';
    const r = await apply('checkin_update', { id, detail, remindAt });
    if (r.ok) { toast(r.summary || '已保存'); await refresh(); openCheckinDetail(id); }
  };
  $('#ckd-mark').onclick = async () => {
    const note = $('#ckd-today-note').value || '';
    const r = await apply('checkin_mark', { id, note });
    if (r.ok) { toast(r.summary || '已打卡'); await refresh(); openCheckinDetail(id); }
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
    <div class="row"><input id="ck-name" class="grow" placeholder="如 每天背单词"><button class="btn pri" id="ck-add">${ICON('plus')}添加</button></div>
    <div class="row" style="margin-top:8px;gap:8px;flex-wrap:wrap">
      <input id="ck-detail" class="grow" placeholder="详情说明（可选），如：背 50 个新词 + 复习旧词" style="min-width:200px">
      <label class="muted" style="font-size:12.5px">提醒</label><input id="ck-remind" type="time" title="每日提醒时间（可选，留空不提醒）">
    </div></div>`;
  html += `<div class="card"><h2>每日打卡 <span class="hint">${cksDone}/${cks.length} 今天已打 · 点「详情」看历史记录/改提醒，点「专注」边计时边打卡</span></h2>
    <div class="ck-hero">
      <div class="ck-ring" style="--pct:${ckPct}%"><div class="ck-ring-in">${ICON('whale')}<b>${cksDone}/${cks.length}</b><span>今日完成</span></div></div>
      <div class="ck-hero-tx"><span class="ck-kicker">${ICON('stamp')}今日打卡集章册</span>
        <b>${cks.length ? (cksDone >= cks.length ? '今天全部盖章完成啦！' : '今天还有 ' + (cks.length - cksDone) + ' 枚小星星等你盖') : '还没有打卡习惯'}</b>
        <p>每完成一天就盖一颗星，连续的小火苗会越长越旺；点「详情」能查看和补写每一天的打卡记录。</p></div>
    </div>`;
  html += cks.length ? cks.map(c => {
    const stamps = last7.map(d => {
      const done = !!(c.days && c.days[d.k]);
      return `<span class="ck-stamp${done ? ' done' : ''}${d.today ? ' today' : ''}" title="${esc(d.k)} ${done ? '已打卡' : '未打卡'}"><i>${done ? ICON('star') : ''}</i><small>${d.lb}</small></span>`;
    }).join('');
    return `<div class="item${c.done ? ' done' : ''}">
    <button class="chk${c.done ? ' on' : ''}" data-op="ck-mark" data-id="${esc(c.id)}" title="${c.done ? '今天已打卡（取消请到详情或找 AI）' : '打卡今天'}">${ICON('check')}</button>
    <div class="body"><div class="t">${esc(c.name)}</div>
      <div class="meta"><span class="tag${c.streak ? ' ok' : ''} ck-streak-tag">${ICON('crown')}连续 ${c.streak} 天</span><span>累计 ${c.total} 天</span>
        ${c.remindAt ? `<span class="tag">⏰ ${esc(c.remindAt)}</span>` : ''}
        ${c.done ? '<span class="tag ok">今天已打</span>' : '<span class="tag">今天待打卡</span>'}</div>
      ${c.detail ? `<div class="muted" style="font-size:12px;margin-top:3px">${esc(c.detail)}</div>` : ''}
      <div class="ck-stamps">${stamps}</div>
    </div><div class="ops" style="flex-wrap:wrap;justify-content:flex-end">
      <button class="btn sm" data-op="ck-detail" data-id="${esc(c.id)}" title="查看/编辑详情、提醒时间与历史打卡记录">详情</button>
      <button class="btn sm pri" data-op="ck-focus" data-id="${esc(c.id)}" title="以这个打卡习惯开始正计时专注（打卡模式），结束后可自动打卡">${ICON('focus')}专注</button>
      <button class="btn sm danger" data-op="ck-del" data-id="${esc(c.id)}">${ICON('trash')}删</button></div></div>`;
  }).join('')
    : emptyHtml('还没有打卡习惯，上面加一个', '从早睡、背单词或喝水开始');
  html += `</div>`;
  $('#view').innerHTML = html;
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
  $$('[data-op="ck-detail"]').forEach(b => b.onclick = () => openCheckinDetail(b.dataset.id));
  $$('[data-op="ck-focus"]').forEach(b => b.onclick = () => startCheckinFocus(b.dataset.id));
  $$('[data-op="ck-del"]').forEach(b => b.onclick = async () => {
    if (!confirm('删掉这个打卡习惯？历史打卡记录也会一起删。')) return;
    const r = await apply('checkin_delete', { id: b.dataset.id });
    if (r.ok) { toast(r.summary); await refresh(); }
  });
}

export { renderCheckin, openCheckinDetail };
