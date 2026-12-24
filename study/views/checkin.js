/* 视图 3：打卡与习惯。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import { S, ymd, WD, setFocusPlan } from '../state.js';
import { apply, applyQuiet, refresh } from '../api.js';
import { toast } from '../ui.js';
import { switchView } from '../router.js';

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

export { renderCheckin };
