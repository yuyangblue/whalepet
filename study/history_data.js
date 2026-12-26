/* 时光手账：纯数据汇总（计划按完成归属日、打卡按打卡日期），供导航角标与视图共用。 */

function localToday(S) {
  if (S && S.now && S.now.date) return S.now.date;
  const d = new Date();
  return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
}

function planDoneDay(r, today) {
  const s = String((r && r.doneAt) || '');
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) return s.slice(0, 10);
  const d = String((r && r.date) || '');
  if (/^\d{4}-\d{2}-\d{2}$/.test(d)) return d;
  return today;
}

function planDoneHm(r) {
  const s = String((r && r.doneAt) || '');
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(s) ? s.slice(11, 16) : '';
}

function recFocusSec(records) {
  let sec = 0;
  (Array.isArray(records) ? records : []).forEach(e => {
    if (!e || e.type !== 'focus') return;
    const s = Number(e.sec);
    sec += (isFinite(s) && s > 0) ? s : (Number(e.min) || 0) * 60;
  });
  return Math.round(sec);
}

function collectHistory(S, opts) {
  const today = (opts && opts.today) || localToday(S);
  const includeToday = !!(opts && opts.includeToday);
  const inScope = day => /^\d{4}-\d{2}-\d{2}$/.test(day) && day <= today && (includeToday || day < today);
  const monthPrefix = today.slice(0, 7);

  const plans = (S && S.reviewPlans && Array.isArray(S.reviewPlans.items)) ? S.reviewPlans.items : [];
  const cks = (S && Array.isArray(S.checkinTasks)) ? S.checkinTasks : [];

  let totalPlans = 0, totalCks = 0, monthPlans = 0, monthCks = 0;
  const map = new Map();
  const allMap = new Map(); // 含今天，用来生成月份候选与本月统计
  const monthSet = new Set();

  const pushTo = (m, day, field, item) => {
    if (!m.has(day)) m.set(day, { day, plans: [], cks: [] });
    m.get(day)[field].push(item);
  };

  plans.forEach(r => {
    if (!r || !r.done) return;
    totalPlans += 1;
    const day = planDoneDay(r, today);
    if (day.startsWith(monthPrefix)) monthPlans += 1;
    monthSet.add(day.slice(0, 7));
    const stages = Array.isArray(r.stages) ? r.stages : [];
    const stageDone = r.stageDone !== undefined && r.stageDone !== null ? Number(r.stageDone) : stages.filter(s => s && s.done).length;
    const stageTotal = r.stageTotal !== undefined && r.stageTotal !== null ? Number(r.stageTotal) : stages.length;
    const origDate = String(r.date || '');
    const item = {
      kind: 'plan', day, origDate, doneHm: planDoneHm(r),
      isLate: !!origDate && day > origDate,
      isEarly: !!origDate && day < origDate,
      focusSec: recFocusSec(r.records),
      stageDone, stageTotal,
      plan: r
    };
    if (/^\d{4}-\d{2}-\d{2}$/.test(day) && day <= today) {
      pushTo(allMap, day, 'plans', item);
      if (inScope(day)) pushTo(map, day, 'plans', item);
    }
  });

  cks.forEach(c => {
    if (!c || !c.days) return;
    const notes = c.notes || {};
    Object.keys(c.days).forEach(day => {
      if (!c.days[day]) return;
      totalCks += 1;
      if (day.startsWith(monthPrefix)) monthCks += 1;
      if (/^\d{4}-\d{2}/.test(day)) monthSet.add(day.slice(0, 7));
      const n = notes[day] || {};
      const item = {
        kind: 'ck', day,
        text: String(n.text || ''),
        focusSec: Math.max(0, Number(n.focusSec) || 0),
        ck: c
      };
      if (/^\d{4}-\d{2}-\d{2}$/.test(day) && day <= today) {
        pushTo(allMap, day, 'cks', item);
        if (inScope(day)) pushTo(map, day, 'cks', item);
      }
    });
  });

  const buildList = m => Array.from(m.values()).sort((a, b) => b.day.localeCompare(a.day)).map(g => {
    g.cks.sort((a, b) => String(a.ck.name || '').localeCompare(String(b.ck.name || ''), 'zh'));
    g.plans.sort((a, b) => String(a.doneHm || '').localeCompare(String(b.doneHm || '')) || (Number(b.plan.priority || 0) - Number(a.plan.priority || 0)));
    g.count = g.plans.length + g.cks.length;
    return g;
  });

  return {
    today,
    days: buildList(map),
    allDays: buildList(allMap),
    totalPlans, totalCks,
    totalItems: totalPlans + totalCks,
    monthPlans, monthCks,
    monthTotal: monthPlans + monthCks,
    months: Array.from(monthSet).filter(m => /^\d{4}-\d{2}$/.test(m)).sort().reverse()
  };
}

export { collectHistory, planDoneDay };
