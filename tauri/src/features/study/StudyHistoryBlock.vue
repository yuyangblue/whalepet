<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { fetchStudyState } from './api';

const state = ref<Record<string, unknown>>({});
const includeToday = ref(false);
const mode = ref<'all' | 'plan' | 'ck'>('all');
const month = ref('all');
const keyword = ref('');
const limit = ref(14);

function str(v: unknown): string {
  return String(v ?? '');
}

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}

function todayKey(): string {
  const now = (state.value.now as Record<string, unknown>) || {};
  if (str(now.date)) return str(now.date);
  const d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

function reviewItems(): Array<Record<string, unknown>> {
  const rp = state.value.reviewPlans;
  if (rp && typeof rp === 'object' && Array.isArray((rp as Record<string, unknown>).items)) {
    return (rp as Record<string, unknown>).items as Array<Record<string, unknown>>;
  }
  return [];
}

function checkins(): Array<Record<string, unknown>> {
  const v = state.value.checkinTasks;
  return Array.isArray(v) ? (v as Array<Record<string, unknown>>) : [];
}

function recFocusSec(records: unknown): number {
  let sec = 0;
  if (Array.isArray(records)) {
    for (const e of records as Array<Record<string, unknown>>) {
      if (!e || e.type !== 'focus') continue;
      const s = Number(e.sec);
      sec += isFinite(s) && s > 0 ? s : Number(e.min || 0) * 60;
    }
  }
  return Math.round(sec);
}

function fmtDur(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  if (!s) return '';
  if (s < 60) return `${s}秒`;
  const m = Math.floor(s / 60);
  return s % 60 ? `${m}分${s % 60}秒` : `${m}分钟`;
}

function fmtStamp(v: unknown): string {
  const s = str(v);
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(s) ? s.slice(5, 16).replace('T', ' ') : '';
}

interface PlanEntry {
  day: string;
  origDate: string;
  doneHm: string;
  isLate: boolean;
  isEarly: boolean;
  focusSec: number;
  stageDone: number;
  stageTotal: number;
  plan: Record<string, unknown>;
}
interface CkEntry {
  day: string;
  text: string;
  focusSec: number;
  ck: Record<string, unknown>;
}
interface DayGroup {
  day: string;
  plans: PlanEntry[];
  cks: CkEntry[];
  count: number;
}

function collect(): { groups: DayGroup[]; months: string[]; totalItems: number; totalPlans: number; totalCks: number; monthTotal: number } {
  const today = todayKey();
  const monthPrefix = today.slice(0, 7);
  const inScope = (day: string) =>
    /^\d{4}-\d{2}-\d{2}$/.test(day) && day <= today && (includeToday.value || day < today);
  const map = new Map<string, DayGroup>();
  const monthSet = new Set<string>();
  let totalPlans = 0;
  let totalCks = 0;
  let monthTotal = 0;

  const push = (day: string, plan?: PlanEntry, ck?: CkEntry) => {
    if (!map.has(day)) map.set(day, { day, plans: [], cks: [], count: 0 });
    const g = map.get(day)!;
    if (plan) g.plans.push(plan);
    if (ck) g.cks.push(ck);
  };

  for (const r of reviewItems()) {
    if (!r || !r.done) continue;
    totalPlans += 1;
    const doneAt = str(r.doneAt);
    const day = /^\d{4}-\d{2}-\d{2}/.test(doneAt)
      ? doneAt.slice(0, 10)
      : /^\d{4}-\d{2}-\d{2}$/.test(str(r.date))
        ? str(r.date)
        : today;
    if (day.startsWith(monthPrefix)) monthTotal += 1;
    if (/^\d{4}-\d{2}/.test(day)) monthSet.add(day.slice(0, 7));
    if (!inScope(day)) continue;
    const stages = Array.isArray(r.stages) ? (r.stages as Array<Record<string, unknown>>) : [];
    push(day, {
      day,
      origDate: str(r.date),
      doneHm: /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(doneAt) ? doneAt.slice(11, 16) : '',
      isLate: !!r.date && day > str(r.date),
      isEarly: !!r.date && day < str(r.date),
      focusSec: recFocusSec(r.records),
      stageDone: r.stageDone != null ? Number(r.stageDone) : stages.filter((s) => s.done).length,
      stageTotal: r.stageTotal != null ? Number(r.stageTotal) : stages.length,
      plan: r,
    });
  }

  for (const c of checkins()) {
    const days = c.days as Record<string, boolean> | undefined;
    if (!days) continue;
    const notes = (c.notes as Record<string, { text?: string; focusSec?: number }>) || {};
    for (const day of Object.keys(days)) {
      if (!days[day]) continue;
      totalCks += 1;
      if (day.startsWith(monthPrefix)) monthTotal += 1;
      if (/^\d{4}-\d{2}/.test(day)) monthSet.add(day.slice(0, 7));
      if (!inScope(day)) continue;
      const n = notes[day] || {};
      push(day, undefined, { day, text: str(n.text), focusSec: Math.max(0, Number(n.focusSec) || 0), ck: c });
    }
  }

  const groups = Array.from(map.values())
    .map((g) => {
      g.plans.sort(
        (a, b) => a.doneHm.localeCompare(b.doneHm) || Number(b.plan.priority || 0) - Number(a.plan.priority || 0),
      );
      g.cks.sort((a, b) => str(a.ck.name).localeCompare(str(b.ck.name), 'zh'));
      g.count = g.plans.length + g.cks.length;
      return g;
    })
    .sort((a, b) => b.day.localeCompare(a.day));

  return {
    groups,
    months: Array.from(monthSet).filter((m) => /^\d{4}-\d{2}$/.test(m)).sort().reverse(),
    totalItems: totalPlans + totalCks,
    totalPlans,
    totalCks,
    monthTotal,
  };
}

const data = computed(() => collect());

const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase();
  return data.value.groups
    .filter((g) => month.value === 'all' || g.day.startsWith(month.value))
    .map((g) => {
      let plans = g.plans;
      let cks = g.cks;
      if (mode.value === 'plan') cks = [];
      if (mode.value === 'ck') plans = [];
      if (q) {
        plans = plans.filter((it) =>
          [it.plan.subject, it.plan.chapter, it.plan.note, it.origDate, it.day].some((s) =>
            str(s).toLowerCase().includes(q),
          ),
        );
        cks = cks.filter((it) => [it.ck.name, it.text, it.day].some((s) => str(s).toLowerCase().includes(q)));
      }
      return { day: g.day, plans, cks, count: plans.length + cks.length };
    })
    .filter((g) => g.count > 0);
});

