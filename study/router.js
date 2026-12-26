/* 鲸鱼娘 · 星海手账 —— 视图注册与路由渲染。 */
import { S, VIEW, setView } from './state.js';
import { $, $$ } from './dom.js';
import { renderStats } from './ui.js';

const TITLES = {
  review: ['学习计划', '按日期或科目查看，同日期按重要程度排序，可让 AI 帮排'],
  calendar: ['日历总览', '查看每天安排，并可给某一天添加学习任务'],
  todo: ['任务与待办', '和桌宠、模型共用同一份待办'],
  checkin: ['打卡与习惯', '连续天数与完成率，和桌宠同步'],
  history: ['时光手账', '过去完成的打卡与学习计划，都收在这本手账册里'],
  mistake: ['错题与疑惑', '错题和没弄懂的疑惑共用间隔复习，到期提醒'],
  focus: ['专注与统计', '学习时长与近 7 天趋势'],
  plan: ['课表与目标', '课程表、目标步骤、倒数日'],
  ai: ['AI 与外部接入', 'MCP 与计划导入导出']
};
const RENDER = {};
export function registerView(name, fn) { RENDER[name] = fn; }

export function switchView(v) {
  setView(v);
  $$('#nav .nav-i').forEach(x => x.classList.toggle('on', x.dataset.v === v));
  const sb = $('#scrollBody');
  if (sb) sb.scrollTop = 0;
  render();
}
export function render() {
  const t = TITLES[VIEW] || TITLES.review;
  $('#view-title').textContent = t[0];
  $('#view-sub').textContent = t[1];
  $('#side-today').textContent = (S.now ? S.now.date : '') + (S.now ? ' ' + S.now.hm : '') + ' · 数据已与桌宠互通';
  const viewEl = $('#view');
  if (viewEl) viewEl.className = 'view page page-' + VIEW;
  document.body.dataset.view = VIEW;
  renderStats();
  const fn = RENDER[VIEW] || RENDER.review;
  if (fn) fn();
}
