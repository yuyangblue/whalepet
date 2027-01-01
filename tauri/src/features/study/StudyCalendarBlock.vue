<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue';
import { daylogAdd, fetchStudyState } from './api';

const state = ref<Record<string, unknown>>({});
const viewYear = ref(new Date().getFullYear());
const viewMonth = ref(new Date().getMonth()); // 0-11
const selDay = ref('');
const logMin = ref('');
const logPlay = ref('');
const logTopics = ref('');
const logNote = ref('');
const savingLog = ref(false);
const logMsg = ref('');

const weekNames = ['一', '二', '三', '四', '五', '六', '日'];

function str(v: unknown): string {
  return String(v ?? '');
}

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}

function ymd(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

function today(): string {
  const now = (state.value.now as Record<string, unknown>) || {};
  return str(now.date) || ymd(new Date());
}

function dowIdx(jsDay: number): number {
  return ((jsDay + 6) % 7) + 1;
}

function listOf(key: string): Array<Record<string, unknown>> {
  const v = state.value[key];
  return Array.isArray(v) ? (v as Array<Record<string, unknown>>) : [];
}

function reviewItems(): Array<Record<string, unknown>> {
  const rp = state.value.reviewPlans;
  if (rp && typeof rp === 'object' && Array.isArray((rp as Record<string, unknown>).items)) {
    return (rp as Record<string, unknown>).items as Array<Record<string, unknown>>;
  }
  return [];
}

function daylogMap(): Record<string, Record<string, unknown>> {
  const v = state.value.daylog;
  return v && typeof v === 'object' ? (v as Record<string, Record<string, unknown>>) : {};
}

function todoDay(t: Record<string, unknown>): string {
  const d = str(t.date).slice(0, 10);
  const at = str(t.at);
  if (d) return d;
  if (/^\d{4}-\d{2}-\d{2}/.test(at)) return at.slice(0, 10);
  return '';
}

function todoHm(t: Record<string, unknown>): string {
  const at = str(t.at);
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(at) ? at.slice(11, 16) : '';
}

function weekOfDate(w1: string, ds: string): number | null {
  if (!w1 || !ds) return null;
  const a = new Date(`${w1.slice(0, 10)}T00:00:00`);
  const b = new Date(`${ds.slice(0, 10)}T00:00:00`);
  if (isNaN(a.getTime()) || isNaN(b.getTime())) return null;
  const n = Math.floor((b.getTime() - a.getTime()) / 86400000 / 7) + 1;
  return n >= 1 && n <= 30 ? n : null;
}

function courseActiveOnDate(c: Record<string, unknown>, dateKey: string): boolean {
  if (c.onlyDate) return str(c.onlyDate).slice(0, 10) === dateKey;
  const dow = dowIdx(new Date(`${dateKey}T00:00:00`).getDay());
  if (Number(c.day) !== dow) return false;
  const ws = Array.isArray(c.weeks) ? (c.weeks as unknown[]).map(Number).filter((x) => x >= 1) : [];
  if (!ws.length) return true;
  const wk = weekOfDate(str(state.value.week1), dateKey);
  if (wk == null) return true;
  return ws.indexOf(wk) >= 0;
}

interface Bucket {
  review: Array<Record<string, unknown>>;
  todo: Array<Record<string, unknown>>;
  course: Array<Record<string, unknown>>;
  mistake: Array<Record<string, unknown>>;
  checkin: Array<Record<string, unknown>>;
  due: Array<Record<string, unknown>>;
  focus: Array<Record<string, unknown>>;
  log: Array<Record<string, unknown>>;
}

function bucketsOf(day: string): Bucket {
  const b: Bucket = { review: [], todo: [], course: [], mistake: [], checkin: [], due: [], focus: [], log: [] };
  for (const r of reviewItems()) if (str(r.date).slice(0, 10) === day) b.review.push(r);
  for (const t of listOf('todos')) if (todoDay(t) === day) b.todo.push(t);
  b.todo.sort((x, y) => todoHm(x).localeCompare(todoHm(y)));
  for (const c of listOf('courses')) if (!c.tba && c.start && courseActiveOnDate(c, day)) b.course.push(c);
  for (const m of listOf('mistakes')) if (!m.archived && str(m.next).slice(0, 10) === day) b.mistake.push(m);
  for (const c of listOf('checkinTasks')) {
    const days = c.days as Record<string, boolean> | undefined;
    if (days && days[day]) b.checkin.push(c);
  }
  for (const x of listOf('dues')) if (str(x.date).slice(0, 10) === day) b.due.push(x);
  for (const r of listOf('weekRounds')) if (str(r.d) === day) b.focus.push(r);
  const log = daylogMap()[day];
  if (log) b.log.push(log);
  return b;
}

function countOf(day: string): number {
  const b = bucketsOf(day);
  return b.review.length + b.todo.length + b.course.length + b.mistake.length
    + b.checkin.length + b.due.length + b.focus.length + b.log.length;
}

const cells = computed(() => {
  const first = new Date(viewYear.value, viewMonth.value, 1);
  const start = new Date(first);
  start.setDate(1 - ((first.getDay() + 6) % 7));
  const out: Array<{ key: string; num: number; out: boolean; count: number }> = [];
  for (let i = 0; i < 42; i++) {
    const d = new Date(start);
    d.setDate(start.getDate() + i);
    const key = ymd(d);
    out.push({ key, num: d.getDate(), out: d.getMonth() !== viewMonth.value, count: countOf(key) });
  }
  return out;
});

const dayBuckets = computed(() => bucketsOf(selDay.value));

function lunarOf(ds: string): { text: string; festivals: string[] } {
  const w = window as unknown as { Solar?: any; Lunar?: any };
  if (!w.Solar || !w.Lunar || !/^\d{4}-\d{2}-\d{2}$/.test(ds)) return { text: '', festivals: [] };
  try {
    const [y, m, d] = ds.split('-').map(Number);
    const solar = w.Solar.fromYmd(y, m, d);
    const lu = w.Lunar.fromSolar(solar);
    const festivals: string[] = [];
    [...(solar.getFestivals() || []), ...(lu.getFestivals() || [])].forEach((x: string) => {
      if (x) festivals.push(x);
    });
    const jq = lu.getJieQi();
    if (jq) festivals.push(jq);
    const tail = festivals.length ? ' · ' + festivals.join(' · ') : '';
    return { text: '农历' + lu.getMonthInChinese() + '月' + lu.getDayInChinese() + tail, festivals };
  } catch {
    return { text: '', festivals: [] };
  }
}

function dayTitle(ds: string): string {
  const d = new Date(`${ds}T00:00:00`);
  if (isNaN(d.getTime())) return ds;
  return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日 周${weekNames[(d.getDay() + 6) % 7]}`;
}

const hover = ref<{ key: string; left: string; top?: string; bottom?: string } | null>(null);
function showHover(event: MouseEvent, day: string) {
  const el = event.currentTarget as HTMLElement | null;
  if (!el) return;
  const r = el.getBoundingClientRect();
  const width = 220;
  const left = Math.max(8, Math.min(window.innerWidth - width - 8, r.left + r.width / 2 - width / 2));
  const below = r.bottom + 8;
  if (below + 190 <= window.innerHeight) {
    hover.value = { key: day, left: `${left}px`, top: `${below}px` };
  } else {
    hover.value = { key: day, left: `${left}px`, bottom: `${window.innerHeight - r.top + 8}px` };
  }
}
function hideHover() {
  hover.value = null;
}
const hoverInfo = computed(() => {
  if (!hover.value) return null;
  const key = hover.value.key;
  const lun = lunarOf(key);
  const rows = bucketsOf(key).todo;
  return {
    title: dayTitle(key),
    lunarBase: lun.text.split(' · ')[0] || '',
    festivals: lun.festivals,
    todos: rows.slice(0, 5),
    more: Math.max(0, rows.length - 5),
  };
});

function prevMonth() {
  if (viewMonth.value === 0) {
    viewMonth.value = 11;
    viewYear.value -= 1;
  } else {
    viewMonth.value -= 1;
  }
}

function nextMonth() {
  if (viewMonth.value === 11) {
    viewMonth.value = 0;
    viewYear.value += 1;
  } else {
    viewMonth.value += 1;
  }
}

function goToday() {
  const t = today();
  const d = new Date(`${t}T00:00:00`);
  viewYear.value = d.getFullYear();
  viewMonth.value = d.getMonth();
  selDay.value = t;
}

function syncLogEditor() {
  const entry = daylogMap()[selDay.value] || {};
  logMin.value = entry.study_min != null ? str(entry.study_min) : '';
  logPlay.value = entry.play_min != null ? str(entry.play_min) : '';
  const topics = entry.topics;
  logTopics.value = Array.isArray(topics) ? (topics as string[]).join(', ') : str(topics);
  logNote.value = str(entry.note);
  logMsg.value = '';
}

async function load() {
  try {
    const res = await fetchStudyState();
    state.value = res.state || {};
    if (!selDay.value) selDay.value = today();
    syncLogEditor();
  } catch {
    // 读取失败保持空
  }
}

async function saveDaylog() {
  if (!selDay.value || savingLog.value) return;
  savingLog.value = true;
  logMsg.value = '';
  try {
    await daylogAdd(selDay.value, {
      study_min: Number(logMin.value) || 0,
      play_min: Number(logPlay.value) || 0,
      topics: logTopics.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean),
      note: logNote.value.trim(),
      mode: 'set',
    });
    logMsg.value = '已保存';
    await load();
  } catch (reason) {
    logMsg.value = reason instanceof Error ? reason.message : '保存失败';
  } finally {
    savingLog.value = false;
  }
}

watch(selDay, syncLogEditor);

onMounted(load);

defineExpose({ reload: load });
</script>

<template>
  <section class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>日历总览</h2>
        <p>按天查看学习计划、待办、课程、错题、打卡、专注与日志。</p>
      </div>
    </div>
    <div class="study-inline-add">
      <button type="button" class="mini-btn" @click="prevMonth">上个月</button>
      <b>{{ viewYear }} 年 {{ viewMonth + 1 }} 月</b>
      <button type="button" class="mini-btn" @click="nextMonth">下个月</button>
      <button type="button" class="mini-btn" @click="goToday">回到今天</button>
    </div>
    <div class="cal-grid" style="display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; margin-top: 8px">
      <div v-for="w in weekNames" :key="w" class="muted" style="text-align: center; font-size: 12px">周{{ w }}</div>
      <div
        v-for="c in cells"
        :key="c.key"
        class="cal-cell"
        :class="{ 'has-festival': lunarOf(c.key).festivals.length > 0 }"
        :style="{
          border: '1px solid var(--line, #444)',
          borderRadius: '6px',
          padding: '4px',
          minHeight: '44px',
          cursor: 'pointer',
          opacity: c.out ? 0.4 : 1,
          outline: c.key === selDay ? '2px solid var(--accent, #7aa2f7)' : 'none',
          background: c.key === today() ? 'rgba(122,162,247,.12)' : 'transparent',
        }"
        @click="selDay = c.key; hideHover()"
        @mouseenter="showHover($event, c.key)"
        @mouseleave="hideHover"
      >
        <div style="font-size: 12px">{{ c.num }}</div>
        <div v-if="c.count" class="reminder-count" style="font-size: 11px">{{ c.count }} 项</div>
        <span v-if="lunarOf(c.key).festivals.length" class="cal-fest-dot"></span>
      </div>
    </div>

    <div
      v-if="hoverInfo"
      class="cal-hover"
      :style="{ left: hover?.left, top: hover?.top, bottom: hover?.bottom }"
    >
      <div class="ch-head">
        <b>{{ hoverInfo.title }}</b>
        <span v-if="hoverInfo.festivals.length">{{ hoverInfo.festivals.join(' · ') }}</span>
      </div>
      <div v-if="hoverInfo.lunarBase" class="ch-lunar">{{ hoverInfo.lunarBase }}</div>
      <div class="ch-sub">待办</div>
      <ul v-if="hoverInfo.todos.length" class="ch-list">
        <li v-for="t in hoverInfo.todos" :key="str(t.id)" :class="{ done: Boolean(t.done) }">
          <i>{{ t.done ? '✓' : '○' }}</i>
          <span>{{ str(t.text) }}</span>
          <small v-if="todoHm(t)">{{ todoHm(t) }}</small>
        </li>
      </ul>
      <p v-else class="ch-empty">这天没有待办</p>
      <p v-if="hoverInfo.more" class="ch-more">还有 {{ hoverInfo.more }} 项…</p>
    </div>

    <div class="cal-day" style="margin-top: 12px; border-top: 1px solid var(--line, #444); padding-top: 10px">
      <div class="panel-title">
        <div>
          <h3>{{ selDay }}<span v-if="selDay === today()" class="muted"> · 今天</span></h3>
        </div>
      </div>
      <div v-if="dayBuckets.review.length" class="cal-sec">
        <b>学习计划</b>
        <div v-for="r in dayBuckets.review" :key="str(r.id)" class="muted" style="font-size: 12px">
          {{ str(r.subject) }} · {{ str(r.chapter) }}{{ r.done ? '（已完成）' : '' }}
        </div>
      </div>
      <div v-if="dayBuckets.todo.length" class="cal-sec">
        <b>待办</b>
        <div v-for="t in dayBuckets.todo" :key="str(t.id)" class="muted" style="font-size: 12px">
          {{ todoHm(t) ? todoHm(t) + ' ' : '' }}{{ str(t.text) }}{{ t.done ? '（已完成）' : '' }}
        </div>
      </div>
      <div v-if="dayBuckets.course.length" class="cal-sec">
        <b>课程</b>
        <div v-for="c in dayBuckets.course" :key="str(c.id)" class="muted" style="font-size: 12px">
          {{ str(c.start) }}{{ c.end ? '–' + str(c.end) : '' }} {{ str(c.name) }}{{ c.place ? ' · ' + str(c.place) : '' }}
        </div>
      </div>
      <div v-if="dayBuckets.mistake.length" class="cal-sec">
        <b>错题复习</b>
        <div v-for="m in dayBuckets.mistake" :key="str(m.id)" class="muted" style="font-size: 12px">{{ str(m.text) }}</div>
      </div>
      <div v-if="dayBuckets.checkin.length" class="cal-sec">
        <b>打卡</b>
        <div v-for="c in dayBuckets.checkin" :key="str(c.id)" class="muted" style="font-size: 12px">{{ str(c.name) }}</div>
      </div>
      <div v-if="dayBuckets.due.length" class="cal-sec">
        <b>倒数日</b>
        <div v-for="x in dayBuckets.due" :key="str(x.id)" class="muted" style="font-size: 12px">{{ str(x.name) }}</div>
      </div>
      <div v-if="dayBuckets.focus.length" class="cal-sec">
        <b>专注</b>
        <div v-for="(r, i) in dayBuckets.focus" :key="i" class="muted" style="font-size: 12px">{{ str(r.todo) || '自由专注' }} · {{ str(r.min) }} 分钟</div>
      </div>
      <p v-if="!dayBuckets.review.length && !dayBuckets.todo.length && !dayBuckets.course.length && !dayBuckets.mistake.length && !dayBuckets.checkin.length && !dayBuckets.due.length && !dayBuckets.focus.length" class="empty-state">这一天还没有安排。</p>

      <div class="cal-log" style="margin-top: 10px">
        <b>当日学习日志</b>
        <div class="study-inline-add" style="margin-top: 6px">
          <input v-model="logMin" placeholder="学习分钟" style="max-width: 100px" />
          <input v-model="logPlay" placeholder="娱乐分钟" style="max-width: 100px" />
          <input v-model="logTopics" placeholder="学了什么,逗号分隔" />
          <input v-model="logNote" placeholder="备注" />
          <button type="button" class="mini-btn" :disabled="savingLog" @click="saveDaylog">保存日志</button>
        </div>
        <p v-if="logMsg" class="write-ok">{{ logMsg }}</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.cal-cell {
  position: relative;
}

.cal-fest-dot {
  position: absolute;
  right: 6px;
  top: 6px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #e58a9c;
}

.cal-hover {
  position: fixed;
  z-index: 90;
  width: 220px;
  max-height: 190px;
  overflow-y: auto;
  pointer-events: none;
  padding: 8px 10px;
  border-radius: 12px;
  border: 1px solid var(--line, rgba(59, 94, 168, .18));
  background: var(--paper-2, #fffdf8);
  box-shadow: 0 12px 28px -14px rgba(35, 55, 70, .5);
  color: var(--ink, #22335c);
  font-size: 11.5px;
  line-height: 1.45;
}

.cal-hover .ch-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.cal-hover .ch-head b {
  color: var(--deep-2, #2c498b);
}

.cal-hover .ch-head span {
  flex: none;
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--coral-soft, rgba(229, 138, 156, .2));
  color: #b65468;
  font-size: 10px;
  white-space: nowrap;
}

.cal-hover .ch-lunar {
  margin-top: 2px;
  color: var(--ink-3, #8491b1);
  font-size: 10.5px;
}

.cal-hover .ch-sub {
  margin: 6px 0 3px;
  padding-top: 5px;
  border-top: 1px dashed var(--line, rgba(34, 51, 92, .14));
  color: var(--ink-3, #8491b1);
  font-size: 10px;
  letter-spacing: .5px;
}

.cal-hover .ch-list {
  display: flex;
  flex-direction: column;
  gap: 3px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.cal-hover .ch-list li {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 0;
  line-height: 1.4;
}

.cal-hover .ch-list li i {
  flex: none;
  width: 12px;
  font-style: normal;
  color: #d96d85;
  font-size: 10px;
}

.cal-hover .ch-list li span {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cal-hover .ch-list li small {
  flex: none;
  color: var(--ink-3, #9a8667);
  font-size: 10px;
}

.cal-hover .ch-list li.done span {
  color: var(--ink-3, #9aa3b8);
  text-decoration: line-through;
}

.cal-hover .ch-empty,
.cal-hover .ch-more {
  margin: 0;
  color: var(--ink-3, #8491b1);
  font-size: 10.5px;
}

.cal-hover .ch-more {
  margin-top: 3px;
}
</style>
