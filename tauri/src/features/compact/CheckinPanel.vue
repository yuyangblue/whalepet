<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { checkinAdd, checkinDelete, checkinMark, fetchStudyCheckins } from '../study/api';
import { fetchPetStatus } from '../pet/api';
import CheckinDetail from '../checkin/CheckinDetail.vue';
import './compact-checkin.css';

const tasks = ref<Array<Record<string, unknown>>>([]);
const status = ref<Record<string, unknown> | null>(null);
const newName = ref('');
const busy = ref(false);

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function ymd(d: Date): string {
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
const today = ref(ymd(new Date()));

function daysOf(t: Record<string, unknown>): Record<string, boolean> {
  const v = t.days;
  return v && typeof v === 'object' ? (v as Record<string, boolean>) : {};
}
function datesOf(t: Record<string, unknown>): string[] {
  const days = daysOf(t);
  return Object.keys(days).filter((d) => days[d]);
}
function doneDay(t: Record<string, unknown>, day: string): boolean {
  return Boolean(daysOf(t)[day]);
}
function monthCount(t: Record<string, unknown>): number {
  const m = today.value.slice(0, 7);
  return datesOf(t).filter((d) => d.slice(0, 7) === m).length;
}
function streakOf(t: Record<string, unknown>): number {
  return Number(t.streak || 0);
}
interface StripDot {
  ds: string;
  on: boolean;
  miss: boolean;
  isToday: boolean;
}
function stripOf(t: Record<string, unknown>): StripDot[] {
  const out: StripDot[] = [];
  const cur = new Date();
  cur.setHours(0, 0, 0, 0);
  cur.setDate(cur.getDate() - 13);
  const since = String(t.since || '');
  for (let i = 0; i < 14; i++) {
    const ds = ymd(cur);
    const on = doneDay(t, ds);
    out.push({ ds, on, miss: !on && ds >= since && ds < today.value, isToday: ds === today.value });
    cur.setDate(cur.getDate() + 1);
  }
  return out;
}

const totals = computed(() => {
  let total = 0;
  let best = 0;
  let todayDone = 0;
  let monthTotal = 0;
  for (const t of tasks.value) {
    total += datesOf(t).length;
    best = Math.max(best, streakOf(t));
    monthTotal += monthCount(t);
    if (doneDay(t, today.value)) todayDone += 1;
  }
  return { total, best, todayDone, monthTotal, count: tasks.value.length };
});
const allDone = computed(() => totals.value.count > 0 && totals.value.todayDone === totals.value.count);
const leftCount = computed(() => totals.value.count - totals.value.todayDone);

const bond = computed(() => {
  const state = (status.value?.state as Record<string, unknown>) || {};
  const aff = (state.affinity as Record<string, unknown>) || {};
  const mood = (state.mood as Record<string, unknown>) || {};
  const level = String(aff.level || '初识');
  const fill = Math.max(0, Math.min(100, Number(aff.value ?? aff.score ?? aff.percent ?? aff.ratio ?? 0) || 0));
  const tone = String(mood.tone || mood.key || '');
  return { level, fill, moodLabel: String(mood.label || '平静'), tone };
});
const heartClass = computed(() => (bond.value.fill >= 60 ? 'hot' : bond.value.fill >= 30 ? 'warm' : ''));
const moodClass = computed(() => (bond.value.tone === 'warm' ? 'warm' : bond.value.tone === 'cool' ? 'cool' : bond.value.tone === 'low' ? 'low' : ''));

async function load() {
  const results = await Promise.allSettled([fetchStudyCheckins(), fetchPetStatus()]);
  if (results[0].status === 'fulfilled') tasks.value = results[0].value.items || [];
  if (results[1].status === 'fulfilled') status.value = results[1].value as unknown as Record<string, unknown>;
  today.value = ymd(new Date());
}

async function toggleToday(t: Record<string, unknown>) {
  if (busy.value) return;
  const id = String(t.id ?? '');
  if (!id) return;
  busy.value = true;
  try {
    await checkinMark(id, undefined, { done: !doneDay(t, today.value) });
    await load();
  } catch {
    // 打卡失败静默，用户可重试
  } finally {
    busy.value = false;
  }
}

async function checkinAll() {
  if (busy.value) return;
  const pending = tasks.value.filter((t) => !doneDay(t, today.value) && t.id);
  if (!pending.length) return;
  busy.value = true;
  try {
    for (const t of pending) {
      try {
        await checkinMark(String(t.id), undefined, { done: true });
      } catch {
        // 单条失败继续
      }
    }
    await load();
  } finally {
    busy.value = false;
  }
}

async function toggleDay(t: Record<string, unknown>, ds: string) {
  if (busy.value || ds > today.value) return;
  const id = String(t.id ?? '');
  if (!id) return;
  busy.value = true;
  try {
    await checkinMark(id, undefined, { date: ds, done: !doneDay(t, ds) });
    await load();
  } catch {
    // 补卡失败静默
  } finally {
    busy.value = false;
  }
}

async function addTask() {
  const name = newName.value.trim();
  if (!name) return;
  try {
    await checkinAdd(name);
    newName.value = '';
    await load();
  } catch {
    // 添加失败静默
  }
}

async function removeTask(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  if (!id) return;
  try {
    await checkinDelete(id);
    await load();
  } catch {
    // 删除失败静默
  }
}

onMounted(load);

const selectedId = ref('');
const selectedTask = computed<Record<string, unknown> | null>(
  () => tasks.value.find((t) => String(t.id ?? '') === selectedId.value) || null,
);
function openDetail(t: Record<string, unknown>) {
  selectedId.value = String(t.id ?? '');
}
function planInfo(t: Record<string, unknown>): { total: number; done: number } {
  const plan = Array.isArray(t.plan) ? t.plan : [];
  const planDays = t.planDays && typeof t.planDays === 'object' ? (t.planDays as Record<string, unknown>) : {};
  const ids = Array.isArray(planDays[today.value]) ? (planDays[today.value] as unknown[]).map(String) : [];
  const total = plan.length;
  const done = total ? Math.min(total, ids.length) : 0;
  return { total, done };
}
async function onDetailChanged() {
  await load();
}

defineExpose({ reload: load });
</script>

<template>
  <div v-if="selectedTask" class="cd-host">
    <CheckinDetail :task="selectedTask" @back="selectedId = ''" @changed="onDetailChanged" />
  </div>
  <div v-else class="ckpage">
    <div id="ckBond">
      <span id="bondHeart" :class="heartClass">♡</span>
      <div class="bondMain">
        <div class="bondLine">
          <b>{{ bond.level }}</b>
          <span>{{ bond.moodLabel }} · {{ bond.level }}</span>
        </div>
        <div class="bondBar"><i :style="{ width: bond.fill + '%' }"></i></div>
        <div id="moodChip"><i :class="moodClass"></i><span>今天：{{ bond.moodLabel }} · {{ bond.level }}</span></div>
      </div>
    </div>

    <div id="ckHero">
      <button id="ckToday" type="button" :class="{ done: allDone }" :disabled="busy || allDone" @click="checkinAll">
        {{ allDone ? '✓ 今天全部打完啦' : '○ 一键打卡（还差 ' + leftCount + ' 项）' }}
      </button>
      <div class="cknums">
        <div><b>{{ totals.best }}</b><span>最长连续</span></div>
        <div><b>{{ totals.total }}</b><span>累计打卡</span></div>
        <div><b>{{ totals.monthTotal }}</b><span>本月打卡</span></div>
      </div>
    </div>

    <div id="ckTasks">
      <div v-if="!tasks.length" class="empty">还没有打卡任务 · 下面加一个</div>
      <div v-for="t in tasks" :key="String(t.id)" class="cktask">
        <div class="ckrow">
          <b class="ck-open" title="点开按计划打卡" @click="openDetail(t)">{{ String(t.name ?? '') }} ›</b>
          <span class="mini-stat">连续 {{ streakOf(t) }} · 共 {{ datesOf(t).length }} · 月 {{ monthCount(t) }}</span>
          <button class="x" type="button" title="删除任务" @click="removeTask(t)">×</button>
        </div>
        <button type="button" class="ck-planline" @click="openDetail(t)">
          <template v-if="planInfo(t).total">计划 {{ planInfo(t).total }} 步 · 今天已完成 {{ planInfo(t).done }}/{{ planInfo(t).total }}</template>
          <template v-else>还没订计划 · 点进去排步骤</template>
        </button>
        <div class="ckstrip">
          <i
            v-for="dot in stripOf(t)"
            :key="dot.ds"
            class="dot"
            :class="{ on: dot.on, miss: dot.miss, today: dot.isToday }"
            :title="dot.ds"
            @click="toggleDay(t, dot.ds)"
          ></i>
        </div>
        <button class="ckbtn" :class="{ done: doneDay(t, today) }" type="button" @click="toggleToday(t)">
          {{ doneDay(t, today) ? '✓ 今天已打卡（取消）' : '○ 今天打卡' }}
        </button>
      </div>
    </div>

    <div class="addrow">
      <input v-model="newName" maxlength="16" placeholder="新打卡任务（如：背单词）" @keyup.enter="addTask" />
      <button type="button" @click="addTask">＋</button>
    </div>
  </div>
</template>
