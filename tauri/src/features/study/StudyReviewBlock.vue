<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  fetchStudyReviews,
  reviewAdd,
  reviewDelete,
  reviewDone,
  reviewFocus,
  reviewShift,
  reviewStageAdd,
  reviewStageDelete,
  reviewStageToggle,
  reviewUpdateFull,
} from './api';

const emit = defineEmits<{ (e: 'refresh'): void }>();

const items = ref<Array<Record<string, unknown>>>([]);
const mode = ref<'date' | 'subject'>('date');
const fSubject = ref('');
const fDate = ref('');
const aSubject = ref('');
const aChapter = ref('');
const aDate = ref('');
const aAt = ref('');
const aPriority = ref('0');
const aNote = ref('');
const aStages = ref('');
const expandedStages = ref('');
const expandedRecords = ref('');
const editingId = ref('');
const eSubject = ref('');
const eChapter = ref('');
const eDate = ref('');
const eAt = ref('');
const ePriority = ref('0');
const eNote = ref('');
const newStageText = ref('');
const shiftMessage = ref('');
const shiftError = ref('');

const priorityLabels: Record<number, string> = { 0: '普通', 1: '重要', 2: '紧急' };

function localDay(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function str(v: unknown): string {
  return String(v ?? '');
}

function priorityOf(item: Record<string, unknown>): number {
  return Number(item.priority ?? 0) || 0;
}

function subjectOf(item: Record<string, unknown>): string {
  return String(item.subject ?? '').trim();
}

function stagesOf(item: Record<string, unknown>): Array<Record<string, unknown>> {
  const v = item.stages;
  return Array.isArray(v) ? (v as Array<Record<string, unknown>>) : [];
}

function recordsOf(item: Record<string, unknown>): Array<Record<string, unknown>> {
  const v = item.records;
  return Array.isArray(v) ? (v as Array<Record<string, unknown>>) : [];
}

function stageStat(item: Record<string, unknown>): string {
  return `阶段 ${str(item.stageDone ?? 0)}/${str(item.stageTotal ?? 0)}`;
}

function fmtStamp(iso: unknown): string {
  const s = String(iso ?? '');
  if (!s) return '';
  return s.includes('T') ? s.replace('T', ' ').slice(0, 16) : s.slice(0, 16);
}

const subjects = computed(() =>
  Array.from(new Set(items.value.map((m) => subjectOf(m) || '未分类'))).sort(),
);

const filtered = computed(() => {
  const arr = items.value.filter((m) => {
    if (fSubject.value && (subjectOf(m) || '未分类') !== fSubject.value) return false;
    if (fDate.value && str(m.date).slice(0, 10) !== fDate.value) return false;
    return true;
  });
  arr.sort((x, y) => {
    if (mode.value === 'subject') {
      const s = (subjectOf(x) || '未分类').localeCompare(subjectOf(y) || '未分类', 'zh');
      if (s) return s;
    }
    const d = str(x.date).localeCompare(str(y.date));
    return d || (priorityOf(y) - priorityOf(x));
  });
  return arr;
});

async function load() {
  try {
    items.value = (await fetchStudyReviews()).items || [];
  } catch {
    // 读取失败保持空
  }
}

function splitLines(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 30);
}

async function addReview() {
  const subject = aSubject.value.trim();
  const chapter = aChapter.value.trim();
  if (!subject && !chapter) return;
  const date = aDate.value.trim() || localDay();
  try {
    await reviewAdd(subject, chapter, date, {
      at: aAt.value.trim(),
      note: aNote.value.trim(),
      priority: Number(aPriority.value),
      stages: splitLines(aStages.value),
    });
    aSubject.value = '';
    aChapter.value = '';
    aAt.value = '';
    aNote.value = '';
    aStages.value = '';
    aPriority.value = '0';
    await load();
  } catch {
    // 添加失败静默
  }
}

async function toggleReviewDone(item: Record<string, unknown>) {
  const id = str(item.id);
  if (!id) return;
  try {
    await reviewDone(id, !item.done);
    await load();
  } catch {
    // 切换失败静默
  }
}

async function deleteReview(item: Record<string, unknown>) {
  const id = str(item.id);
  if (!id) return;
  try {
    await reviewDelete(id);
    await load();
  } catch {
    // 删除失败静默
  }
}

