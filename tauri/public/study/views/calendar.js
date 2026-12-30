/* 视图 8：日历总览（只读，按天查看全部安排）。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import {
  S, ymd, WD, todoDateTime, sortTodosByTime, courseActiveOnDate,
  courseWeekText, mistakeKind, mistakeKindLabel
} from '../state.js';
import { reviewForm, openPlanDetail } from './plan.js';

let CAL_VIEW = new Date(); // 日历总览当前月
let SEL_DAY = '';          // 日历总览选中日期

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

export { renderCalendarBoard };