const shown = computed(() => filtered.value.slice(0, limit.value));
const rest = computed(() => filtered.value.length - shown.value.length);

function subjectLabel(it: PlanEntry): string {
  return [str(it.plan.subject), str(it.plan.chapter)].filter(Boolean).join(' · ') || '复习';
}

async function load() {
  try {
    const res = await fetchStudyState();
    state.value = res.state || {};
    if (month.value !== 'all' && !data.value.months.includes(month.value)) month.value = 'all';
  } catch {
    // 读取失败保持空
  }
}

onMounted(load);

defineExpose({ reload: load });
</script>

<template>
  <section class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>时光手账</h2>
        <p>往期完成的打卡与学习计划回顾册，共 {{ data.totalItems }} 枚时光印章。</p>
      </div>
    </div>
    <div class="study-inline-add">
      <span class="reminder-count">完成计划 {{ data.totalPlans }}</span>
      <span class="reminder-count">打卡盖章 {{ data.totalCks }}</span>
      <span class="reminder-count">本月 {{ data.monthTotal }} 件</span>
    </div>
    <div class="study-inline-add" style="margin-top: 6px">
      <button type="button" class="mini-btn" :style="mode === 'all' ? 'font-weight:700' : ''" @click="mode = 'all'">全部</button>
      <button type="button" class="mini-btn" :style="mode === 'plan' ? 'font-weight:700' : ''" @click="mode = 'plan'">只看计划</button>
      <button type="button" class="mini-btn" :style="mode === 'ck' ? 'font-weight:700' : ''" @click="mode = 'ck'">只看打卡</button>
      <label class="muted" style="display: flex; align-items: center; gap: 4px">
        <input v-model="includeToday" type="checkbox" /> 包含今天
      </label>
      <input v-model="keyword" placeholder="搜科目/章节/打卡名…" style="max-width: 200px" />
    </div>
    <div class="study-inline-add" style="margin-top: 6px">
      <span class="muted">月份</span>
      <button type="button" class="mini-btn" :style="month === 'all' ? 'font-weight:700' : ''" @click="month = 'all'">全部</button>
      <button
        v-for="m in data.months"
        :key="m"
        type="button"
        class="mini-btn"
        :style="month === m ? 'font-weight:700' : ''"
        @click="month = m"
      >
        {{ m.replace('-', '.') }}
      </button>
    </div>

    <div v-if="!shown.length" class="empty-state">
      {{ data.totalItems ? '这一页暂时没有匹配的记录' : '这本时光手账还没盖下第一枚章呢' }}
    </div>
    <div v-for="g in shown" :key="g.day" class="hs-day" style="margin-top: 10px; border-top: 1px dashed var(--line, #444); padding-top: 8px">
      <div style="display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap">
        <b>{{ g.day }}</b>
        <span class="reminder-count">{{ g.count }} 项完成</span>
      </div>
      <div v-if="g.cks.length" style="margin-top: 4px">
        <small class="muted">打卡集章</small>
        <div v-for="(it, i) in g.cks" :key="'ck' + i" class="muted" style="font-size: 12px">
          ⬤ {{ str(it.ck.name) }}<span v-if="it.focusSec"> · 专注 {{ fmtDur(it.focusSec) }}</span>
          <span v-if="it.text"> · {{ it.text }}</span>
        </div>
      </div>
      <div v-if="g.plans.length" style="margin-top: 4px">
        <small class="muted">完成的计划</small>
        <div v-for="(it, i) in g.plans" :key="'pl' + i" class="muted" style="font-size: 12px">
          ▸ {{ subjectLabel(it) }}
          <span v-if="it.stageTotal"> · 小阶段 {{ it.stageDone }}/{{ it.stageTotal }}</span>
          <span v-if="it.focusSec"> · 专注 {{ fmtDur(it.focusSec) }}</span>
          <span v-if="it.isLate"> · 补做</span><span v-else-if="it.isEarly"> · 提前</span>
          <span v-if="it.doneHm"> · 完成于 {{ it.doneHm }}</span>
          <span v-if="it.plan.note"> · {{ str(it.plan.note) }}</span>
        </div>
      </div>
    </div>
    <div v-if="rest > 0" class="study-inline-add" style="margin-top: 8px">
      <button type="button" class="mini-btn" @click="limit += 14">加载更早的手账页（还有 {{ rest }} 天）</button>
    </div>
  </section>
</template>
