/* 视图 6：课表与目标、倒数日。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import {
  S, ymd, WD, weekOfDate, parseWeekTextInput, courseWeekText, courseActiveInWeek
} from '../state.js';
import { apply, refresh } from '../api.js';
import { toast, formModal } from '../ui.js';

let PLAN_WEEK = null; // 课表查看第几周；null=跟随当前周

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

export { renderPlan };
