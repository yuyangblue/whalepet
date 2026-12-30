<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  addStudyTodo, completeStudyTodo, deleteStudyTodo, fetchStudyTodos,
  todoEntryAdd, todoEntryDelete, todoEntryToggle, updateStudyTodo,
} from '../study/api';
import { invoke } from '@tauri-apps/api/core';
import './compact-todo.css';

const todos = ref<Array<Record<string, unknown>>>([]);
const newText = ref('');
const newDate = ref('');
const busy = ref(false);
const expandedId = ref('');
const entryText = ref('');
const editingId = ref('');
const editText = ref('');
const editDate = ref('');
const editTime = ref('');

function hmOf(t: Record<string, unknown>): string {
  const at = String(t.at || '');
  return /T\d{2}:\d{2}/.test(at) ? at.slice(11, 16) : '';
}
function metaLabel(t: Record<string, unknown>): string {
  return [dateLabel(t), hmOf(t)].filter(Boolean).join(' ');
}
function startEdit(t: Record<string, unknown>) {
  editingId.value = String(t.id ?? '');
  editText.value = String(t.text ?? '');
  editDate.value = String(t.date || '').slice(0, 10);
  editTime.value = hmOf(t);
  expandedId.value = '';
}
function cancelEdit() {
  editingId.value = '';
}
async function saveEdit(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  const text = editText.value.trim();
  if (!id || !text) return;
  const date = editDate.value.trim();
  const time = editTime.value.trim();
  const at = time ? `${date || localDay()}T${time}` : '';
  try {
    await updateStudyTodo(id, text, time ? '' : date, at);
    editingId.value = '';
    await load();
  } catch {
    // 保存失败静默
  }
}
async function goStudy() {
  try {
    await invoke('open_study');
    await invoke('hide_compact_panel');
  } catch {
    // 打开失败静默
  }
}

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function localDay(): string {
  const d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}
function dateLabel(t: Record<string, unknown>): string {
  const ds = String(t.date || '').slice(0, 10);
  if (!ds) return '';
  const tk = localDay();
  if (ds === tk) return '今天';
  const tomorrow = new Date(`${tk}T00:00:00`);
  tomorrow.setDate(tomorrow.getDate() + 1);
  if (ds === `${tomorrow.getFullYear()}-${pad2(tomorrow.getMonth() + 1)}-${pad2(tomorrow.getDate())}`) return '明天';
  return ds.slice(5).replace('-', '/');
}

const list = computed(() =>
  todos.value.slice().sort((a, b) => {
    if (!!a.done !== !!b.done) return a.done ? 1 : -1;
    const da = String(a.date || a.at || '9999');
    const db = String(b.date || b.at || '9999');
    return da.localeCompare(db);
  }),
);
const doneCount = computed(() => todos.value.filter((t) => t.done).length);

async function load() {
  try {
    todos.value = ((await fetchStudyTodos()).items || []) as unknown as Array<Record<string, unknown>>;
  } catch {
    // 读取失败保持空
  }
}

async function add() {
  const text = newText.value.trim();
  if (!text || busy.value) return;
  busy.value = true;
  try {
    await addStudyTodo(text, newDate.value || localDay());
    newText.value = '';
    newDate.value = '';
    await load();
  } catch {
    // 添加失败静默
  } finally {
    busy.value = false;
  }
}

async function toggle(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  if (!id) return;
  try {
    await completeStudyTodo(id, !t.done);
    await load();
  } catch {
    // 切换失败静默
  }
}

async function remove(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  if (!id) return;
  try {
    await deleteStudyTodo(id);
    await load();
  } catch {
    // 删除失败静默
  }
}

async function clearDone() {
  const dones = todos.value.filter((t) => t.done && t.id);
  for (const t of dones) {
    try {
      await deleteStudyTodo(String(t.id));
    } catch {
      // 单条失败继续
    }
  }
  await load();
}

