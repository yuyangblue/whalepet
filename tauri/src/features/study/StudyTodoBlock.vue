<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import {
  addStudyTodo,
  completeStudyTodo,
  deleteStudyTodo,
  fetchStudyTodos,
  focusTodo,
  moveStudyTodoToDate,
  todoEntryAdd,
  todoEntryDelete,
  todoEntryToggle,
  updateStudyTodo,
} from './api';
import type { StudyTodo } from './types';

const emit = defineEmits<{ (e: 'refresh'): void }>();

const todos = ref<StudyTodo[]>([]);
const draft = ref('');
const writing = ref(false);
const completingId = ref('');
const editingId = ref('');
const editText = ref('');
const editTodoDate = ref('');
const editTodoTime = ref('');
const writeMessage = ref('');
const writeError = ref('');
const sortMode = ref<'time-asc' | 'time-desc' | 'default'>('time-asc');
const expandedEntries = ref('');
const newEntryText = ref('');

const NONE_KEY = '9999-99-99 99:99';

function todoDateTime(todo: StudyTodo): { day: string; hm: string } {
  const at = String(todo.at || '').trim();
  const d = String(todo.date || '').trim();
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(at)) return { day: at.slice(0, 10), hm: at.slice(11, 16) };
  if (/^\d{2}:\d{2}/.test(at) && /^\d{4}-\d{2}-\d{2}$/.test(d)) return { day: d, hm: at.slice(0, 5) };
  if (/^\d{4}-\d{2}-\d{2}$/.test(d)) return { day: d, hm: '' };
  if (/^\d{4}-\d{2}-\d{2}/.test(at)) return { day: at.slice(0, 10), hm: '' };
  return { day: '', hm: '' };
}

function todoSortKey(todo: StudyTodo): string {
  const x = todoDateTime(todo);
  if (!x.day) return NONE_KEY;
  return x.day + ' ' + (x.hm || '');
}

function sortTodosByTime(list: StudyTodo[], mode: string): StudyTodo[] {
  const arr = list.slice();
  if (mode === 'default') return arr;
  const dated = arr.filter((t) => todoSortKey(t) !== NONE_KEY);
  const undated = arr.filter((t) => todoSortKey(t) === NONE_KEY);
  const dir = mode === 'time-desc' ? -1 : 1;
  dated.sort((a, b) => dir * todoSortKey(a).localeCompare(todoSortKey(b)));
  return dated.concat(undated);
}

const openTodos = computed(() =>
  sortTodosByTime(todos.value.filter((todo) => !todo.done), sortMode.value),
);

const completedTodos = computed(() =>
  todos.value.filter((todo) => todo.done).slice(-5).reverse(),
);

