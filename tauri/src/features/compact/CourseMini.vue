<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { courseDelete, fetchStudyState } from '../study/api';
import { invoke } from '@tauri-apps/api/core';

const courses = ref<Array<Record<string, unknown>>>([]);
const week1 = ref('');
const currentWeek = ref<number | null>(null);
const term = ref('');
const viewWeek = ref<number | null>(null);

const dayCols = [1, 2, 3, 4, 5, 6, 7];
const dayNames: Record<number, string> = { 1: '周一', 2: '周二', 3: '周三', 4: '周四', 5: '周五', 6: '周六', 7: '周日' };

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function localToday(): string {
  const d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

function courseActiveInWeek(c: Record<string, unknown>, week: number | null): boolean {
  if (week == null) return true;
  const ws = Array.isArray(c.weeks) ? (c.weeks as unknown[]).map(Number).filter((x) => x >= 1) : [];
  if (!ws.length) return true;
  return ws.indexOf(Number(week)) >= 0;
}

const effectiveWeek = computed<number | null>(() => {
  if (!week1.value) return null;
  return viewWeek.value ?? currentWeek.value ?? 1;
});
const maxWeek = computed(() => {
  const mc = courses.value.reduce((m, c) => {
    const ws = Array.isArray(c.weeks) ? (c.weeks as unknown[]).map(Number) : [];
    return Math.max(m, ws.length ? Math.max(...ws) : 0);
  }, 0);
  return Math.min(30, Math.max(18, mc, currentWeek.value || 0));
});
const activeCourses = computed(() =>
  courses.value.filter((c) => !c.tba && c.start && courseActiveInWeek(c, effectiveWeek.value)),
);
const tbaCourses = computed(() => courses.value.filter((c) => c.tba || !c.start));

function mondayOfWeek(): Date | null {
  if (!week1.value) return null;
  const m = new Date(`${week1.value.slice(0, 10)}T00:00:00`);
  if (isNaN(m.getTime())) return null;
  m.setDate(m.getDate() + 7 * (Number(effectiveWeek.value ?? 1) - 1));
  return m;
}
function dateStr(day: number): string {
  const mon = mondayOfWeek();
  if (!mon) return '';
  const d = new Date(mon);
  d.setDate(mon.getDate() + (day - 1));
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
function dayDate(day: number): string {
  const s = dateStr(day);
  return s ? s.slice(5) : '';
}
function isToday(day: number): boolean {
  const s = dateStr(day);
  return !!s && s === localToday();
}
const rangeText = computed(() => {
  const mon = mondayOfWeek();
  if (!mon) return term.value || '本周';
  const sun = new Date(mon);
  sun.setDate(mon.getDate() + 6);
  const f = (d: Date) => `${d.getMonth() + 1}.${pad2(d.getDate())}`;
  return `${f(mon)} – ${f(sun)}`;
});
function coursesOfDay(day: number): Array<Record<string, unknown>> {
  return activeCourses.value
    .filter((c) => Number(c.day) === day)
    .sort((a, b) => String(a.start ?? '').localeCompare(String(b.start ?? '')));
}
function dayHasToday(): boolean {
  return dayCols.some((d) => isToday(d));
}

async function load() {
  try {
    const res = await fetchStudyState();
    const state = res.state || {};
    courses.value = (state.courses as Array<Record<string, unknown>>) || [];
    week1.value = String(state.week1 ?? '');
    currentWeek.value = state.currentWeek != null ? Number(state.currentWeek) : null;
    term.value = String(state.term ?? '');
  } catch {
    // 读取失败保持空
  }
}
function prevWeek() {
  const w = effectiveWeek.value ?? 1;
  if (w > 1) viewWeek.value = w - 1;
}
function nextWeek() {
  const w = effectiveWeek.value ?? 1;
  if (w < maxWeek.value) viewWeek.value = w + 1;
}
function goNow() {
  viewWeek.value = currentWeek.value;
}
async function removeCourse(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  try {
    await courseDelete(id);
    await load();
  } catch {
    // 删除失败静默
  }
}
async function goStudy() {
  try {
    await invoke('open_study_view', { view: 'plan' });
  } catch {
    try {
      await invoke('open_study');
    } catch {
      return;
    }
  }
  try {
    await invoke('hide_compact_panel');
  } catch {
    // 面板已隐藏则忽略
  }
}

onMounted(load);
defineExpose({ reload: load });
</script>

<template>
  <div class="course-mini">
    <div v-if="week1" class="cm-head">
      <button type="button" :disabled="(effectiveWeek ?? 1) <= 1" @click="prevWeek">‹</button>
      <b>第 {{ effectiveWeek }} 周{{ effectiveWeek === currentWeek ? '（本周）' : '' }}</b>
      <button type="button" :disabled="(effectiveWeek ?? 1) >= maxWeek" @click="nextWeek">›</button>
      <button v-if="effectiveWeek !== currentWeek" type="button" class="now" @click="goNow">本周</button>
    </div>
    <div class="cm-range">{{ rangeText }}<span v-if="term"> · {{ term }}</span></div>

    <div class="cm-days">
      <div v-for="d in dayCols" :key="d" class="cm-day" :class="{ today: isToday(d) }">
        <div class="cm-daylabel">
          <b>{{ dayNames[d] }}</b>
          <span v-if="week1">{{ dayDate(d) }}</span>
          <i v-if="isToday(d)">今天</i>
        </div>
        <div class="cm-courses">
          <div v-for="c in coursesOfDay(d)" :key="String(c.id)" class="cm-course">
            <span class="cm-time">{{ String(c.start ?? '') }}{{ c.end ? '–' + String(c.end) : '' }}</span>
            <span class="cm-name">{{ String(c.name ?? '') }}<small v-if="c.place"> · {{ String(c.place) }}</small></span>
            <button type="button" class="cm-del" @click="removeCourse(c)">×</button>
          </div>
          <span v-if="!coursesOfDay(d).length" class="cm-rest">· 没课</span>
        </div>
      </div>
    </div>
    <div v-if="tbaCourses.length" class="cm-tba">
      待安排：{{ tbaCourses.slice(0, 6).map((c) => String(c.name ?? '')).join('、') }}{{ tbaCourses.length > 6 ? ' 等' : '' }}
    </div>
    <button type="button" class="cm-add" @click="goStudy">在完整课表里查看 / 加课 ›</button>
  </div>
</template>

<style scoped>
.course-mini { display: flex; flex-direction: column; height: 100%; min-height: 0; gap: 6px; }
.cm-head { display: flex; align-items: center; gap: 6px; }
.cm-head b { flex: 1; text-align: center; font-size: 12.5px; color: #2c498b; }
.cm-head button { border: 1px solid rgba(40,106,132,.16); background: rgba(255,255,255,.7); color: #507184; border-radius: 7px; cursor: pointer; font: inherit; font-size: 13px; padding: 2px 8px; }
.cm-head button:disabled { opacity: .4; cursor: not-allowed; }
.cm-head button.now { font-size: 11px; color: #3e9e78; border-color: #a8e0d0; }
.cm-range { font-size: 10.5px; color: #8491b1; text-align: center; }
.cm-days { flex: 1; overflow-y: auto; min-height: 0; display: flex; flex-direction: column; gap: 4px; }
.cm-day { display: flex; gap: 8px; padding: 5px 6px; border-radius: 9px; border: 1px solid transparent; }
.cm-day.today { background: rgba(110,138,212,.1); border-color: #a8d8f0; }
.cm-daylabel { flex: 0 0 58px; display: flex; flex-direction: column; align-items: flex-start; line-height: 1.2; }
.cm-daylabel b { font-size: 12px; color: #2f5e70; }
.cm-daylabel span { font-size: 10px; color: #8491b1; }
.cm-daylabel i { font-style: normal; font-size: 9px; color: #fff; background: #6e8ad4; border-radius: 6px; padding: 0 5px; margin-top: 2px; }
.cm-courses { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 4px; }
.cm-course { display: flex; align-items: center; gap: 6px; background: #fff; border: 1px solid rgba(59,94,168,.12); border-radius: 8px; padding: 5px 7px; font-size: 11.5px; }
.cm-time { color: #d96d85; font-size: 10.5px; flex: none; }
.cm-name { flex: 1; min-width: 0; color: #243a63; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cm-name small { color: #8491b1; }
.cm-del { border: 0; background: transparent; color: #d3d3db; font-size: 13px; cursor: pointer; }
.cm-rest { font-size: 11px; color: #b5bed0; }
.cm-tba { font-size: 10.5px; color: #8491b1; }
.cm-add { border: 0; border-radius: 999px; padding: 7px; background: linear-gradient(135deg,#6e8ad4,#3b5ea8); color: #fff; font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; }
</style>