function entriesOf(t: Record<string, unknown>): Array<Record<string, unknown>> {
  const v = t.entries;
  return Array.isArray(v) ? (v as Array<Record<string, unknown>>) : [];
}
function entryDone(e: Record<string, unknown>): boolean {
  return Boolean(e.done);
}
function toggleExpand(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  expandedId.value = expandedId.value === id ? '' : id;
  entryText.value = '';
}
async function addEntry(t: Record<string, unknown>) {
  const id = String(t.id ?? '');
  const text = entryText.value.trim();
  if (!id || !text) return;
  try {
    await todoEntryAdd(id, text);
    entryText.value = '';
    await load();
  } catch {
    // 加子项失败静默
  }
}
async function toggleEntry(t: Record<string, unknown>, e: Record<string, unknown>) {
  const id = String(t.id ?? '');
  const eid = String(e.id ?? '');
  if (!id || !eid) return;
  try {
    await todoEntryToggle(id, eid);
    await load();
  } catch {
    // 勾选子项失败静默
  }
}
async function delEntry(t: Record<string, unknown>, e: Record<string, unknown>) {
  const id = String(t.id ?? '');
  const eid = String(e.id ?? '');
  if (!id || !eid) return;
  try {
    await todoEntryDelete(id, eid);
    await load();
  } catch {
    // 删除子项失败静默
  }
}

onMounted(load);

defineExpose({ reload: load });
</script>

<template>
  <div class="todopage">
    <button class="td-open" type="button" @click="goStudy">简略版 · 打开完整学习平台 ›</button>
    <div class="td-list">
      <div v-if="!list.length" class="empty">暂无待办</div>
      <div v-for="t in list" :key="String(t.id)" class="todo-wrap">
        <div class="todo" :class="{ done: t.done }">
          <template v-if="editingId === String(t.id)">
            <input v-model="editText" class="edit-in" maxlength="40" @keyup.enter="saveEdit(t)" @keyup.esc="cancelEdit" />
            <input v-model="editDate" type="date" class="edit-d" />
            <input v-model="editTime" type="time" class="edit-t" />
            <button class="mini2" type="button" @click="saveEdit(t)">存</button>
            <button class="mini2" type="button" @click="cancelEdit">取</button>
          </template>
          <template v-else>
            <span class="ck" :class="{ on: t.done }" @click="toggle(t)"></span>
            <div class="tx">
              {{ String(t.text ?? '') }}
              <span v-if="metaLabel(t)" class="tm">{{ metaLabel(t) }}</span>
            </div>
            <button class="todo-expand" type="button" title="子项/进展" @click="toggleExpand(t)">
              {{ entriesOf(t).length ? entriesOf(t).filter(entryDone).length + '/' + entriesOf(t).length : '子项' }}
            </button>
            <button class="todo-edit" type="button" title="编辑" @click="startEdit(t)">编辑</button>
            <button class="x" type="button" @click="remove(t)">×</button>
          </template>
        </div>
        <div v-if="expandedId === String(t.id)" class="subtask-panel">
          <div v-for="(e, ei) in entriesOf(t)" :key="String(e.id ?? ei)" class="subtask-row" :class="{ done: e.done }">
            <span class="sub-ck" :class="{ on: e.done }" @click="toggleEntry(t, e)"></span>
            <span class="sub-tx">{{ String(e.text ?? '') }}</span>
            <button class="sub-x" type="button" @click="delEntry(t, e)">×</button>
          </div>
          <div class="subtask-form">
            <input v-model="entryText" maxlength="120" placeholder="补一条进展/子项，回车保存" @keyup.enter="addEntry(t)" />
            <button type="button" @click="addEntry(t)">加</button>
          </div>
        </div>
      </div>
    </div>
    <div class="addrow">
      <input v-model="newText" type="text" maxlength="40" placeholder="写下要做的事…" @keyup.enter="add" />
      <input v-model="newDate" type="date" />
      <button class="mini" type="button" @click="add">＋</button>
    </div>
    <div v-if="doneCount" class="td-clear">
      <button class="ghostb" type="button" @click="clearDone">清除已完成（{{ doneCount }}）</button>
    </div>
  </div>
</template>
