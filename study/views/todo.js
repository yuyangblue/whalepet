/* 视图 2：任务与待办。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import { S, ymd, setFocusPlan, todoDateTime, sortTodosByTime } from '../state.js';
import { apply, applyQuiet, refresh } from '../api.js';
import { toast, modal, closeModal, formModal, itemRow } from '../ui.js';
import { switchView } from '../router.js';

let TODO_SORT = 'time-asc'; // 待办排序：time-asc / time-desc / default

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
    bindTodoOps();
  }

function bindTodoOps() {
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

export { renderTodo };