function localDay(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function dayAfter(value: string): string {
  const parsed = new Date(`${value || localDay()}T00:00:00`);
  parsed.setDate(parsed.getDate() + 1);
  const month = String(parsed.getMonth() + 1).padStart(2, '0');
  const day = String(parsed.getDate()).padStart(2, '0');
  return `${parsed.getFullYear()}-${month}-${day}`;
}

function todoMeta(todo: StudyTodo): string {
  const x = todoDateTime(todo);
  const parts = [
    x.day,
    x.hm,
    todo.entryTotal ? `${todo.entryDone || 0}/${todo.entryTotal} 子项` : '',
  ].filter(Boolean);
  return parts.join(' · ') || '未定日期';
}

function entriesOf(todo: StudyTodo): Array<{ id?: string; text?: string; done?: boolean; at?: string }> {
  return Array.isArray(todo.entries) ? todo.entries : [];
}

async function load() {
  try {
    todos.value = (await fetchStudyTodos()).items;
  } catch {
    // 读取失败保持空
  }
}

async function startTodoFocus(todo: StudyTodo) {
  try {
    await focusTodo(todo.id);
    emit('refresh');
  } catch {
    // 进专注失败静默
  }
}

async function removeTodo(todo: StudyTodo) {
  completingId.value = todo.id;
  writeError.value = '';
  try {
    const result = await deleteStudyTodo(todo.id);
    writeMessage.value = result.summary || `已删除「${todo.text}」`;
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '删除失败';
  } finally {
    completingId.value = '';
  }
}

function startEdit(todo: StudyTodo) {
  const x = todoDateTime(todo);
  editingId.value = todo.id;
  editText.value = todo.text;
  editTodoDate.value = x.day;
  editTodoTime.value = x.hm;
}

async function saveEdit(todo: StudyTodo) {
  const text = editText.value.trim();
  if (!text) return;
  const date = editTodoDate.value.trim();
  const time = editTodoTime.value.trim();
  if (time && !date) {
    writeError.value = '填具体时间前先选日期';
    return;
  }
  completingId.value = todo.id;
  writeError.value = '';
  try {
    const at = time ? `${date}T${time}` : '';
    const result = await updateStudyTodo(todo.id, text, time ? '' : date, at);
    writeMessage.value = result.summary || '已修改';
    editingId.value = '';
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '修改失败';
  } finally {
    completingId.value = '';
  }
}

function cancelEdit() {
  editingId.value = '';
}

function toggleEntries(todo: StudyTodo) {
  expandedEntries.value = expandedEntries.value === todo.id ? '' : todo.id;
  newEntryText.value = '';
}

async function addEntry(todo: StudyTodo) {
  const text = newEntryText.value.trim();
  if (!text) return;
  try {
    await todoEntryAdd(todo.id, text);
    newEntryText.value = '';
    emit('refresh');
  } catch {
    // 加子项失败静默
  }
}

async function toggleEntry(todo: StudyTodo, entry: { id?: string; done?: boolean }) {
  const eid = String(entry.id ?? '');
  if (!eid) return;
  try {
    await todoEntryToggle(todo.id, eid);
    emit('refresh');
  } catch {
    // 勾选子项失败静默
  }
}

async function deleteEntry(todo: StudyTodo, entry: { id?: string }) {
  const eid = String(entry.id ?? '');
  if (!eid) return;
  try {
    await todoEntryDelete(todo.id, eid);
    emit('refresh');
  } catch {
    // 删除子项失败静默
  }
}

async function addTodo() {
  const text = draft.value.trim();
  if (!text || writing.value) return;
  writing.value = true;
  writeMessage.value = '';
  writeError.value = '';
  try {
    const result = await addStudyTodo(text, localDay());
    if (!result.ok) throw new Error(result.err || '添加待办失败');
    writeMessage.value = result.summary || `已添加「${text}」`;
    draft.value = '';
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '添加待办失败';
  } finally {
    writing.value = false;
  }
}

async function finishTodo(todo: StudyTodo) {
  if (completingId.value) return;
  completingId.value = todo.id;
  writeMessage.value = '';
  writeError.value = '';
  try {
    const result = await completeStudyTodo(todo.id);
    if (!result.ok) throw new Error(result.err || '完成待办失败');
    writeMessage.value = result.summary || `已完成「${todo.text}」`;
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '完成待办失败';
  } finally {
    completingId.value = '';
  }
}

async function moveTodo(todo: StudyTodo) {
  if (completingId.value) return;
  completingId.value = todo.id;
  writeMessage.value = '';
  writeError.value = '';
  try {
    const nextDay = dayAfter(todoDateTime(todo).day || localDay());
    const result = await moveStudyTodoToDate(todo.id, nextDay);
    if (!result.ok) throw new Error(result.err || '改期待办失败');
    writeMessage.value = result.summary || `已把「${todo.text}」改到 ${nextDay}`;
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '改期待办失败';
  } finally {
    completingId.value = '';
  }
}

async function undoTodo(todo: StudyTodo) {
  if (completingId.value) return;
  completingId.value = todo.id;
  writeMessage.value = '';
  writeError.value = '';
  try {
    const result = await completeStudyTodo(todo.id, false);
    if (!result.ok) throw new Error(result.err || '撤销完成失败');
    writeMessage.value = result.summary || `已恢复「${todo.text}」`;
    emit('refresh');
  } catch (reason) {
    writeError.value = reason instanceof Error ? reason.message : '撤销完成失败';
  } finally {
    completingId.value = '';
  }
}

onMounted(load);

defineExpose({ reload: load });
</script>

<template>
  <section class="panel todo-write-panel">
    <div class="panel-title">
      <div>
        <h2>待办清单</h2>
        <p>只写学习域待办；新增和完成都会走同一份权威数据。</p>
      </div>
      <span class="reminder-count">{{ openTodos.length }} 项未完成</span>
    </div>
    <form class="todo-write-form" @submit.prevent="addTodo">
      <input
        v-model="draft"
        type="text"
        maxlength="40"
        placeholder="给今天加一条待办，例如：复习条件概率"
        :disabled="writing"
      />
      <button type="submit" :disabled="writing || !draft.trim()">
        {{ writing ? '添加中…' : '添加' }}
      </button>
    </form>
    <div class="todo-sort-row" style="display: flex; align-items: center; gap: 8px; margin: 6px 0">
      <span class="muted">排序</span>
      <select v-model="sortMode" style="width: auto">
        <option value="time-asc">按时间：最早在前</option>
        <option value="time-desc">按时间：最晚在前</option>
        <option value="default">添加顺序</option>
      </select>
    </div>
    <p v-if="writeMessage" class="write-ok">{{ writeMessage }}</p>
    <p v-if="writeError" class="inline-error">{{ writeError }}</p>
    <ul v-if="openTodos.length" class="todo-write-list">
      <li v-for="todo in openTodos" :key="todo.id">
        <div class="todo-main-row" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
          <button
            type="button"
            class="todo-check"
            :disabled="Boolean(completingId)"
            :aria-label="`完成 ${todo.text}`"
            @click="finishTodo(todo)"
          >
            {{ completingId === todo.id ? '…' : '✓' }}
          </button>
          <span v-if="editingId !== todo.id" class="todo-write-text">{{ todo.text }}</span>
          <input
            v-else
            v-model="editText"
            class="todo-edit-input"
            @keyup.enter="saveEdit(todo)"
            @keyup.esc="cancelEdit"
          />
          <template v-if="editingId === todo.id">
            <input v-model="editTodoDate" class="todo-edit-input" placeholder="YYYY-MM-DD" style="max-width: 108px" />
            <input v-model="editTodoTime" type="time" class="todo-edit-input" style="max-width: 96px" />
          </template>
        </div>
        <div class="todo-row-actions">
          <small>{{ todoMeta(todo) }}</small>
          <button
            type="button"
            class="todo-mini"
            :disabled="Boolean(completingId)"
            @click="moveTodo(todo)"
          >
            改到明天
          </button>
          <button
            type="button"
            class="todo-mini"
            :disabled="Boolean(completingId)"
            @click="editingId === todo.id ? saveEdit(todo) : startEdit(todo)"
          >
            {{ editingId === todo.id ? '保存' : '编辑' }}
          </button>
          <button
            v-if="editingId === todo.id"
            type="button"
            class="todo-mini"
            @click="cancelEdit"
          >
            取消
          </button>
          <button
            type="button"
            class="todo-mini"
            :disabled="Boolean(completingId)"
            @click="startTodoFocus(todo)"
          >
            专注
          </button>
          <button type="button" class="todo-mini" @click="toggleEntries(todo)">
            子项{{ todo.entryTotal ? ` ${todo.entryDone || 0}/${todo.entryTotal}` : '' }}
          </button>
          <button
            type="button"
            class="todo-mini"
            :disabled="Boolean(completingId)"
            @click="removeTodo(todo)"
          >
            删除
          </button>
        </div>
        <div v-if="expandedEntries === todo.id" class="todo-entries">
          <ul v-if="entriesOf(todo).length">
            <li v-for="(entry, ei) in entriesOf(todo)" :key="entry.id || ei">
              <label style="display: flex; align-items: center; gap: 6px">
                <input type="checkbox" :checked="Boolean(entry.done)" @change="toggleEntry(todo, entry)" />
                <span :style="entry.done ? 'text-decoration: line-through; opacity: .6' : ''">
                  {{ entry.text || '（子项）' }}
                </span>
              </label>
              <button type="button" class="todo-mini" @click="deleteEntry(todo, entry)">删</button>
            </li>
          </ul>
          <div class="study-inline-add">
            <input v-model="newEntryText" placeholder="加一条子项 / 进展…" @keyup.enter="addEntry(todo)" />
            <button type="button" class="mini-btn" @click="addEntry(todo)">加</button>
          </div>
        </div>
      </li>
    </ul>
    <p v-else class="empty-state">还没有未完成的待办。</p>

    <details v-if="completedTodos.length" class="todo-done-box">
      <summary>最近已完成 {{ completedTodos.length }} 条</summary>
      <ul>
        <li v-for="todo in completedTodos" :key="todo.id">
          <span>{{ todo.text }}</span>
          <button
            type="button"
            class="todo-mini"
            :disabled="Boolean(completingId)"
            @click="undoTodo(todo)"
          >
            撤销完成
          </button>
        </li>
      </ul>
    </details>
  </section>
</template>

<style scoped>
.todo-write-list > li {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 6px;
}

.todo-write-list .todo-main-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.todo-write-list .todo-main-row .todo-write-text {
  flex: 1 1 160px;
  min-width: 0;
}

.todo-write-list .todo-row-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.todo-write-list .todo-row-actions small {
  margin-right: auto;
}

.todo-write-list .todo-entries {
  padding-top: 6px;
  border-top: 1px dashed #eadbc3;
}

.todo-entries ul {
  display: grid;
  gap: 4px;
  margin: 0 0 6px;
  padding: 0;
  list-style: none;
}

.todo-entries li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 0;
  border: 0;
  background: transparent;
  font-size: 12px;
}

.todo-sort-row {
  margin: 8px 0 2px;
}

.todo-sort-row .muted {
  margin: 0;
  font-size: 12px;
}

.todo-sort-row select {
  padding: 5px 10px;
  border: 1px solid #d9c7a8;
  border-radius: 8px;
  background: #fffdf7;
  color: #584936;
  font-size: 12px;
}
</style>
