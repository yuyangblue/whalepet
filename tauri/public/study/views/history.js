/* 视图：时光手账（往期完成的打卡与学习计划的回顾集章册）。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import { S, WD, planLabel, fmtDur } from '../state.js';
import { collectHistory } from '../history_data.js';
import { openPlanDetail } from './plan.js?v=20';
import { openCheckinDetail } from './checkin.js?v=20';

let H_MODE = 'all';        // all | plan | ck
let H_MONTH = 'all';       // all | YYYY-MM
let H_Q = '';              // 搜索关键词
let H_INC_TODAY = false;   // 是否把今天完成的也收进来
let H_LIMIT = 14;          // 默认展示最近 14 个有记录的日期组

const TAPE_COLORS = ['var(--coral)', 'var(--cream)', 'var(--mint)', 'var(--lilac)', 'var(--sky)'];

function monthLabel(m) {
  if (m === 'all') return '全部月份';
  const [y, mo] = m.split('-');
  return y + '.' + mo;
}

function dowText(day) {
  const d = new Date(day + 'T00:00:00');
  return isNaN(d.getTime()) ? '' : '周' + WD[(d.getDay() + 6) % 7];
}

function fmtHm12(hm) {
  return hm || '';
}

function filterDays(data) {
  const q = H_Q.trim().toLowerCase();
  const out = [];
  data.days.forEach(g => {
    if (H_MONTH !== 'all' && !g.day.startsWith(H_MONTH)) return;
    let plans = g.plans.slice();
    let cks = g.cks.slice();
    if (H_MODE === 'plan') cks = [];
    if (H_MODE === 'ck') plans = [];
    if (q) {
      plans = plans.filter(it => {
        const p = it.plan || {};
        return [p.subject, p.chapter, p.note, it.origDate, it.day].some(s => String(s || '').toLowerCase().includes(q));
      });
      cks = cks.filter(it => {
        const c = it.ck || {};
        return [c.name, it.text, it.day].some(s => String(s || '').toLowerCase().includes(q));
      });
    }
    if (plans.length || cks.length) out.push({ day: g.day, plans, cks, count: plans.length + cks.length });
  });
  return out;
}

function ckNoteHtml(it) {
  const c = it.ck || {};
  const dur = it.focusSec > 0 ? `<span class="tag hs-tag-focus">${ICON('focus')}专注 ${esc(fmtDur(it.focusSec))}</span>` : '';
  return `<div class="hs-ck-note" data-hs-ck="${esc(c.id)}" title="点开查看/修改这天的打卡详情">
    <div class="hs-ck-left">
      <span class="hs-seal">已盖章</span>
    </div>
    <div class="hs-ck-body">
      <div class="hs-ck-top">
        <b class="hs-ck-name">${ICON('stamp')}${esc(c.name || '')}</b>
        ${dur}
        ${it.text ? '' : '<span class="hs-ck-hint">未写详情 · 点我可补写</span>'}
      </div>
      ${it.text ? `<div class="hs-note-text">${esc(it.text)}</div>` : ''}
    </div>
    <span class="hs-arrow">${ICON('chev-right')}</span>
  </div>`;
}

function planNoteHtml(it, idx) {
  const p = it.plan || {};
  const stagesTxt = it.stageTotal ? `小阶段 ${it.stageDone}/${it.stageTotal}` : '';
  const focusTxt = it.focusSec > 0 ? `专注 ${esc(fmtDur(it.focusSec))}` : '';
  const whenTxt = it.day === it.origDate
    ? (it.doneHm ? `完成于 ${it.doneHm}` : '当天完成')
    : (it.doneHm ? `完成于 ${it.day.slice(5)} ${it.doneHm}` : `完成于 ${it.day.slice(5)}`);
  const bars = ['var(--sky)', 'var(--mint)', 'var(--lilac)', 'var(--coral)', 'var(--cream)'];
  const bar = bars[idx % bars.length];
  return `<div class="hs-plan-note" data-hs-plan="${esc(p.id)}" style="--hs-bar:${bar}" title="点开看小阶段、专注记录与成果">
    <span class="tape hs-mini-tape" style="--tape-color:${bar}"></span>
    <div class="hs-plan-top">
      <b class="hs-plan-name">${esc(planLabel(p))}</b>
      ${stagesTxt ? `<span class="tag ok">${esc(stagesTxt)}</span>` : ''}
    </div>
    <div class="hs-meta">
      <span class="tag">${it.origDate ? '原定 ' + esc(it.origDate) : '未排期'}</span>
      <span class="tag">${esc(whenTxt)}</span>
      ${it.isLate ? '<span class="tag warn">补做完成</span>' : (it.isEarly ? '<span class="tag ok">提前完成</span>' : '')}
      ${p.priority === 2 ? '<span class="tag danger">紧急</span>' : (p.priority === 1 ? '<span class="tag warn">重要</span>' : '')}
      ${focusTxt ? `<span class="tag hs-tag-focus">${ICON('focus')}${focusTxt}</span>` : ''}
    </div>
    ${p.note ? `<div class="hs-note-sub">${esc(p.note)}</div>` : ''}
  </div>`;
}

function renderListInto(el, data) {
  const filtered = filterDays(data);
  const shown = filtered.slice(0, H_LIMIT);
  const rest = filtered.length - shown.length;
  let html = '';
  if (!shown.length) {
    if (!data.totalItems && H_MODE === 'all' && H_MONTH === 'all' && !H_Q.trim() && !H_INC_TODAY) {
      html = `<div class="card hs-empty-card">${emptyHtml('这本时光手账还没盖下第一枚章呢', '完成今天的打卡或学习计划后，过去的完成记录就会收进这里')}</div>`;
    } else {
      html = `<div class="card hs-empty-card">${emptyHtml('这一页暂时没有匹配的记录', '换个筛选条件，或者清空筛选看看全部手账')}</div>
        <div class="row hs-reset-row"><button class="btn sm" id="hs-reset">清空筛选条件</button></div>`;
    }
  } else {
    html = shown.map((g, gi) => {
      const color = TAPE_COLORS[gi % TAPE_COLORS.length];
      const [, mo, dd] = g.day.split('-');
      const shortDay = `${Number(mo)}月${Number(dd)}日`;
      const isToday = g.day === data.today;
      return `<section class="hs-day" style="--tape-color:${color}">
        <span class="tape hs-day-tape"></span>
        <aside class="hs-ticket">
          <div class="hs-ticket-year">${esc(g.day.slice(0, 4))} 年</div>
          <div class="hs-ticket-md">${esc(shortDay)}</div>
          <div class="hs-ticket-wd">${esc(dowText(g.day))}</div>
          ${isToday ? '<span class="tag ok hs-today-tag">今天</span>' : ''}
          <div class="hs-ticket-count"><b>${g.count}</b><span>项完成</span></div>
          <div class="hs-ticket-stamp">${ICON('stamp')}</div>
        </aside>
        <div class="hs-day-body">
          ${g.cks.length ? `<div class="hs-sec">
            <div class="hs-sec-h"><span class="hs-sec-ico ck">${ICON('stamp')}</span><b>打卡集章</b><em>${g.cks.length} 项</em><i class="hs-sec-line"></i></div>
            <div class="hs-ck-list">${g.cks.map(ckNoteHtml).join('')}</div>
          </div>` : ''}
          ${g.plans.length ? `<div class="hs-sec">
            <div class="hs-sec-h"><span class="hs-sec-ico plan">${ICON('book')}</span><b>完成的计划</b><em>${g.plans.length} 项</em><i class="hs-sec-line"></i></div>
            <div class="hs-plan-list">${g.plans.map((it, i) => planNoteHtml(it, i)).join('')}</div>
          </div>` : ''}
        </div>
      </section>`;
    }).join('');
    if (rest > 0) {
      html += `<div class="hs-more-wrap"><button class="btn hs-more-btn" id="hs-more">${ICON('book')}加载更早的手账页（还有 ${rest} 天记录）</button></div>`;
    } else {
      html += `<div class="hs-end-note">— 已经翻到头啦，后面都是崭新的日子 —</div>`;
    }
  }
  el.innerHTML = html;
  const rs = $('#hs-reset');
  if (rs) rs.onclick = () => {
    H_MODE = 'all'; H_MONTH = 'all'; H_Q = ''; H_LIMIT = 14;
    const qIn = $('#hs-q'); if (qIn) qIn.value = '';
    renderHistory();
  };
  const more = $('#hs-more');
  if (more) more.onclick = () => {
    H_LIMIT += 14;
    renderListInto(el, collectHistory(S, { includeToday: H_INC_TODAY }));
  };
}

function renderHistory() {
  const data = collectHistory(S, { includeToday: H_INC_TODAY });
  // 防止月份候选里没有已选月份时卡在空白筛选
  if (H_MONTH !== 'all' && !data.months.includes(H_MONTH)) H_MONTH = 'all';

  const mBtn = (v, label, i, ico) => `<button class="chip hs-mode-chip${H_MODE === v ? ' on' : ''}" data-hs-mode="${v}">${ico ? ICON(ico) : ''}${label}</button>`;
  const monthBtns = ['all'].concat(data.months).map(m =>
    `<button class="hs-month-pill${H_MONTH === m ? ' on' : ''}" data-hs-month="${esc(m)}">${esc(monthLabel(m))}</button>`).join('');

  $('#view').innerHTML = `
    <div id="hs-page">
      <div class="hs-hero">
        <span class="tape hs-hero-tape" style="--tape-color:var(--mint)"></span>
        <div class="hs-postmark-wrap">
          <div class="hs-postmark">
            <div class="hs-postmark-in">
              <div class="hs-pm-ico">${ICON('whale')}</div>
              <b>${data.totalItems}</b>
              <span>枚时光印章</span>
            </div>
          </div>
          <div class="hs-pm-caption">星海集邮册</div>
        </div>
        <div class="hs-hero-tx">
          <span class="ck-kicker">${ICON('stamp')}往期完成回顾册</span>
          <b>那些认真过完的日子，都盖章收好啦</b>
          <p>过去完成的打卡和做完的学习计划会自动收进这本手账；点任意便签还能回看那天的详情与专注记录。</p>
          <div class="hs-stickers">
            <div class="hs-sticker s-coral"><span>完成计划</span><b>${data.totalPlans}</b><small>条</small></div>
            <div class="hs-sticker s-mint"><span>打卡盖章</span><b>${data.totalCks}</b><small>次</small></div>
            <div class="hs-sticker s-lilac"><span>本月新完成</span><b>${data.monthTotal}</b><small>件</small></div>
          </div>
        </div>
      </div>

      <div class="card hs-tools-card">
        <div class="hs-tools-top">
          <div class="chips hs-mode-chips" style="margin:0">
            ${mBtn('all', '全部', 0)}
            ${mBtn('plan', '只看计划', 1, 'book')}
            ${mBtn('ck', '只看打卡', 2, 'stamp')}
          </div>
          <div class="hs-tools-right">
            <label class="hs-switch${H_INC_TODAY ? ' on' : ''}" title="默认只收昨天及更早的完成记录；打开后今天完成的也会显示">
              <input type="checkbox" id="hs-inc-today" ${H_INC_TODAY ? 'checked' : ''}>
              <i class="hs-sw-track"><span class="hs-sw-dot"></span></i><span>包含今天</span>
            </label>
            <div class="hs-search">
              ${ICON('eye')}
              <input id="hs-q" placeholder="搜科目、章节、打卡名或详情…" value="${esc(H_Q)}">
            </div>
          </div>
        </div>
        <div class="hs-month-row">
          <span class="hs-month-label">月份翻页</span>
          <div class="hs-month-bar" id="hs-month-bar">${monthBtns}</div>
        </div>
      </div>

      <div id="hs-list"></div>
    </div>`;

  const listEl = $('#hs-list');
  const refreshTools = () => {
    $$('#hs-page .hs-mode-chip').forEach(c => c.classList.toggle('on', c.dataset.hsMode === H_MODE));
    $$('#hs-page .hs-month-pill').forEach(b => b.classList.toggle('on', b.dataset.hsMonth === H_MONTH));
    const sw = $('#hs-inc-today') ? $('#hs-inc-today').closest('.hs-switch') : null;
    if (sw) sw.classList.toggle('on', H_INC_TODAY);
  };
  const onFilterChanged = () => {
    H_LIMIT = 14;
    refreshTools();
    // 月份开关可能影响月份候选（如只选今天的月份），重新渲染工具条保稳
    const newData = collectHistory(S, { includeToday: H_INC_TODAY });
    if (H_MONTH !== 'all' && !newData.months.includes(H_MONTH)) H_MONTH = 'all';
    const bar = $('#hs-month-bar');
    if (bar) {
      bar.innerHTML = ['all'].concat(newData.months).map(m =>
        `<button class="hs-month-pill${H_MONTH === m ? ' on' : ''}" data-hs-month="${esc(m)}">${esc(monthLabel(m))}</button>`).join('');
      $$('#hs-month-bar .hs-month-pill').forEach(b => b.onclick = () => { H_MONTH = b.dataset.hsMonth; onFilterChanged(); });
    }
    renderListInto(listEl, newData);
  };

  $$('#hs-page .hs-mode-chip').forEach(c => c.onclick = () => { H_MODE = c.dataset.hsMode; onFilterChanged(); });
  $('#hs-inc-today').onchange = e => { H_INC_TODAY = !!e.target.checked; onFilterChanged(); };
  $('#hs-q').oninput = e => {
    H_Q = e.target.value || '';
    H_LIMIT = 14;
    renderListInto(listEl, collectHistory(S, { includeToday: H_INC_TODAY }));
  };
  $$('#hs-month-bar .hs-month-pill').forEach(b => b.onclick = () => { H_MONTH = b.dataset.hsMonth; onFilterChanged(); });

  // 事件委托：打开现有详情弹窗（只读点击本身不写任何数据）
  listEl.addEventListener('click', e => {
    if (e.target.closest('button')) return;
    const ckEl = e.target.closest('[data-hs-ck]');
    if (ckEl) { openCheckinDetail(ckEl.dataset.hsCk); return; }
    const pEl = e.target.closest('[data-hs-plan]');
    if (pEl) openPlanDetail(pEl.dataset.hsPlan);
  });

  renderListInto(listEl, data);
}

export { renderHistory };