function toggleStages(item: Record<string, unknown>) {
  const id = str(item.id);
  expandedStages.value = expandedStages.value === id ? '' : id;
  newStageText.value = '';
}

function toggleRecords(item: Record<string, unknown>) {
  const id = str(item.id);
  expandedRecords.value = expandedRecords.value === id ? '' : id;
}

async function addStage(item: Record<string, unknown>) {
  const id = str(item.id);
  const text = newStageText.value.trim();
  if (!id || !text) return;
  try {
    await reviewStageAdd(id, text);
    newStageText.value = '';
    await load();
  } catch {
    // 加阶段失败静默
  }
}

async function toggleStage(item: Record<string, unknown>, stage: Record<string, unknown>) {
  const id = str(item.id);
  const sid = str(stage.id);
  if (!id || !sid) return;
  try {
    await reviewStageToggle(id, sid, !stage.done);
    await load();
  } catch {
    // 勾选失败静默
  }
}

async function deleteStage(item: Record<string, unknown>, stage: Record<string, unknown>) {
  const id = str(item.id);
  const sid = str(stage.id);
  if (!id || !sid) return;
  try {
    await reviewStageDelete(id, sid);
    await load();
  } catch {
    // 删阶段失败静默
  }
}

async function shiftReviews() {
  shiftMessage.value = '';
  shiftError.value = '';
  try {
    const result = await reviewShift(0, true);
    shiftMessage.value = result.summary || '已把逾期复习顺延到今天';
    await load();
  } catch (reason) {
    shiftError.value = reason instanceof Error ? reason.message : '顺延失败';
  }
}

async function focusReview(item: Record<string, unknown>) {
  const id = str(item.id);
  if (!id) return;
  try {
    await reviewFocus(id);
    emit('refresh');
  } catch {
    // 进专注失败静默
  }
}

function startEdit(item: Record<string, unknown>) {
  editingId.value = str(item.id);
  eSubject.value = str(item.subject);
  eChapter.value = str(item.chapter);
  eDate.value = str(item.date).slice(0, 10);
  eAt.value = str(item.at).includes('T') ? str(item.at).slice(11, 16) : str(item.at).slice(0, 5);
  ePriority.value = String(priorityOf(item));
  eNote.value = str(item.note);
}

async function saveEdit(item: Record<string, unknown>) {
  const id = str(item.id);
  if (!id) return;
  try {
    await reviewUpdateFull(id, {
      subject: eSubject.value.trim(),
      chapter: eChapter.value.trim(),
      date: eDate.value.trim() || localDay(),
      at: eAt.value.trim(),
      priority: Number(ePriority.value),
      note: eNote.value.trim(),
    });
    editingId.value = '';
    await load();
  } catch {
    // 修改失败静默
  }
}

onMounted(() => {
  aDate.value = localDay();
  void load();
});

defineExpose({ reload: load });
</script>

