<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  checkinAdd,
  checkinDelete,
  checkinFocus,
  checkinMark,
  checkinUpdate,
  fetchStudyCheckins,
} from './api';
import CheckinDetail from '../checkin/CheckinDetail.vue';

const emit = defineEmits<{ (e: 'refresh'): void }>();

const items = ref<Array<Record<string, unknown>>>([]);
const detailId = ref('');
const detailTask = computed<Record<string, unknown> | null>(
  () => items.value.find((t) => String(t.id ?? '') === detailId.value) || null,
);
function openDetail(item: Record<string, unknown>) {
  detailId.value = String(item.id ?? '');
}
const newName = ref('');
const newDetail = ref('');
const newRemind = ref('');
const expandedId = ref('');
const detailDraft = ref('');
const remindDraft = ref('');
const todayNoteDraft = ref('');
const histDrafts = ref<Record<string, string>>({});
const backDate = ref('');
const backNote = ref('');
const msg = ref('');
const err = ref('');

function localDay(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function nameOf(item: Record<string, unknown>): string {
  return String(item.name ?? '');
}

function daysOf(item: Record<string, unknown>): Record<string, boolean> {
  const v = item.days;
  return v && typeof v === 'object' ? (v as Record<string, boolean>) : {};
}

function notesOf(item: Record<string, unknown>): Record<string, { text?: string; focusSec?: number; at?: string }> {
  const v = item.notes;
  return v && typeof v === 'object' ? (v as Record<string, { text?: string; focusSec?: number; at?: string }>) : {};
}

function fmtDur(sec: unknown): string {
  const s = Math.max(0, Number(sec) || 0);
  if (!s) return '';
  const m = Math.floor(s / 60);
  return m >= 1 ? (s % 60 ? `${m}分${s % 60}秒` : `${m}分钟`) : `${s}秒`;
}

function dowLabel(day: string): string {
  const d = new Date(`${day}T00:00:00`);
  if (isNaN(d.getTime())) return '';
  const names = ['一', '二', '三', '四', '五', '六', '日'];
  return '周' + names[(d.getDay() + 6) % 7];
}

function allDatesOf(item: Record<string, unknown>): string[] {
  const days = daysOf(item);
  const notes = notesOf(item);
  return Array.from(new Set([
    ...Object.keys(days).filter((k) => days[k]),
    ...Object.keys(notes),
  ])).sort().reverse();
}

async function load() {
  try {
    items.value = (await fetchStudyCheckins()).items || [];
  } catch {
    // 读取失败保持空
  }
}

async function addCheckin() {
  const name = newName.value.trim();
  if (!name) return;
  err.value = '';
  try {
    await checkinAdd(name, newDetail.value.trim(), newRemind.value.trim());
    newName.value = '';
    newDetail.value = '';
    newRemind.value = '';
    await load();
    emit('refresh');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '添加打卡失败';
  }
}

function toggleDetail(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (expandedId.value === id) {
    expandedId.value = '';
    return;
  }
  expandedId.value = id;
  detailDraft.value = String(item.detail ?? '');
  remindDraft.value = String(item.remindAt ?? '');
  const today = localDay();
  const notes = notesOf(item);
  todayNoteDraft.value = notes[today]?.text || '';
  backDate.value = today;
  backNote.value = '';
  const drafts: Record<string, string> = {};
  for (const day of allDatesOf(item)) drafts[day] = notes[day]?.text || '';
  histDrafts.value = drafts;
}

async function saveSettings(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  err.value = '';
  try {
    await checkinUpdate(id, { detail: detailDraft.value.trim(), remindAt: remindDraft.value.trim() });
    msg.value = '已保存详情与提醒';
    await load();
    emit('refresh');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '保存失败';
  }
}

async function markToday(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  err.value = '';
  try {
    await checkinMark(id, undefined, { note: todayNoteDraft.value });
    msg.value = '已打卡';
    await load();
    emit('refresh');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '打卡失败';
  }
}

async function backfill(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  const date = backDate.value.trim();
  if (!id) return;
  if (!date) {
    err.value = '先选要补的日期';
    return;
  }
  err.value = '';
  try {
    await checkinMark(id, undefined, { date, note: backNote.value });
    msg.value = `已补打卡 ${date}`;
    backNote.value = '';
    await load();
    emit('refresh');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '补打卡失败';
  }
}

async function saveHist(item: Record<string, unknown>, day: string) {
  const id = String(item.id ?? '');
  if (!id) return;
  err.value = '';
  try {
    await checkinUpdate(id, { date: day, note: histDrafts.value[day] || '' });
    msg.value = `已保存 ${day} 的详情`;
    await load();
    emit('refresh');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '保存失败';
  }
}

async function focus(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  try {
    await checkinFocus(id);
    emit('refresh');
  } catch {
    // 进专注失败静默
  }
}

async function remove(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  try {
    await checkinDelete(id);
    await load();
    emit('refresh');
  } catch {
    // 删除失败静默
  }
}

onMounted(load);

defineExpose({ reload: load });
</script>

<template>
  <section v-if="detailTask" class="panel study-more-panel study-checkin-detail">
    <CheckinDetail :task="detailTask" @back="detailId = ''" @changed="load" />
  </section>
  <section v-else class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>每日打卡</h2>
        <p>习惯清单；可设置详情与每日提醒，查看历史、补记某天、边计时边打卡。</p>
      </div>
      <span class="reminder-count">{{ items.length }} 项</span>
    </div>
    <div class="study-inline-add">
      <input v-model="newName" placeholder="如 每天背单词" @keyup.enter="addCheckin" />
      <input v-model="newDetail" placeholder="详情(可选)" />
      <input v-model="newRemind" type="time" placeholder="提醒" style="max-width: 110px" />
      <button type="button" class="mini-btn" @click="addCheckin">添加</button>
    </div>
    <p v-if="msg" class="write-ok">{{ msg }}</p>
    <p v-if="err" class="inline-error">{{ err }}</p>
    <ul v-if="items.length" class="checkin-list">
      <li v-for="(item, index) in items" :key="String(item.id ?? index)" class="checkin-item">
        <div class="todo-main-row" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
          <span class="ck-name-link" title="点开按计划打卡" @click="openDetail(item)">{{ nameOf(item) }} ›</span>
          <small class="muted">连续 {{ String(item.streak ?? 0) }} 天 · 累计 {{ String(item.total ?? 0) }} 天</small>
          <span v-if="item.remindAt" class="reminder-count">⏰ {{ String(item.remindAt) }}</span>
          <span class="reminder-count">{{ item.done ? '今天已打' : '今天待打卡' }}</span>
        </div>
        <div v-if="item.detail" class="muted" style="font-size: 12px">{{ String(item.detail) }}</div>
        <div class="todo-row-actions">
          <button type="button" class="mini-btn" @click="openDetail(item)">按计划打卡</button>
          <button type="button" class="mini-btn" @click="markToday(item)">打卡</button>
          <button type="button" class="mini-btn" @click="focus(item)">专注</button>
          <button type="button" class="mini-btn" @click="toggleDetail(item)">
            {{ expandedId === item.id ? '收起' : '详情' }}
          </button>
          <button type="button" class="mini-btn" @click="remove(item)">删除</button>
        </div>

        <div v-if="expandedId === item.id" class="checkin-detail">
          <div class="checkin-sec">
            <b>习惯设置</b>
            <textarea v-model="detailDraft" rows="2" placeholder="打卡要求 / 具体做什么" style="width: 100%; box-sizing: border-box" />
            <div style="display: flex; align-items: center; gap: 8px; margin-top: 6px; flex-wrap: wrap">
              <label class="muted">每天提醒</label>
              <input v-model="remindDraft" type="time" style="max-width: 110px" />
              <span class="muted" style="font-size: 12px">留空不提醒</span>
              <button type="button" class="mini-btn" @click="saveSettings(item)">保存设置</button>
            </div>
          </div>
          <div class="checkin-sec">
            <b>今日打卡 · {{ localDay() }}</b>
            <div class="study-inline-add" style="margin-top: 6px">
              <input v-model="todayNoteDraft" placeholder="今天的打卡详情(可选)" @keyup.enter="markToday(item)" />
              <button type="button" class="mini-btn" @click="markToday(item)">{{ item.done ? '更新详情' : '打卡' }}</button>
              <button v-if="item.done" type="button" class="mini-btn" @click="markToday(item)">更新</button>
            </div>
          </div>
          <div class="checkin-sec">
            <b>补记某天</b>
            <div class="study-inline-add" style="margin-top: 6px">
              <input v-model="backDate" type="date" style="max-width: 150px" />
              <input v-model="backNote" placeholder="那天做了什么(可选)" />
              <button type="button" class="mini-btn" @click="backfill(item)">补打卡</button>
            </div>
          </div>
          <div class="checkin-sec">
            <b>历史记录（{{ allDatesOf(item).length }}）</b>
            <ul v-if="allDatesOf(item).length" class="checkin-history">
              <li v-for="day in allDatesOf(item)" :key="day">
                <div style="display: flex; align-items: center; gap: 6px; flex-wrap: wrap">
                  <b>{{ day }}</b>
                  <span class="muted" style="font-size: 12px">{{ dowLabel(day) }}</span>
                  <span class="reminder-count">{{ daysOf(item)[day] ? '已打卡' : '未打卡' }}</span>
                  <span v-if="notesOf(item)[day]?.focusSec" class="reminder-count">专注 {{ fmtDur(notesOf(item)[day]?.focusSec) }}</span>
                </div>
                <div class="study-inline-add" style="margin-top: 4px">
                  <input v-model="histDrafts[day]" placeholder="这天的打卡详情…" />
                  <button type="button" class="mini-btn" @click="saveHist(item, day)">保存</button>
                </div>
              </li>
            </ul>
            <p v-else class="empty-state">还没有打卡记录。</p>
          </div>
        </div>
      </li>
    </ul>
    <p v-else class="empty-state">暂无打卡任务</p>
  </section>
</template>

<style scoped>
.ck-name-link {
  cursor: pointer;
  font-weight: 600;
}
.ck-name-link:hover {
  color: var(--deep, #6e8ad4);
}
.study-checkin-detail :deep(.cd-page) {
  max-height: 68vh;
}
</style>
