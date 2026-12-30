<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { courseAdd, courseDelete, fetchStudyState } from './api';
import {
  jwglClose,
  jwglEval,
  jwglImport,
  jwglOpen,
  jwglResultScript,
  jwglScripts,
  jwglSetState,
  jwglStatus,
} from './jwgl';

const courses = ref<Array<Record<string, unknown>>>([]);
const week1 = ref('');
const currentWeek = ref<number | null>(null);
const term = ref('');
const viewWeek = ref<number | null>(null);
const newName = ref('');
const newDay = ref('1');
const newStart = ref('08:00');
const newEnd = ref('');
const newWeeks = ref('');
const newPlace = ref('');
const msg = ref('');
const err = ref('');

const dayCols = [1, 2, 3, 4, 5, 6, 7];
const dayNames: Record<number, string> = { 1: '周一', 2: '周二', 3: '周三', 4: '周四', 5: '周五', 6: '周六', 7: '周日' };

function localToday(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function weekOfDate(w1: string, ds: string): number | null {
  if (!w1 || !ds) return null;
  const a = new Date(`${w1.slice(0, 10)}T00:00:00`);
  const b = new Date(`${ds.slice(0, 10)}T00:00:00`);
  if (isNaN(a.getTime()) || isNaN(b.getTime())) return null;
  const n = Math.floor((b.getTime() - a.getTime()) / 86400000 / 7) + 1;
  return n >= 1 && n <= 30 ? n : null;
}

function parseWeekTextInput(text: string): number[] | null {
  let s = String(text == null ? '' : text).trim();
  if (!s) return [];
  if (s.indexOf('全周') >= 0 || s.indexOf('每周') >= 0) return [];
  s = s.replace(/[，、；;]/g, ',').replace(/[～~—–]/g, '-').replace(/\s+/g, '');
  const odd = s.indexOf('单') >= 0;
  const even = s.indexOf('双') >= 0 && !odd;
  s = s.replace(/[周第()（）单双]/g, '').replace(/星期/g, '');
  if (!s) return [];
  const out = new Set<number>();
  let bad = false;
  s.split(',').forEach((part) => {
    if (!part) return;
    const m = part.match(/^(\d+)-(\d+)$/);
    if (m) {
      let a = Number(m[1]);
      let b = Number(m[2]);
      if (b < a) {
        const t = a;
        a = b;
        b = t;
      }
      for (let w = a; w <= Math.min(b, 30); w++) if (w >= 1) out.add(w);
    } else if (/^\d+$/.test(part)) {
      const w = Number(part);
      if (w >= 1 && w <= 30) out.add(w);
    } else {
      bad = true;
    }
  });
  if (bad) return null;
  let arr = Array.from(out).sort((a, b) => a - b);
  if (odd) arr = arr.filter((w) => w % 2 === 1);
  else if (even) arr = arr.filter((w) => w % 2 === 0);
  return arr.length ? arr : null;
}

function fmtWeeksLabel(ws: unknown): string {
  const arr = Array.from(new Set((Array.isArray(ws) ? ws : []).map(Number).filter((x) => x >= 1 && x <= 30))).sort(
    (a, b) => a - b,
  );
  if (!arr.length) return '';
  const parts: string[] = [];
  let a = arr[0];
  let p = arr[0];
  arr
    .slice(1)
    .concat([null as unknown as number])
    .forEach((n) => {
      if (n !== null && n === p + 1) {
        p = n;
        return;
      }
      parts.push(a === p ? String(a) : `${a}-${p}`);
      if (n !== null) a = p = n;
    });
  return parts.join(',') + '周';
}

function courseWeekText(c: Record<string, unknown>): string {
  const raw = String(c.rawWeek ?? c.weekText ?? '').trim();
  if (raw) return /周/.test(raw) ? raw : raw + '周';
  return fmtWeeksLabel(c.weeks) || '每周';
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
  const wk = effectiveWeek.value ?? 1;
  m.setDate(m.getDate() + 7 * (Number(wk) - 1));
  return m;
}

function dayDate(day: number): string {
  const mon = mondayOfWeek();
  if (!mon) return '';
  const d = new Date(mon);
  d.setDate(mon.getDate() + (day - 1));
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${mm}-${dd}`;
}

function coursesOfDay(day: number): Array<Record<string, unknown>> {
  return activeCourses.value
    .filter((c) => Number(c.day) === day)
    .sort((a, b) => String(a.start ?? '').localeCompare(String(b.start ?? '')));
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

async function addCourse() {
  const name = newName.value.trim();
  const start = newStart.value.trim();
  const day = Number(newDay.value);
  if (!name || !start || !day) return;
  err.value = '';
  msg.value = '';
  const weeksText = newWeeks.value.trim();
  const weeks = parseWeekTextInput(weeksText);
  if (weeks === null) {
    err.value = '周次格式不对，如 1-8周、1-4,6-8周 或 单周';
    return;
  }
  try {
    await courseAdd(name, day, start, newPlace.value.trim(), {
      end: newEnd.value.trim(),
      weeks: weeks || undefined,
      rawWeek: weeksText || undefined,
    });
    newName.value = '';
    newEnd.value = '';
    newWeeks.value = '';
    newPlace.value = '';
    msg.value = '加课成功';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '添加课程失败';
  }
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

const jwglBusy = ref(false);
const jwglTip = ref('');

async function openJwgl() {
  if (jwglBusy.value) return;
  jwglBusy.value = true;
  jwglTip.value = '正在打开教务登录窗…';
  try {
    const scripts = await jwglScripts();
    await jwglOpen(scripts.kbUrls[0] || scripts.home);
    await jwglSetState('waiting', '请在教务窗口登录并点「查询」课表，再点「抓取课表」');
    jwglTip.value = '登录并查询课表后，点「抓取课表」导入';
  } catch (e) {
    jwglTip.value = `打开失败：${e instanceof Error ? e.message : String(e)}`;
    await jwglSetState('error', jwglTip.value).catch(() => null);
  } finally {
    jwglBusy.value = false;
  }
}

async function grabJwgl() {
  if (jwglBusy.value) return;
  jwglBusy.value = true;
  jwglTip.value = '正在读表…';
  try {
    const scripts = await jwglScripts();
    await jwglSetState('querying', '尝试点击教务页「查询」');
    await jwglEval(scripts.queryJs).catch(() => '');
    await jwglSetState('scraping', '正在解析课表');
    const raw = await jwglEval(jwglResultScript(scripts.scrapeJs));
    let payload: Record<string, unknown> = {};
    try {
      payload = JSON.parse(raw || '{}');
    } catch {
      throw new Error('读表结果不是合法 JSON，请确认课表已查询出来');
    }
    const res = await jwglImport(payload, true);
    if (!res?.ok) {
      throw new Error(res?.err || '没有读到课程');
    }
    jwglTip.value = `已导入 ${res.imported ?? 0} 门课程${res.term ? `（${res.term}）` : ''}`;
    await load();
  } catch (e) {
    jwglTip.value = `抓取失败：${e instanceof Error ? e.message : String(e)}`;
    await jwglSetState('error', jwglTip.value).catch(() => null);
  } finally {
    jwglBusy.value = false;
  }
}

async function closeJwgl() {
  await jwglClose().catch(() => null);
  jwglTip.value = '教务登录窗已关闭';
  await jwglStatus().catch(() => null);
}

onMounted(() => {
  load();
  jwglStatus().then((s) => {
    if (s?.state && s.state !== 'idle') jwglTip.value = s.msg || '';
  }).catch(() => null);
});

defineExpose({ reload: load });
</script>

<template>
  <section class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>课表{{ effectiveWeek != null ? ` · 第 ${effectiveWeek} 周` : '' }}</h2>
        <p>{{ term ? term + ' · ' : '' }}{{ effectiveWeek != null ? (effectiveWeek === currentWeek ? '本周' : '查看周次') + ' ' : '' }}{{ activeCourses.length }} 门{{ tbaCourses.length ? ` · 另 ${tbaCourses.length} 门待安排` : '' }}。</p>
      </div>
    </div>
    <div v-if="week1" class="study-inline-add">
      <button type="button" class="mini-btn" :disabled="(effectiveWeek ?? 1) <= 1" @click="prevWeek">上一周</button>
      <select :value="effectiveWeek ?? 1" style="width: auto" @change="viewWeek = Number(($event.target as HTMLSelectElement).value)">
        <option v-for="w in maxWeek" :key="w" :value="w">第 {{ w }} 周{{ w === currentWeek ? '（本周）' : '' }}</option>
      </select>
      <button type="button" class="mini-btn" :disabled="(effectiveWeek ?? 1) >= maxWeek" @click="nextWeek">下一周</button>
      <button type="button" class="mini-btn" :disabled="effectiveWeek === currentWeek" @click="goNow">回到本周</button>
    </div>
    <div class="study-inline-add" style="margin-top: 8px">
      <input v-model="newName" placeholder="课程名" />
      <select v-model="newDay" style="width: auto">
        <option v-for="d in dayCols" :key="d" :value="String(d)">{{ dayNames[d] }}</option>
      </select>
      <input v-model="newStart" type="time" style="max-width: 100px" />
      <input v-model="newEnd" type="time" style="max-width: 100px" />
      <input v-model="newWeeks" placeholder="周次(如 1-8周)" style="max-width: 130px" />
      <input v-model="newPlace" placeholder="地点" style="max-width: 110px" />
      <button type="button" class="mini-btn" @click="addCourse">加课</button>
    </div>
    <div class="study-inline-add" style="margin-top: 8px">
      <button type="button" class="mini-btn" :disabled="jwglBusy" @click="openJwgl">教务自动导入</button>
      <button type="button" class="mini-btn" :disabled="jwglBusy" @click="grabJwgl">抓取课表</button>
      <button type="button" class="mini-btn" @click="closeJwgl">关闭教务窗</button>
      <span v-if="jwglTip" class="muted" style="font-size: 12px">{{ jwglTip }}</span>
    </div>
    <p v-if="msg" class="write-ok">{{ msg }}</p>
    <p v-if="err" class="inline-error">{{ err }}</p>

    <div class="co-week-board" style="display: flex; gap: 6px; overflow-x: auto; margin-top: 10px">
      <div v-for="d in dayCols" :key="d" class="co-col" style="flex: 1 0 130px; min-width: 130px">
        <div class="co-col-head" style="font-weight: 700; padding: 4px 0; border-bottom: 1px solid var(--line, #444); text-align: center">
          {{ dayNames[d] }}<span v-if="week1" class="muted" style="font-size: 11px"> {{ dayDate(d) }}</span>
        </div>
        <div v-if="!coursesOfDay(d).length" class="muted" style="font-size: 12px; text-align: center; padding: 8px 0">—</div>
        <div
          v-for="c in coursesOfDay(d)"
          :key="String(c.id)"
          class="co-card"
          style="border: 1px solid var(--line, #444); border-radius: 6px; padding: 6px; margin-top: 6px; font-size: 12px"
        >
          <div style="display: flex; justify-content: space-between; gap: 4px">
            <b>{{ String(c.name ?? '') }}</b>
            <button type="button" class="mini-btn" @click="removeCourse(c)">删</button>
          </div>
          <div class="muted">{{ String(c.start ?? '') }}{{ c.end ? '–' + String(c.end) : '' }}</div>
          <div v-if="c.place" class="muted">{{ String(c.place) }}</div>
          <div class="reminder-count">{{ courseWeekText(c) }}</div>
        </div>
      </div>
    </div>
    <p v-if="!courses.length" class="empty-state">课表是空的，加一门课吧。</p>
    <p v-if="tbaCourses.length" class="muted" style="font-size: 12px; margin-top: 8px">
      待安排（{{ tbaCourses.length }}）：{{ tbaCourses.slice(0, 8).map((c) => String(c.name ?? '')).join('、') }}{{ tbaCourses.length > 8 ? ' 等' : '' }}
    </p>
  </section>
</template>
