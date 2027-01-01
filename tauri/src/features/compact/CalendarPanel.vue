<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { addStudyTodo, checkinMark, completeStudyTodo, deleteStudyTodo, fetchStudyState } from '../study/api';
import './compact-calendar.css';

const WD = ['一', '二', '三', '四', '五', '六', '日'];
const now0 = new Date();
const viewYear = ref(now0.getFullYear());
const viewMonth = ref(now0.getMonth());
const selDate = ref('');
const todos = ref<Array<Record<string, unknown>>>([]);
const checkins = ref<Array<Record<string, unknown>>>([]);
const courses = ref<Array<Record<string, unknown>>>([]);
const dues = ref<Array<Record<string, unknown>>>([]);
const week1 = ref('');
const today = ref('');
const newTodo = ref('');

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function ymd(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
function lunarInfo(ds: string): { text: string; festivals: string[] } {
  const w = window as unknown as { Solar?: any; Lunar?: any };
  if (!w.Solar || !w.Lunar) return { text: '', festivals: [] };
  try {
    const [y, m, d] = ds.split('-').map(Number);
    const solar = w.Solar.fromYmd(y, m, d);
    const lu = w.Lunar.fromSolar(solar);
    const parts: string[] = [];
    [...(solar.getFestivals() || []), ...(lu.getFestivals() || [])].forEach((x: string) => {
      if (x) parts.push(x);
    });
    const jq = lu.getJieQi();
    if (jq) parts.push(jq);
    const tail = parts.length ? ' · ' + parts.join(' · ') : '';
    return { text: '农历' + lu.getMonthInChinese() + '月' + lu.getDayInChinese() + tail, festivals: parts };
  } catch {
    return { text: '', festivals: [] };
  }
}
function daysOf(t: Record<string, unknown>): Record<string, boolean> {
  const v = t.days;
  return v && typeof v === 'object' ? (v as Record<string, boolean>) : {};
}
function ckDone(t: Record<string, unknown>, day: string): boolean {
  return Boolean(daysOf(t)[day]);
}

function todoDay(t: Record<string, unknown>): string {
  const d = String(t.date || '').slice(0, 10);
  if (d) return d;
  const at = String(t.at || '');
  return /^\d{4}-\d{2}-\d{2}/.test(at) ? at.slice(0, 10) : '';
}

function dowIdx(jsDay: number): number {
  return ((jsDay + 6) % 7) + 1;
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
  if (c.onlyDate) return String(c.onlyDate).slice(0, 10) === dateKey;
  const dow = dowIdx(new Date(`${dateKey}T00:00:00`).getDay());
  if (Number(c.day) !== dow) return false;
  const ws = Array.isArray(c.weeks) ? (c.weeks as unknown[]).map(Number).filter((x) => x >= 1) : [];
  if (!ws.length) return true;
  const wk = weekOfDate(week1.value, dateKey);
  return wk == null ? true : ws.indexOf(wk) >= 0;
}

interface Cell {
  key: string;
  num: number;
  dim: boolean;
  cur: boolean;
  cls: string;
}
const cells = computed<Cell[]>(() => {
  const first = new Date(viewYear.value, viewMonth.value, 1);
  const startPad = (first.getDay() + 6) % 7;
  const daysInMonth = new Date(viewYear.value, viewMonth.value + 1, 0).getDate();
  const prevDays = new Date(viewYear.value, viewMonth.value, 0).getDate();
  const out: Cell[] = [];
  const openTodos = todos.value.filter((t) => !t.done);
  const hasOn = (ds: string) =>
    openTodos.some((t) => todoDay(t) === ds || (String(t.at || '').slice(0, 10) === ds));
  for (let i = startPad - 1; i >= 0; i--) {
    out.push({ key: 'pre' + i, num: prevDays - i, dim: true, cur: false, cls: 'dim' });
  }
  for (let d = 1; d <= daysInMonth; d++) {
    const ds = `${viewYear.value}-${pad2(viewMonth.value + 1)}-${pad2(d)}`;
    const cls: string[] = [];
    if (ds === today.value) cls.push('today');
    if (ds === selDate.value) cls.push('sel');
    if (hasOn(ds)) cls.push('has');
    const anyCk = checkins.value.some((t) => ckDone(t, ds));
    const anyTask = checkins.value.length > 0;
    if (anyCk) cls.push('checked');
    else if (anyTask && ds < today.value) cls.push('missed');
    if (lunarInfo(ds).festivals.length) cls.push('festival');
    out.push({ key: ds, num: d, dim: false, cur: true, cls: cls.join(' ') });
  }
  const total = startPad + daysInMonth;
  for (let i = 1; total + i <= 42; i++) {
    out.push({ key: 'post' + i, num: i, dim: true, cur: false, cls: 'dim' });
  }
  return out;
});

const tip = computed(() => {
  const todays = todos.value.filter((t) => !t.done && todoDay(t) === today.value).length;
  return todays ? `今天 ${todays} 项待办` : '今天没有安排';
});

interface HoverTip {
  key: string;
  left: string;
  top?: string;
  bottom?: string;
}
const hover = ref<HoverTip | null>(null);
function dayFull(ds: string): string {
  const d = new Date(`${ds}T00:00:00`);
  if (isNaN(d.getTime())) return ds;
  return `${d.getMonth() + 1}月${d.getDate()}日 周${WD[(d.getDay() + 6) % 7]}`;
}
function todoHm(t: Record<string, unknown>): string {
  const at = String(t.at || '');
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(at) ? at.slice(11, 16) : '';
}
const hoverInfo = computed(() => {
  if (!hover.value) return null;
  const ds = hover.value.key;
  const lun = lunarInfo(ds);
  const rows = todos.value
    .filter((t) => todoDay(t) === ds)
    .slice()
    .sort((a, b) => (a.done ? 1 : 0) - (b.done ? 1 : 0));
  return {
    title: dayFull(ds),
    lunarBase: lun.text.split(' · ')[0] || '',
    festivals: lun.festivals,
    todos: rows.slice(0, 5),
    more: Math.max(0, rows.length - 5),
  };
});
function showHover(event: MouseEvent, cell: Cell) {
  if (!cell.cur) return;
  const el = event.currentTarget as HTMLElement | null;
  if (!el) return;
  const r = el.getBoundingClientRect();
  const width = 212;
  const left = Math.max(8, Math.min(window.innerWidth - width - 8, r.left + r.width / 2 - width / 2));
  const below = r.bottom + 8;
  if (below + 190 <= window.innerHeight) {
    hover.value = { key: cell.key, left: `${left}px`, top: `${below}px` };
  } else {
    hover.value = { key: cell.key, left: `${left}px`, bottom: `${window.innerHeight - r.top + 8}px` };
  }
}
function hideHover() {
  hover.value = null;
}

const dayTodos = computed(() =>
  todos.value
    .filter((t) => todoDay(t) === selDate.value)
    .sort((a, b) => (a.done ? 1 : 0) - (b.done ? 1 : 0)),
);
const dayCourses = computed(() =>
  selDate.value
    ? courses.value
        .filter((c) => !c.tba && c.start && courseActiveOnDate(c, selDate.value))
        .sort((a, b) => String(a.start ?? '').localeCompare(String(b.start ?? '')))
    : [],
);
const dayDues = computed(() =>
  selDate.value ? dues.value.filter((d) => String(d.date ?? '').slice(0, 10) === selDate.value) : [],
);
const diLunar = computed(() => (selDate.value ? lunarInfo(selDate.value).text : ''));
const diTitle = computed(() => {
  if (!selDate.value) return '';
  const d = new Date(`${selDate.value}T00:00:00`);
  return `${d.getMonth() + 1}月${d.getDate()}日 周${WD[(d.getDay() + 6) % 7]}`;
});

async function load() {
  try {
    const res = await fetchStudyState();
    const state = res.state || {};
    todos.value = (state.todos as Array<Record<string, unknown>>) || [];
    checkins.value = (state.checkinTasks as Array<Record<string, unknown>>) || [];
    const n = (state.now as Record<string, unknown>) || {};
    today.value = String(n.date || ymd(new Date()));
    courses.value = (state.courses as Array<Record<string, unknown>>) || [];
    dues.value = (state.dues as Array<Record<string, unknown>>) || [];
    week1.value = String(state.week1 ?? '');
  } catch {
    // 读取失败保持空
  }
}

function prevMonth() {
  if (viewMonth.value === 0) {
    viewMonth.value = 11;
    viewYear.value -= 1;
  } else viewMonth.value -= 1;
}
function nextMonth() {
  if (viewMonth.value === 11) {
    viewMonth.value = 0;
    viewYear.value += 1;
  } else viewMonth.value += 1;
}
function selectDay(cell: Cell) {
  if (!cell.cur) return;
  selDate.value = selDate.value === cell.key ? '' : cell.key;
  newTodo.value = '';
  hideHover();
}

async function addDayTodo() {
  const text = newTodo.value.trim();
  if (!text || !selDate.value) return;
  try {
    await addStudyTodo(text, selDate.value);
    newTodo.value = '';
    await load();
  } catch {
    // 加失败静默
  }
}
async function toggleTodo(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  if (!id) return;
  try {
    await completeStudyTodo(id, !t.done);
    await load();
  } catch {
    // 切换失败静默
  }
}
async function delTodo(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  if (!id) return;
  try {
    await deleteStudyTodo(id);
    await load();
  } catch {
    // 删除失败静默
  }
}
async function toggleCk(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  if (!id || !selDate.value) return;
  try {
    await checkinMark(id, undefined, { date: selDate.value, done: !ckDone(t, selDate.value) });
    await load();
  } catch {
    // 补卡失败静默
  }
}

onMounted(load);

defineExpose({ reload: load });
</script>

<template>
  <div class="calpage" @scroll="hideHover">
    <div class="calbar">
      <button class="nav" type="button" @click="prevMonth">‹</button>
      <b>{{ viewYear }}年 {{ viewMonth + 1 }}月</b>
      <button class="nav" type="button" @click="nextMonth">›</button>
    </div>
    <div class="calwd">
      <span v-for="w in WD" :key="w">周{{ w }}</span>
    </div>
    <div id="calGrid">
      <div
        v-for="c in cells"
        :key="c.key"
        :class="['day', c.cls, { cur: c.cur }]"
        @click="selectDay(c)"
        @mouseenter="showHover($event, c)"
        @mouseleave="hideHover"
      >
        {{ c.num }}
      </div>
    </div>
    <div id="calTip">{{ tip }}</div>

    <div v-if="hoverInfo" class="cal-hover" :style="{ left: hover?.left, top: hover?.top, bottom: hover?.bottom }">
      <div class="ch-head">
        <b>{{ hoverInfo.title }}</b>
        <span v-if="hoverInfo.festivals.length">{{ hoverInfo.festivals.join(' · ') }}</span>
      </div>
      <div v-if="hoverInfo.lunarBase" class="ch-lunar">{{ hoverInfo.lunarBase }}</div>
      <div class="ch-sub">待办</div>
      <ul v-if="hoverInfo.todos.length" class="ch-list">
        <li v-for="t in hoverInfo.todos" :key="String(t.id)" :class="{ done: t.done }">
          <i>{{ t.done ? '✓' : '○' }}</i>
          <span>{{ String(t.text ?? '') }}</span>
          <small v-if="todoHm(t)">{{ todoHm(t) }}</small>
        </li>
      </ul>
      <p v-else class="ch-empty">这天没有待办</p>
      <p v-if="hoverInfo.more" class="ch-more">还有 {{ hoverInfo.more }} 项…</p>
    </div>

    <div v-if="selDate" class="calDayInfo">
      <div class="diHead">{{ diTitle }}</div>
      <div v-if="diLunar" class="diLunar">{{ diLunar }}</div>
      <div class="diList">
        <div v-for="t in dayTodos" :key="String(t.id)" class="it" :class="{ done: t.done }">
          <span class="ck" :class="{ on: t.done }" @click="toggleTodo(t)"></span>
          <span>{{ String(t.text ?? '') }}</span>
          <button class="x" type="button" @click="delTodo(t)">×</button>
        </div>
        <div v-if="!dayTodos.length" class="empty">这天还没有待办</div>
      </div>
      <div v-if="checkins.length" class="diChecks">
        <button
          v-for="t in checkins"
          :key="String(t.id)"
          type="button"
          class="dichk"
          :class="{ on: ckDone(t, selDate) }"
          @click="toggleCk(t)"
        >
          {{ ckDone(t, selDate) ? '✓ ' : '○ ' }}{{ String(t.name ?? '') }}
        </button>
      </div>
      <div v-if="dayCourses.length" class="diCourses" style="margin-top: 6px">
        <div v-for="c in dayCourses" :key="String(c.id)" class="muted" style="font-size: 12px">
          📚 {{ String(c.start ?? '') }}{{ c.end ? '–' + String(c.end) : '' }} {{ String(c.name ?? '') }}{{ c.place ? ' · ' + String(c.place) : '' }}
        </div>
      </div>
      <div v-if="dayDues.length" class="diDues" style="margin-top: 4px">
        <div v-for="d in dayDues" :key="String(d.id)" class="muted" style="font-size: 12px">
          ⏳ {{ String(d.name ?? '') }} · {{ String(d.diff ?? d.date ?? '') }}{{ d.diff != null ? ' 天' : '' }}
        </div>
      </div>
      <div class="diAdd">
        <input v-model="newTodo" placeholder="给这天加条待办，回车保存" @keyup.enter="addDayTodo" />
        <button type="button" @click="addDayTodo">＋</button>
      </div>
    </div>
  </div>
</template>
