/* 鲸鱼娘 · 星海手账 —— 弹窗、Toast、表单与通用列表行 UI。 */
import { $, $$, esc, ICON, emptyHtml } from './dom.js';
import { S, ymd, setToken, planLabel, todoDateTime } from './state.js';
import { refresh } from './api.js';
import { collectHistory } from './history_data.js';

export function askToken() {
  modal(`<h3>需要本机 token</h3>
    <p class="muted">正常情况下入口会自动带上。若你是用浏览器直接打开，请到桌宠「更多设置 → 学习平台接口」复制 token 填在下面。</p>
    <div class="field" style="margin-top:10px"><label>本机 token</label><input id="tk-in" type="text" placeholder="粘贴 token"></div>
    <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">确定</button></div>`);
  $('#m_cancel').onclick = closeModal;
  $('#m_ok').onclick = () => {
    const v = ($('#tk-in').value || '').trim();
    if (!v) { toast('请填 token'); return; }
    setToken(v);
    closeModal();
    refresh();
  };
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
      { k: '今日该复习', v: rp.dueCount, u: '条', c: 'sky', i: 'book', go: 'review' },
      { k: '未完成待办', v: todos.length, u: '件', c: 'cream', i: 'todo', go: 'todo' },
      { k: '今日打卡', v: cksDone + '/' + cks.length, u: '', c: 'mint', i: 'stamp', go: 'checkin' },
      { k: '今日专注', v: focus.mins, u: '分钟', c: 'coral', i: 'focus', go: 'focus' },
      { k: '今日到期错题/疑惑', v: mkDue, u: '道', c: 'lilac', i: 'starfish', go: 'mistake' }
    ];
    $('#stats').innerHTML = cards.map((c, idx) =>
      `<div class="stat ${c.c}" style="--i:${idx}" data-go="${c.go}" role="button" tabindex="0" title="点击查看${esc(c.k)}" aria-label="点击查看${esc(c.k)}"><span class="stat-ico">${ICON(c.i)}</span><div class="k">${c.k}</div><div class="v">${c.v}${c.u ? `<small>${c.u}</small>` : ''}</div></div>`).join('');
    let hsTotal = 0;
    try { hsTotal = collectHistory(S, { includeToday: true }).totalItems || 0; } catch (e) { hsTotal = 0; }
    const badges = {
      review: rp.dueCount || '', todo: todos.length || '', checkin: cksDone + '/' + cks.length,
      history: hsTotal || '',
      mistake: mkDue || '', focus: focus.mins ? focus.mins + '′' : '', plan: ''
    };
    Object.keys(badges).forEach(k => { const e = $('#nav-' + k); if (e) e.textContent = badges[k]; });
  }

// 待办 / 学习计划通用列表条渲染（交互绑定在各自视图模块）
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

export { toast, modal, closeModal, formModal, renderStats, itemRow };
