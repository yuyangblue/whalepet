/* 鲸鱼娘 · 学习平台前端 v247（阶段 2）
 * 所有写入统一走 /api/study/apply -> DomainService.apply，与桌宠/外部 AI 同一份数据。
 */
(function () {
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g,
    c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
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
  let SUBJECT = '';     // 错题科目筛选

  async function api(method, path, body) {
    const r = await fetch(path, {
      method,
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
  async function refresh() {
    const r = await api('GET', '/api/study/state');
    if (r.ok && r.state) {
      S = r.state;
      if (!TOKEN && S.token) TOKEN = S.token;
      $('#sync').textContent = '已同步';
      render();
    } else {
      $('#sync').textContent = r.err || '连接失败';
      toast(r.err || '连不上桌宠的数据，请确认桌宠在运行');
      if (r.err && /token/.test(r.err)) askToken();
    }
  }
  let toastTimer;
  function toast(msg) {
    const el = $('#toast');
    el.textContent = msg; el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
  }
  function modal(html) {
    $('#modal-box').innerHTML = html;
    $('#modal').hidden = false;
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
      { k: '今日该复习', v: rp.dueCount, u: '条', c: 'b' },
      { k: '未完成待办', v: todos.length, u: '件', c: '' },
      { k: '今日打卡', v: cksDone + '/' + cks.length, u: '', c: 'g' },
      { k: '今日专注', v: focus.mins, u: '分钟', c: 'w' },
      { k: '今日到期错题', v: mkDue, u: '道', c: 'b' }
    ];
    $('#stats').innerHTML = cards.map(c =>
      `<div class="stat ${c.c}"><div class="k">${c.k}</div><div class="v">${c.v}<small>${c.u}</small></div></div>`).join('');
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
    if (!rp.due || !rp.due.length) html += `<div class="empty">今天没有到期的复习，先排点计划吧</div>`;
    else html += rp.due.map(r => itemRow(r, 'review')).join('');
    html += `</div>`;

    const modes = [['date', '按日期'], ['subject', '按科目']];
    html += `<div class="card"><h2>全部学习计划 <span class="hint">共 ${items.length} 条 · 已完成 ${rp.doneCount} 条</span></h2>
      <div class="plan-bar">
        <div class="chips plan-modes">${modes.map(([v, t]) =>
          `<span class="chip${REVIEW_MODE === v ? ' on' : ''}" data-mode="${v}">${t}</span>`).join('')}</div>
        <div class="row"><button class="btn pri sm" id="rp-add">＋ 添加任务</button><button class="btn sm" id="rp-ai">✦ AI 帮排期</button><button class="btn sm" id="rp-overdue" title="把所有逾期的未完成学习计划顺延到今天">逾期顺延到今天</button></div>
      </div>`;
    if (!items.length) html += `<div class="empty">还没有学习计划，点「＋ 添加任务」排一条</div>`;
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
            <div class="row"><button class="btn sm" type="button" id="dp-prev">‹</button><b id="dp-title"></b><button class="btn sm" type="button" id="dp-next">›</button></div>
            <button class="btn sm" type="button" id="dp-today">今天</button>
          </div>
          <div class="cal dpick-grid" id="dp-grid"></div>
        </div>
      </div>
      <div class="field"><label>提醒时间（可选）</label><input id="f_at" type="time" value="${r && r.at ? esc(String(r.at).slice(11, 16)) : ''}" style="width:150px"></div>
      <div class="field"><label>优先级</label><select id="f_priority">
        <option value="0">普通</option><option value="1">重要</option><option value="2">紧急</option></select></div>
      <div class="field"><label>备注</label><textarea id="f_note" placeholder="要复习什么、做哪几道题…">${esc(r ? r.note : '')}</textarea></div>
      <div class="foot"><button class="btn" id="m_cancel">取消</button><button class="btn pri" id="m_ok">保存</button></div>`);
    $('#f_priority').value = String(r ? (r.priority || 0) : 0);
    const picker = bindDatePicker(initDate);
    $('#m_cancel').onclick = closeModal;
    $('#m_ok').onclick = async () => {
      const subject = $('#f_subject').value.trim(), chapter = $('#f_chapter').value.trim();
      if (!subject && !chapter) { toast('科目或章节至少填一个'); return; }
      const d = { subject, chapter, date: picker.get(), at: $('#f_at').value || '',
        priority: Number($('#f_priority').value || 0), note: $('#f_note').value.trim() };
      const res = r ? await apply('review_update', Object.assign({ id: r.id }, d)) : await apply('review_add', d);
      if (res && res.ok) { closeModal(); toast(res.summary || '已保存'); await refresh(); }
      else if (res) toast(res.err || res.summary || '保存失败');
    };
  }
  function aiReviewForm() {
    const today = (S.now && S.now.date) || ymd(new Date());
    modal(`<h3>✦ AI 帮排学习计划</h3>
      <p class="muted">把你想复习的科目/章节交给桌宠或外部 AI（Cursor、GPT、豆包等），让它生成下面的 JSON 再粘贴进来；也可以直接填一条。</p>
      <div class="field"><label>排期 JSON（数组）</label>
        <textarea id="ai-items" style="min-height:120px" placeholder='[{"subject":"高数","chapter":"第三章 积分","date":"${today}"}]'></textarea></div>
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
    const open = all.filter(t => !t.done), done = all.filter(t => t.done);
    const today = (S.now && S.now.date) || ymd(new Date());
    const overdue = open.filter(t => (t.date && t.date < today) || (t.at && t.at.slice(0, 10) < today));
    let html = `<div class="card"><h2>新增待办</h2>
      <div class="row"><input id="td-text" class="grow" placeholder="要做的事…"><input id="td-date" type="date" style="width:150px"><button class="btn pri" id="td-add">添加</button></div></div>`;
    html += `<div class="card"><h2>待完成 <span class="hint">${open.length} 件${overdue.length ? ' · ' + overdue.length + ' 件逾期' : ''}</span></h2>`;
    html += open.length ? open.map(t => itemRow(t, 'todo')).join('') : `<div class="empty">暂无待办</div>`;
    html += `</div>`;
    html += `<div class="card"><h2>已完成 <span class="hint">${done.length} 件</span></h2>`;
    html += done.length ? done.map(t => itemRow(t, 'todo')).join('') : `<div class="empty">还没有完成的</div>`;
    html += `</div>`;
    $('#view').innerHTML = html;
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
    let html = `<div class="card"><h2>新增打卡习惯</h2>
      <div class="row"><input id="ck-name" class="grow" placeholder="如 每天背单词"><button class="btn pri" id="ck-add">添加</button></div></div>`;
    html += `<div class="card"><h2>每日打卡 <span class="hint">${cks.filter(c => c.done).length}/${cks.length} 今天已打</span></h2>`;
    html += cks.length ? cks.map(c => `<div class="item${c.done ? ' done' : ''}">
      <button class="chk${c.done ? ' on' : ''}" data-op="ck-mark" data-id="${esc(c.id)}">✓</button>
      <div class="body"><div class="t">${esc(c.name)}</div>
        <div class="meta"><span class="tag${c.streak ? ' ok' : ''}">连续 ${c.streak} 天</span><span>累计 ${c.total} 天</span><span>始于 ${esc(c.since)}</span></div>
      </div><div class="ops"><button class="btn sm danger" data-op="ck-del" data-id="${esc(c.id)}">删</button></div></div>`).join('')
      : `<div class="empty">还没有打卡习惯，上面加一个</div>`;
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
    $$('[data-op="ck-del"]').forEach(b => b.onclick = async () => {
      if (!confirm('删掉这个打卡习惯？历史打卡记录也会一起删。')) return;
      const r = await apply('checkin_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
  }

  // ---------- 视图 4：错题本 ----------
  function renderMistake() {
    const all = S.mistakes || [];
    const subjects = Array.from(new Set(all.map(m => m.subject))).sort();
    const list = SUBJECT ? all.filter(m => m.subject === SUBJECT) : all;
    let html = `<div class="card"><h2>记一道错题</h2>
      <div class="row"><input id="mk-subject" style="width:130px" placeholder="科目"><input id="mk-text" class="grow" placeholder="题目/错在哪"><button class="btn pri" id="mk-add">记下</button></div>
      <div class="row" style="margin-top:8px"><input id="mk-why" class="grow" placeholder="原因 / 正确思路（可选）"></div></div>`;
    html += `<div class="card"><h2>错题列表 <span class="hint">${all.filter(m => !m.archived).length} 道在复习 · ${all.filter(m => m.archived).length} 道已记住</span></h2>
      <div class="chips"><span class="chip${!SUBJECT ? ' on' : ''}" data-sub="">全部</span>${subjects.map(s =>
        `<span class="chip${SUBJECT === s ? ' on' : ''}" data-sub="${esc(s)}">${esc(s)}</span>`).join('')}</div>`;
    html += list.length ? list.map(m => `<div class="item${m.archived ? ' done' : ''}">
      <div class="body"><div class="t">${esc(m.text)}</div>
        ${m.why ? `<div class="muted" style="margin-top:3px">${esc(m.why)}</div>` : ''}
        <div class="meta"><span class="tag">${esc(m.subject)}</span>
          ${m.archived ? '<span class="tag ok">已记住</span>' : `<span class="tag${m.due ? ' warn' : ''}">${m.due ? '今天该过' : (m.next ? m.next + ' 再过' : '待排')}</span>`}
          <span>第 ${m.stage} 档 · 过了 ${m.hits} 次</span></div>
      </div><div class="ops">
        ${m.archived ? '' : `<button class="btn sm" data-op="mk-review" data-id="${esc(m.id)}">过一遍</button>`}
        <button class="btn sm danger" data-op="mk-del" data-id="${esc(m.id)}">删</button></div></div>`).join('')
      : `<div class="empty">还没有错题</div>`;
    html += `</div>`;
    $('#view').innerHTML = html;
    $('#mk-add').onclick = async () => {
      const subject = $('#mk-subject').value.trim(), text = $('#mk-text').value.trim(), why = $('#mk-why').value.trim();
      if (!text) { toast('先写清是哪道题'); return; }
      const r = await apply('mistake_add', { subject, text, why });
      if (r.ok) { $('#mk-text').value = ''; $('#mk-why').value = ''; toast(r.summary); await refresh(); }
    };
    $$('.chip[data-sub]').forEach(c => c.onclick = () => { SUBJECT = c.dataset.sub; renderMistake(); });
    $$('[data-op="mk-review"]').forEach(b => b.onclick = async () => {
      const r = await apply('mistake_review', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
    $$('[data-op="mk-del"]').forEach(b => b.onclick = async () => {
      if (!confirm('删掉这道错题？')) return;
      const r = await apply('mistake_delete', { id: b.dataset.id });
      if (r.ok) { toast(r.summary); await refresh(); }
    });
  }

  // ---------- 视图 5：专注与统计 ----------
  function renderFocus() {
    const ft = S.focusToday || { mins: 0, rounds: 0, week: 0 };
    const rounds = S.focusRounds || [];
    const wk = S.weekRounds || [];
    const days = {};
    wk.forEach(r => { days[r.d] = (days[r.d] || 0) + (r.min || 0); });
    const today = (S.now && S.now.date) || ymd(new Date());
    const bars = [];
    for (let i = 6; i >= 0; i--) {
      const d = new Date(today + 'T00:00:00'); d.setDate(d.getDate() - i);
      const k = ymd(d), m = days[k] || 0;
      bars.push({ k, lb: WD[(d.getDay() + 6) % 7], m, today: k === today });
    }
    const max = Math.max(30, ...bars.map(b => b.m));
    let html = `<div class="card"><h2>开始一轮专注</h2>
      <div class="row"><input id="fc-task" class="grow" placeholder="这次专注做什么（可留空）">
        <select id="fc-min" style="width:110px"><option value="25">25 分钟</option><option value="45">45 分钟</option><option value="60">60 分钟</option><option value="15">15 分钟</option></select>
        <button class="btn pri" id="fc-start">开始</button></div>
      <div class="muted" style="margin-top:8px">${S.focus && S.focus.status === 'running' ? '● 桌宠里正有一轮专注在走，结束后记在下面' : '计时在桌宠上进行，这里看得见结果'}</div></div>`;
    html += `<div class="card"><h2>近 7 天专注 <span class="hint">今日 ${ft.mins} 分钟 · 本周 ${ft.week} 分钟</span></h2>
      <div class="wk">${bars.map(b => `<div class="col"><div class="b" style="height:${Math.round(b.m / max * 100)}%;${b.today ? 'background:var(--ok)' : ''}" title="${b.k} ${b.m} 分钟"></div><div class="lb">${b.lb} ${b.m || ''}</div></div>`).join('')}</div></div>`;
    html += `<div class="card"><h2>今天的专注轮次 <span class="hint">${rounds.length} 轮</span></h2>`;
    html += rounds.length ? rounds.map(r => `<div class="item"><div class="body">
      <div class="t">${esc(r.todo || '自由专注')}</div><div class="meta"><span class="tag">${r.min} 分钟</span>${r.recall ? `<span>${esc(r.recall)}</span>` : ''}</div>
      </div></div>`).join('') : `<div class="empty">今天还没开始专注</div>`;
    html += `</div>`;
    $('#view').innerHTML = html;
    $('#fc-start').onclick = async () => {
      const task = $('#fc-task').value.trim(), minutes = Number($('#fc-min').value);
      const r = await apply('focus_start', { free: !task, text: task, minutes });
      if (r.ok) { toast('专注开始了，在桌宠上计时'); $('#fc-task').value = ''; await refresh(); }
    };
  }

  // ---------- 视图 6：课表与目标 ----------
  function renderPlan() {
    const courses = S.courses || [], goals = S.goals || [], dues = S.dues || [];
    let html = `<div class="card"><h2>加课程 / 倒数日</h2>
      <div class="row"><input id="co-name" style="width:150px" placeholder="课程名"><select id="co-day" style="width:90px">${WD.map((w, i) => `<option value="${i + 1}">周${w}</option>`).join('')}</select>
      <input id="co-start" type="time" style="width:110px"><input id="co-place" style="width:130px" placeholder="地点"><button class="btn pri" id="co-add">加课</button></div>
      <div class="row" style="margin-top:8px"><input id="du-name" style="width:180px" placeholder="倒数日事件"><input id="du-date" type="date" style="width:150px"><button class="btn" id="du-add">加倒数日</button></div></div>`;
    html += `<div class="card"><h2>本周课表 <span class="hint">${courses.length} 门</span></h2>`;
    html += courses.length ? WD.map((w, i) => {
      const cs = courses.filter(c => Number(c.day) === i + 1);
      if (!cs.length) return '';
      return `<div class="row" style="margin-top:6px"><span class="tag" style="width:38px;text-align:center">周${w}</span><div class="grow">${cs.map(c =>
        `<div class="item" style="margin-bottom:5px"><div class="body"><div class="t">${esc(c.name)}</div>
          <div class="meta"><span>${esc(c.start || '')}${c.end ? '–' + esc(c.end) : ''}</span>${c.place ? `<span>${esc(c.place)}</span>` : ''}</div></div>
          <div class="ops"><button class="btn sm danger" data-op="co-del" data-id="${esc(c.id)}">删</button></div></div>`).join('')}</div></div>`;
    }).join('') : `<div class="empty">课表是空的</div>`;
    html += `</div>`;
    html += `<div class="card"><h2>目标 <span class="hint">${goals.length} 个</span></h2>`;
    html += `<div class="row" style="margin-bottom:10px"><input id="go-title" class="grow" placeholder="新目标…"><button class="btn pri" id="go-add">加目标</button></div>`;
    html += goals.length ? goals.map(g => `<div class="item${g.status === 'done' ? ' done' : ''}"><div class="body">
      <div class="t">${esc(g.title)}${g.status === 'done' ? ' <span class="tag ok">已完成</span>' : (g.status === 'paused' ? ' <span class="tag warn">搁置</span>' : '')}</div>
      ${g.steps && g.steps.length ? `<div class="meta">步骤 ${g.doneSteps}/${g.totalSteps}</div><div class="bar"><i style="width:${Math.round(g.doneSteps / g.totalSteps * 100)}%"></i></div>
        <div class="meta" style="margin-top:5px">${g.steps.map(s => `<span>${s.done ? '✓' : '·'} ${esc(s.text)}</span>`).join('　')}</div>` : ''}
      </div><div class="ops"><button class="btn sm" data-op="go-step" data-id="${esc(g.id)}">+ 步骤</button>
        <button class="btn sm" data-op="go-done" data-id="${esc(g.id)}" data-done="${g.status === 'done' ? 0 : 1}">${g.status === 'done' ? '重开' : '完成'}</button>
        <button class="btn sm danger" data-op="go-del" data-id="${esc(g.id)}">删</button></div></div>`).join('')
      : `<div class="empty">还没有目标</div>`;
    html += `</div>`;
    html += `<div class="card"><h2>倒数日</h2>`;
    html += dues.length ? dues.map(d => `<div class="item"><div class="body"><div class="t">${esc(d.name)}</div>
      <div class="meta"><span>${esc(d.date)}</span><span class="tag${d.diff >= 0 && d.diff <= 7 ? ' warn' : ''}">${d.diff >= 0 ? '还有 ' + d.diff + ' 天' : '已过 ' + (-d.diff) + ' 天'}</span></div></div>
      <div class="ops"><button class="btn sm danger" data-op="du-del" data-id="${esc(d.id)}">删</button></div></div>`).join('')
      : `<div class="empty">没有倒数日</div>`;
    html += `</div>`;
    $('#view').innerHTML = html;
    $('#co-add').onclick = async () => {
      const name = $('#co-name').value.trim(), day = Number($('#co-day').value),
        start = $('#co-start').value, place = $('#co-place').value.trim();
      if (!name || !start) { toast('课程名和时间要填'); return; }
      const r = await apply('course_add', { name, day, start, place });
      if (r.ok) { $('#co-name').value = ''; $('#co-place').value = ''; toast(r.summary); await refresh(); }
    };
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
    let html = `<div class="card"><h2>让 AI 帮你管学习计划</h2>
      <p class="muted">学习平台和桌宠共用同一份数据。除了在桌宠里直接让模型排期，也可以让别的 AI（Cursor、Claude、GPT、豆包等）通过本机接口改计划。</p>
      <div class="field" style="margin-top:12px"><label>MCP 地址（支持 MCP 的客户端直接挂这个）</label><div class="code">${esc(base)}/mcp</div></div>
      <div class="field"><label>本机 token（请求头 X-Study-Token，重置后旧的立即失效）</label><div class="code">${esc(TOKEN)}</div></div>
      <div class="row" style="margin-top:8px"><button class="btn" id="ai-export">导出计划 JSON</button><button class="btn" id="ai-import">粘贴导入计划</button><button class="btn" id="ai-skill">查看 AI 接入说明</button></div></div>`;
    html += `<div class="card"><h2>接口速查</h2><div class="code">GET  ${esc(base)}/api/study/state     读取全部学习数据
GET  ${esc(base)}/api/study/review    只读学习计划
GET  ${esc(base)}/api/study/todos     只读待办（含今天/逾期）
GET  ${esc(base)}/api/study/checkins  只读打卡
GET  ${esc(base)}/api/study/mistakes  只读错题本
GET  ${esc(base)}/api/study/courses   只读课表
GET  ${esc(base)}/api/study/goals     只读目标
POST ${esc(base)}/api/study/apply     统一写入（带 op_id 幂等）
GET  ${esc(base)}/api/study/export    导出学习计划与待办
POST ${esc(base)}/api/study/import    一键导入计划 JSON
POST ${esc(base)}/mcp                 MCP（tools/list、tools/call）</div>
      <p class="muted" style="margin-top:10px">只监听 127.0.0.1，不联网；token 在桌宠「更多设置 → 学习平台接口」里可重置。</p></div>`;
    $('#view').innerHTML = html;
    $('#ai-skill').onclick = async () => {
      const r = await fetch('/study_skill.md?v=2');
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
      return `<div class="item${r.done ? ' done' : ''}">
        <button class="chk${r.done ? ' on' : ''}" data-op="rp-done" data-id="${esc(r.id)}" data-done="${r.done ? 0 : 1}">✓</button>
        <div class="body"><div class="t">${esc([r.subject, r.chapter].filter(Boolean).join(' · ') || '复习')}</div>
          <div class="meta">${r.date ? `<span class="tag${due ? ' warn' : ''}">${esc(r.date)}</span>` : ''}
            ${r.at ? `<span class="tag">提醒 ${esc(String(r.at).replace('T', ' '))}</span>` : ''}
            ${r.priority ? `<span class="tag ${r.priority === 2 ? 'danger' : 'warn'}">${r.priority === 2 ? '紧急' : '重要'}</span>` : ''}
            ${r.note ? `<span>${esc(r.note)}</span>` : ''}</div></div>
        <div class="ops"><button class="btn sm" data-op="rp-edit" data-id="${esc(r.id)}">改</button>
          <button class="btn sm danger" data-op="rp-del" data-id="${esc(r.id)}">删</button></div></div>`;
    }
    const today = (S.now && S.now.date) || ymd(new Date());
    const overdue = !r.done && ((r.date && r.date < today) || (r.at && r.at.slice(0, 10) < today));
    return `<div class="item${r.done ? ' done' : ''}">
      <button class="chk${r.done ? ' on' : ''}" data-op="td-done" data-id="${esc(r.id)}">✓</button>
      <div class="body"><div class="t">${esc(r.text)}</div>
        <div class="meta">${r.date ? `<span class="tag${overdue ? ' danger' : ''}">${esc(r.date)}</span>` : ''}
          ${r.at ? `<span>${esc(r.at)}</span>` : ''}
          ${r.entryTotal ? `<span>子项 ${r.entryDone}/${r.entryTotal}</span>` : ''}</div></div>
      <div class="ops"><button class="btn sm" data-op="td-entry" data-id="${esc(r.id)}">+子项</button>
        <button class="btn sm danger" data-op="td-del" data-id="${esc(r.id)}">删</button></div></div>`;
  }
  function bindItemOps(scope) {
    $$('[data-op^="rp-"]').forEach(b => b.onclick = async () => {
      const op = b.dataset.op, id = b.dataset.id, r = byDateFlat(id);
      if (op === 'rp-done') { const x = await apply('review_done', { id, done: b.dataset.done === '1' }); if (x.ok) { toast(x.summary); await refresh(); } }
      else if (op === 'rp-edit') reviewForm(r);
      else if (op === 'rp-del') { if (confirm('删掉这条学习计划？')) { const x = await apply('review_delete', { id }); if (x.ok) { toast(x.summary); await refresh(); } } }
    });
    $$('[data-op^="td-"]').forEach(b => b.onclick = async () => {
      const op = b.dataset.op, id = b.dataset.id;
      if (op === 'td-done') { const x = await apply('todo_done', { id }); if (x.ok) { toast(x.summary); await refresh(); } }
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
    (S.checkinTasks || []).forEach(c => { if (c.days && c.days[day]) b.checkin.push(c); });
    (S.mistakes || []).forEach(m => { if (!m.archived && m.next === day) b.mistake.push(m); });
    (S.courses || []).forEach(c => { if (Number(c.day) === dow) b.course.push(c); });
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
      <h2>日历总览 <span class="hint">点某天看当天安排，点「＋ 添加任务」或双击日期都能给那天加任务</span></h2>
      <div class="cal-head">
        <div class="row"><button class="btn sm" id="cb-prev">‹</button><b id="cb-title"></b><button class="btn sm" id="cb-next">›</button></div>
        <div class="row"><button class="btn sm" id="cb-today">回到今天</button></div>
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
          <div class="cb-dots">${dots}</div>${n ? `<span class="cb-n">${n}</span>` : ''}</div>`;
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
      <div class="row"><span class="tag">${n} 项</span><button class="btn pri sm" id="cb-add">＋ 添加任务</button></div></div>`;
    const secs = [];
    if (b.review.length) secs.push(['学习计划', 'b', b.review.map(r =>
      `<div class="dp-row"><div class="t${r.done ? ' done' : ''}">${esc([r.subject, r.chapter].filter(Boolean).join(' · ') || '复习')}</div>
       <div class="meta">${r.done ? '<span class="tag ok">已完成</span>' : ''}
         ${r.at ? `<span class="tag">提醒 ${esc(String(r.at).replace('T', ' '))}</span>` : ''}
         ${r.priority === 2 ? '<span class="tag danger">紧急</span>' : (r.priority === 1 ? '<span class="tag warn">重要</span>' : '')}
         ${r.note ? `<span>${esc(r.note)}</span>` : ''}</div></div>`).join('')]);
    if (b.todo.length) secs.push(['待办', 'v', b.todo.map(t =>
      `<div class="dp-row"><div class="t${t.done ? ' done' : ''}">${esc(t.text)}</div>
       <div class="meta">${t.done ? '<span class="tag ok">已完成</span>' : ''}
         ${t.entryTotal ? `<span>子项 ${t.entryDone}/${t.entryTotal}</span>` : ''}</div></div>`).join('')]);
    if (b.course.length) secs.push(['课程（每周此日）', 'c', b.course.map(c =>
      `<div class="dp-row"><div class="t">${esc(c.name)}</div>
       <div class="meta"><span class="tag">${esc(c.start || '')}${c.end ? '–' + esc(c.end) : ''}</span>${c.place ? `<span>${esc(c.place)}</span>` : ''}</div></div>`).join('')]);
    if (b.mistake.length) secs.push(['错题复习', 'w', b.mistake.map(m =>
      `<div class="dp-row"><div class="t">${esc(m.text)}</div>
       <div class="meta"><span class="tag">${esc(m.subject)}</span><span>第 ${m.stage} 档 · 过了 ${m.hits} 次</span></div></div>`).join('')]);
    if (b.checkin.length) secs.push(['当日打卡', 'g', b.checkin.map(c =>
      `<div class="dp-row"><div class="t">✓ ${esc(c.name)}</div><div class="meta"><span class="tag ok">已打卡</span></div></div>`).join('')]);
    if (b.focus.length) secs.push(['专注', 'w', b.focus.map(r =>
      `<div class="dp-row"><div class="t">${esc(r.todo || '自由专注')}</div>
       <div class="meta"><span class="tag">${r.min} 分钟</span></div></div>`).join('')]);
    if (b.due.length) secs.push(['倒数日', 'r', b.due.map(x =>
      `<div class="dp-row"><div class="t">${esc(x.name)}</div>
       <div class="meta"><span class="tag${x.diff >= 0 && x.diff <= 7 ? ' warn' : ''}">${x.diff >= 0 ? '还有 ' + x.diff + ' 天' : '已过 ' + (-x.diff) + ' 天'}</span></div></div>`).join('')]);
    if (b.log.length) secs.push(['当日记录', 'b', b.log.map(l =>
      `<div class="dp-row"><div class="t">${esc(typeof l === 'string' ? l : (l.text || l.title || JSON.stringify(l)))}</div></div>`).join('')]);
    if (!secs.length) html += `<div class="empty">这一天还没有安排</div>`;
    else html += secs.map(s => `<div class="dp-sec"><h4 class="${s[1]}">${s[0]}</h4>${s[2]}</div>`).join('');
    $('#cb-day').innerHTML = html;
    const addBtn = $('#cb-add');
    if (addBtn) addBtn.onclick = () => reviewForm(null, day);
  }

  // ---------- 路由 ----------
  const TITLES = {
    review: ['学习计划', '按日期或科目查看，同日期按重要程度排序，可让 AI 帮排'],
    calendar: ['日历总览', '查看每天安排，并可给某一天添加学习任务'],
    todo: ['任务与待办', '和桌宠、模型共用同一份待办'],
    checkin: ['打卡与习惯', '连续天数与完成率，和桌宠同步'],
    mistake: ['错题本', '按间隔重复推进，到期提醒'],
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
    renderStats();
    (RENDER[VIEW] || renderReview)();
  }

  $$('#nav .nav-i').forEach(b => b.onclick = () => {
    $$('#nav .nav-i').forEach(x => x.classList.remove('on'));
    b.classList.add('on'); VIEW = b.dataset.v; render();
  });
  $('#refresh-btn').onclick = refresh;
  // 主题：auto（默认，跟随系统）/ dark / light，三态循环
  let THEME_MODE = 'auto';
  try { THEME_MODE = localStorage.getItem('study-theme') || 'auto'; } catch (e) {}
  const darkMQ = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
  function applyTheme() {
    const dark = THEME_MODE === 'dark' || (THEME_MODE === 'auto' && !!(darkMQ && darkMQ.matches));
    document.documentElement.setAttribute('data-theme', dark ? 'dark' : 'light');
    const btn = $('#theme-btn');
    if (btn) {
      btn.textContent = THEME_MODE === 'auto' ? '◐ 跟随系统' : (dark ? '◐ 暗色' : '☀ 浅色');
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
  setInterval(() => { if (!document.hidden) refresh(); }, 30000);
})();
