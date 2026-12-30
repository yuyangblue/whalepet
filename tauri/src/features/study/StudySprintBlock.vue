<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { sprintCheck, sprintDay, sprintReport, sprintStart } from './api';
import type { SprintReport } from './api';

const report = ref<SprintReport | null>(null);
const loading = ref(true);
const msg = ref('');
const err = ref('');
const newTitle = ref('');
const newStart = ref('');
const newEnd = ref('');
const newDaily = ref('');
const newWhy = ref('');
const planText = ref('');
const noteText = ref('');
const busy = ref(false);

function localDay(): string {
  const d = new Date();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${d.getFullYear()}-${month}-${day}`;
}

function str(v: unknown): string {
  return String(v ?? '');
}

function doneLabel(done: number | undefined): string {
  if (done === 1) return '已打卡';
  if (done === 0) return '没做';
  return '未记录';
}

async function load() {
  loading.value = true;
  try {
    const res = await sprintReport();
    report.value = (res.data as SprintReport | null) || null;
  } catch {
    report.value = null;
  } finally {
    loading.value = false;
  }
}

async function startSprint() {
  const title = newTitle.value.trim();
  const start = newStart.value.trim() || localDay();
  const end = newEnd.value.trim();
  if (!title || !end) {
    err.value = '小计划要有名字和结束日期';
    return;
  }
  err.value = '';
  msg.value = '';
  busy.value = true;
  try {
    const res = await sprintStart(title, start, end, newDaily.value.trim(), newWhy.value.trim());
    if (!res.ok) throw new Error(res.err || '立小计划失败');
    msg.value = res.summary || '小计划立好了';
    newTitle.value = '';
    newEnd.value = '';
    newDaily.value = '';
    newWhy.value = '';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '立小计划失败';
  } finally {
    busy.value = false;
  }
}

async function checkToday() {
  if (!report.value) return;
  err.value = '';
  msg.value = '';
  busy.value = true;
  try {
    const res = await sprintCheck(report.value.id);
    if (!res.ok) throw new Error(res.err || '打卡失败');
    msg.value = res.summary || '已打卡';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '打卡失败';
  } finally {
    busy.value = false;
  }
}

async function markMiss() {
  if (!report.value) return;
  err.value = '';
  msg.value = '';
  busy.value = true;
  try {
    const res = await sprintDay(report.value.id, { done: 0 });
    if (!res.ok) throw new Error(res.err || '操作失败');
    msg.value = res.summary || '已记录';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '操作失败';
  } finally {
    busy.value = false;
  }
}

async function saveNote() {
  if (!report.value) return;
  err.value = '';
  msg.value = '';
  busy.value = true;
  try {
    const res = await sprintDay(report.value.id, { plan: planText.value.trim(), note: noteText.value.trim() });
    if (!res.ok) throw new Error(res.err || '保存失败');
    msg.value = res.summary || '已保存';
    planText.value = '';
    noteText.value = '';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '保存失败';
  } finally {
    busy.value = false;
  }
}

onMounted(() => {
  newStart.value = localDay();
  void load();
});

defineExpose({ reload: load });
</script>

<template>
  <section class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>小计划 · 周报</h2>
        <p>给自己立一个短冲刺，每天打卡推进，随时看进度与连续天数。</p>
      </div>
    </div>
    <p v-if="loading" class="muted">读取中…</p>
    <template v-else>
      <div v-if="report" class="sprint-board">
        <div style="display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap">
          <b>{{ str(report.title) }}</b>
          <span class="reminder-count">第 {{ report.dayIndex }}/{{ report.totalDays }} 天</span>
          <span class="reminder-count">已打 {{ report.doneDays }} 天</span>
          <span class="reminder-count">连打 {{ report.streak }} 天</span>
          <span class="reminder-count">剩 {{ report.remainingDays }} 天</span>
          <span v-if="report.status === 'done'" class="reminder-count">已结束</span>
        </div>
        <div class="muted" style="font-size: 12px">{{ str(report.start) }} → {{ str(report.end) }}<span v-if="report.daily"> · 每天 {{ str(report.daily) }}</span></div>
        <div v-if="report.why" class="muted" style="font-size: 12px">为什么：{{ str(report.why) }}</div>
        <div class="todo-row-actions" style="margin-top: 6px">
          <span class="reminder-count">今天：{{ doneLabel(report.todayDone) }}</span>
          <button type="button" class="mini-btn" :disabled="busy" @click="checkToday">今日打卡</button>
          <button type="button" class="mini-btn" :disabled="busy" @click="markMiss">记没做</button>
        </div>
        <div class="study-inline-add" style="margin-top: 6px">
          <input v-model="planText" placeholder="今天的计划(可选)" />
          <input v-model="noteText" placeholder="备注(可选)" />
          <button type="button" class="mini-btn" :disabled="busy" @click="saveNote">保存今日记录</button>
        </div>
        <div v-if="report.logs && report.logs.length" class="sprint-logs" style="margin-top: 8px">
          <small class="muted">每日记录</small>
          <div v-for="(row, i) in report.logs" :key="i" class="muted" style="font-size: 12px">
            {{ str(row.day) }} · {{ doneLabel(row.done) }}
            <span v-if="row.plan"> · 计划 {{ str(row.plan) }}</span>
            <span v-if="row.note"> · {{ str(row.note) }}</span>
          </div>
        </div>
      </div>
      <p v-else class="empty-state">还没有进行中的小计划，在下面立一个吧。</p>

      <div class="sprint-new" style="margin-top: 10px; border-top: 1px dashed var(--line, #444); padding-top: 8px">
        <b>立个小计划</b>
        <div class="study-inline-add" style="margin-top: 6px">
          <input v-model="newTitle" placeholder="如 三周过完离散" />
          <input v-model="newStart" type="date" style="max-width: 150px" />
          <input v-model="newEnd" type="date" style="max-width: 150px" />
        </div>
        <div class="study-inline-add" style="margin-top: 6px">
          <input v-model="newDaily" placeholder="每天做什么(可选)" />
          <input v-model="newWhy" placeholder="为什么(可选)" />
          <button type="button" class="mini-btn" :disabled="busy" @click="startSprint">立计划</button>
        </div>
      </div>
    </template>
    <p v-if="msg" class="write-ok">{{ msg }}</p>
    <p v-if="err" class="inline-error">{{ err }}</p>
  </section>
</template>
