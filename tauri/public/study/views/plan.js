/* 视图 1：学习计划（排期日历、小阶段、记录与 AI 帮排）。 */
import { $, $$, esc, ICON, emptyHtml } from '../dom.js';
import {
  S, ymd, WD, setFocusPlan, byDateFlat, planLabel, fmtStamp, fmtDur,
  planMetaLine, stageStat, planStageList, REC_LABEL,
  focusResultNorm, hasFocusResult, resultImagesHtml
} from '../state.js';
import { apply, refresh } from '../api.js';
import { toast, modal, closeModal, itemRow } from '../ui.js';
import { switchView } from '../router.js';

let REVIEW_MODE = 'date'; // 学习计划查看方式：date 按日期 / subject 按科目
let PLAN_SUBJECT = '';    // 学习计划科目筛选，空=全部
let PLAN_DATE = '';       // 学习计划日期筛选，空=全部

  function planFilterMatch(r, subject, date) {
    const subj = String((r && r.subject) || '').trim() || '未分类';
    const day = String((r && r.date) || '').slice(0, 10);
    return (!subject || subj === subject) && (!date || day === date);
  }
  function planFilterItems(items, subject, date) {
    return (items || []).filter(r => planFilterMatch(r, subject, date));
  }
  function planSubjects(items) {
    return Array.from(new Set((items || []).map(r => String((r && r.subject) || '').trim() || '未分类')))
      .sort((a, b) => (a === '未分类' ? 1 : b === '未分类' ? -1 : a.localeCompare(b, 'zh')));
  }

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
  function activePlanItems(items, today) {
    // 学习计划主列表：今天及以后的计划（含今天刚完成的）+ 过去仅逾期未完成的计划；
    // 过去已完成的计划自动收进左侧「时光手账」，未排期计划保留不丢。
    return items.filter(r => !r.date || r.date >= today || !r.done);
  }
  function renderReview() {
    const rp = S.reviewPlans || { items: [], due: [], dueCount: 0, overdueCount: 0, doneCount: 0 };
    const items = rp.items || [];
    const today = (S.now && S.now.date) || ymd(new Date());
    const active = activePlanItems(items, today);
    const futureCnt = active.filter(r => !r.date || r.date >= today).length;
    const overduePendingCnt = active.filter(r => r.date && r.date < today && !r.done).length;
    const subjects = planSubjects(active);
    if (PLAN_SUBJECT && subjects.indexOf(PLAN_SUBJECT) < 0) PLAN_SUBJECT = '';
    const filtered = planFilterItems(active, PLAN_SUBJECT, PLAN_DATE);
    const filtering = !!(PLAN_SUBJECT || PLAN_DATE);
    // 新用户向导：整本手账还是空的时候，先给一条「今天从哪开始」的小路，避免一进来只看到密集的列表
    const fresh = !items.length && !(S.todos || []).length && !(S.checkinTasks || []).length
      && !(S.mistakes || []).length && !(S.courses || []).length && !(S.goals || []).length;
    let html = '';
    if (fresh) {
      const steps = [
        ['todo', 'todo', '加一件今天要做的事', '待办会同步到桌宠和小蓝单，到点提醒你'],
        ['checkin', 'stamp', '建一个想坚持的小习惯', '每天点一下，连续天数会记在这本手账里'],
        ['plan', 'course', '把课表填好', '填好第 1 周日期后会按周提醒下一节课'],
        ['mistake', 'starfish', '记下第一道错题', '到期自动翻出来复习，不再错第二次']
      ];
      html += `<div class="card guide-card"><h2>第一次翻开手账？<span class="hint">先做一件小事就算开始</span></h2>
        <p class="guide-lead">星海手账和桌宠、小蓝单共用同一份学习数据；下面四步挑一个顺手的先做，其他随时可以补。</p>
        <div class="guide-steps">${steps.map(([v, ic, t, sub], i) =>
          `<button type="button" class="guide-step" data-guide-go="${v}">
            <span class="guide-no">${i + 1}</span>
            <span class="guide-ico">${ICON(ic)}</span>
            <b>${t}</b>
            <small>${sub}</small>
          </button>`).join('')}</div>
        <p class="guide-foot">${ICON('sparkle', 'ico-sm')} 也可以先什么都不填，直接点左侧「专注与统计」开始 25 分钟专注。</p>
      </div>`;
    }
    html += `<div class="card"><h2>今日该过 <span class="hint">${rp.dueCount} 条到期${rp.overdueCount ? ' · ' + rp.overdueCount + ' 条逾期' : ''}，点圆圈标完成</span></h2>`;
    if (!rp.due || !rp.due.length) html += emptyHtml('今天没有到期的复习，先排点计划吧', '喝口水，或者翻开下面的计划便签');
    else html += rp.due.map(r => itemRow(r, 'review')).join('');
    html += `</div>`;

    const modes = [['date', '按日期'], ['subject', '按科目']];
    html += `<div class="card"><h2>进行中的学习计划 <span class="hint">今天起 ${futureCnt} 条 · 逾期未完成 ${overduePendingCnt} 条${filtering ? ' · 当前筛出 ' + filtered.length + ' 条' : ''} · 往期已完成的计划收在「时光手账」</span></h2>
      <div class="plan-bar">
        <div class="chips plan-modes">${modes.map(([v, t]) =>
          `<span class="chip${REVIEW_MODE === v ? ' on' : ''}" data-mode="${v}">${t}</span>`).join('')}</div>
        <div class="row"><button class="btn pri sm" id="rp-add">${ICON('plus')}添加任务</button><button class="btn sm" id="rp-ai">${ICON('magic')}AI 帮排期</button><button class="btn sm" id="rp-overdue" title="把所有逾期的未完成学习计划顺延到今天">${ICON('refresh')}逾期顺延到今天</button><button class="btn sm" id="rp-goto-history" title="查看过去已经完成的打卡与计划">${ICON('stamp')}往期回顾 →</button></div>
      </div>
      <div class="plan-filters">
        <span class="muted plan-filter-lb">科目</span>
        <div class="chips plan-subject-filter" style="margin:0">
          <span class="chip${!PLAN_SUBJECT ? ' on' : ''}" data-plan-subject="">全部</span>
          ${subjects.map(s => {
            const n = active.filter(r => (String(r.subject || '').trim() || '未分类') === s).length;
            return `<span class="chip${PLAN_SUBJECT === s ? ' on' : ''}" data-plan-subject="${esc(s)}">${esc(s)} ${n}</span>`;
          }).join('')}
        </div>
        <div class="plan-date-filter">
          <span class="muted">日期</span>
          <input id="rp-date" type="date" value="${esc(PLAN_DATE)}">
          <button class="btn sm" id="rp-date-clear" type="button">全部日期</button>
        </div>
      </div>`;
    if (!active.length) html += emptyHtml('没有逾期欠账，今天往后也排得清清爽爽', '以前完成的计划已经收进左侧「时光手账」，点右上角「往期回顾」就能翻看');
    else if (!filtered.length) html += emptyHtml('这个筛选下没有学习计划', '换个科目或日期，或者点「全部」看看所有计划');
    else html += renderPlanGroups(filtered, today);
    html += `</div>`;
    $('#view').innerHTML = html;

    $$('.guide-step').forEach(b => { b.onclick = () => switchView(b.dataset.guideGo); });
    $('#rp-goto-history').onclick = () => switchView('history');
    $('#rp-add').onclick = () => reviewForm(null, today);
    $('#rp-ai').onclick = aiReviewForm;
    $('#rp-overdue').onclick = async () => {
      const r = await apply('review_shift', { days: 0, only_overdue: true });
      if (r && r.ok) { toast(r.summary || '已顺延'); await refresh(); } else if (r) toast(r.err || '顺延失败');
    };
    $$('.plan-modes .chip').forEach(c => c.onclick = () => { REVIEW_MODE = c.dataset.mode; renderReview(); });
    $$('.plan-subject-filter .chip').forEach(c => c.onclick = () => {
      PLAN_SUBJECT = c.dataset.planSubject || '';
      if (PLAN_SUBJECT) REVIEW_MODE = 'subject';
      renderReview();
    });
    const planDate = $('#rp-date');
    if (planDate) planDate.onchange = () => { PLAN_DATE = planDate.value || ''; if (PLAN_DATE) REVIEW_MODE = 'date'; renderReview(); };
    const planDateClear = $('#rp-date-clear');
    if (planDateClear) planDateClear.onclick = () => { PLAN_DATE = ''; renderReview(); };
    bindPlanOps();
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

function bindPlanOps() {
  $$('[data-op^="rp-"]').forEach(b => {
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
  });
}

export { renderReview, reviewForm, openPlanDetail, gotoFocusPlan };