<template>
  <section class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>复习计划</h2>
        <p>学习计划的排期、优先级、备注、提醒与小阶段；按日期或科目查看。</p>
      </div>
      <span class="reminder-count">{{ filtered.length }}/{{ items.length }}</span>
    </div>
    <div class="study-inline-add">
      <button type="button" class="mini-btn" @click="shiftReviews">逾期顺延到今天</button>
      <button type="button" class="mini-btn" :style="mode === 'date' ? 'font-weight:700' : ''" @click="mode = 'date'">按日期</button>
      <button type="button" class="mini-btn" :style="mode === 'subject' ? 'font-weight:700' : ''" @click="mode = 'subject'">按科目</button>
    </div>
    <p v-if="shiftMessage" class="write-ok">{{ shiftMessage }}</p>
    <p v-if="shiftError" class="inline-error">{{ shiftError }}</p>

    <div class="study-inline-add" style="margin-top: 8px">
      <input v-model="aSubject" placeholder="科目" style="max-width: 96px" />
      <input v-model="aChapter" placeholder="章节/主题" @keyup.enter="addReview" />
      <input v-model="aDate" type="date" style="max-width: 150px" />
      <input v-model="aAt" type="time" style="max-width: 100px" />
      <select v-model="aPriority" style="width: auto">
        <option value="0">普通</option>
        <option value="1">重要</option>
        <option value="2">紧急</option>
      </select>
      <button type="button" class="mini-btn" @click="addReview">添加</button>
    </div>
    <div class="study-inline-add" style="margin-top: 6px">
      <input v-model="aNote" placeholder="备注(可选)" />
      <input v-model="aStages" placeholder="小阶段,一行一个(可选)" />
    </div>

    <div class="study-inline-add" style="margin-top: 8px">
      <span class="muted">科目</span>
      <button type="button" class="mini-btn" :style="!fSubject ? 'font-weight:700' : ''" @click="fSubject = ''">全部</button>
      <button v-for="s in subjects" :key="s" type="button" class="mini-btn" :style="fSubject === s ? 'font-weight:700' : ''" @click="fSubject = s">{{ s }}</button>
      <span class="muted">日期</span>
      <input v-model="fDate" type="date" style="max-width: 150px" />
      <button type="button" class="mini-btn" @click="fDate = ''">全部日期</button>
    </div>

    <ul v-if="filtered.length" class="review-list">
      <li v-for="(item, index) in filtered" :key="str(item.id) || index">
        <div class="review-main">
          <span>{{ str(item.subject) }} · {{ str(item.chapter) }}</span>
          <span class="reminder-count">{{ priorityLabels[priorityOf(item)] }}</span>
          <small>
            {{ str(item.date).slice(0, 10) }}
            <template v-if="item.at"> {{ str(item.at).includes('T') ? str(item.at).slice(11, 16) : str(item.at) }}</template>
            {{ item.done ? ' · 已完成' : '' }} · {{ stageStat(item) }}
          </small>
          <button type="button" class="mini-btn" @click="toggleReviewDone(item)">{{ item.done ? '重开' : '完成' }}</button>
          <button type="button" class="mini-btn" @click="toggleStages(item)">阶段</button>
          <button type="button" class="mini-btn" @click="toggleRecords(item)">记录</button>
          <button type="button" class="mini-btn" @click="focusReview(item)">专注</button>
          <button type="button" class="mini-btn" @click="startEdit(item)">编辑</button>
          <button type="button" class="mini-btn" @click="deleteReview(item)">删除</button>
        </div>
        <div v-if="item.note" class="muted" style="font-size: 12px">{{ str(item.note) }}</div>

        <div v-if="editingId === str(item.id)" class="review-edit" style="margin-top: 6px">
          <div class="study-inline-add">
            <input v-model="eSubject" placeholder="科目" style="max-width: 96px" />
            <input v-model="eChapter" placeholder="章节" />
            <input v-model="eDate" type="date" style="max-width: 150px" />
            <input v-model="eAt" type="time" style="max-width: 100px" />
            <select v-model="ePriority" style="width: auto">
              <option value="0">普通</option>
              <option value="1">重要</option>
              <option value="2">紧急</option>
            </select>
          </div>
          <input v-model="eNote" placeholder="备注" style="width: 100%; box-sizing: border-box; margin-top: 6px" />
          <button type="button" class="mini-btn" @click="saveEdit(item)">保存</button>
          <button type="button" class="mini-btn" @click="editingId = ''">取消</button>
        </div>

        <div v-if="expandedStages === str(item.id)" class="review-stages">
          <div v-for="(stage, si) in stagesOf(item)" :key="si" style="display: flex; align-items: center; gap: 6px">
            <label style="display: flex; align-items: center; gap: 6px">
              <input type="checkbox" :checked="Boolean(stage.done)" @change="toggleStage(item, stage)" />
              <span :style="stage.done ? 'text-decoration: line-through; opacity: .6' : ''">{{ str(stage.text) }}</span>
            </label>
            <button type="button" class="mini-btn" @click="deleteStage(item, stage)">删</button>
          </div>
          <div class="study-inline-add">
            <input v-model="newStageText" placeholder="加阶段…" @keyup.enter="addStage(item)" />
            <button type="button" class="mini-btn" @click="addStage(item)">加</button>
          </div>
        </div>

        <div v-if="expandedRecords === str(item.id)" class="review-records" style="font-size: 12px">
          <div v-if="recordsOf(item).length">
            <div v-for="(rec, ri) in recordsOf(item)" :key="ri" class="muted">
              [{{ str(rec.type) }}] {{ str(rec.text) }} · {{ fmtStamp(rec.at) }}
            </div>
          </div>
          <p v-else class="muted">还没有记录。</p>
        </div>
      </li>
    </ul>
    <p v-else class="empty-state">{{ items.length ? '这个筛选下没有复习计划' : '还没有复习计划。' }}</p>
  </section>
</template>
