<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue';
import { applyAgentAction, chatHideAfter, chatReset, fetchChatCount, fetchChatPage, searchChatMessages, streamChatMessage } from './api';
import { fetchStudyState, fetchStudyTodos } from '../study/api';
import { getJson, postJson } from '../../shared/api';
import { invoke } from '@tauri-apps/api/core';
import type { ChatMessage } from './types';
import type { StudyTodo } from '../study/types';

const messages = ref<ChatMessage[]>([]);
const total = ref(0);
const hasMore = ref(false);
const oldest = ref('');
const loading = ref(true);
const loadingMore = ref(false);
const error = ref('');
const searchDraft = ref('');
const searchTerm = ref('');
const searchRows = ref<ChatMessage[]>([]);
const searching = ref(false);
const logRef = ref<HTMLElement | null>(null);
const draft = ref('');
const sending = ref(false);
const sendError = ref('');
const streamingText = ref('');
const pendingImages = ref<string[]>([]);
const toolHint = ref('');
const approvals = ref<Array<{ tool: string; args: unknown; summary: string }>>([]);
const applyNotice = ref('');
const editingId = ref('');
const editingText = ref('');
const editBusy = ref(false);

// 今日安排（右栏，对齐旧放大窗 cwAside）
const sideCourses = ref<Array<Record<string, unknown>>>([]);
const sideWeek = ref<number | null>(null);
const sideTodos = ref<StudyTodo[]>([]);
const sideOverdue = ref<string[]>([]);

const modelName = ref('');
const modelOptions = ref<string[]>(['deepseek-chat', 'deepseek-reasoner', 'deepseek-flash']);

const searchingNow = computed(() => Boolean(searchTerm.value));
const visibleMessages = computed(() => (searchingNow.value ? searchRows.value : messages.value));
const groups = computed(() => {
  const grouped: Array<{ day: string; label: string; rows: ChatMessage[] }> = [];
  for (const row of visibleMessages.value) {
    const day = row.at.slice(0, 10) || '未知日期';
    const last = grouped[grouped.length - 1];
    if (last && last.day === day) {
      last.rows.push(row);
    } else {
      grouped.push({ day, label: dayLabel(day), rows: [row] });
    }
  }
  return grouped;
});

async function openStudy() {
  try {
    await invoke('open_study');
  } catch {
    // 打开学习平台失败静默
  }
}

async function loadModel() {
  try {
    const data = await getJson<{ ok: boolean; model?: string }>('/api/settings/model');
    if (data && data.ok && data.model) {
      modelName.value = data.model;
      if (!modelOptions.value.includes(data.model)) modelOptions.value.unshift(data.model);
    }
  } catch {
    // 模型读取失败静默
  }
}
async function applyModel() {
  try {
    await postJson('/api/settings/model', { model: modelName.value });
  } catch {
    // 切换模型失败静默
  }
}

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function hm2min(hm: string): number {
  const p = hm.split(':');
  return (+p[0] || 0) * 60 + (+p[1] || 0);
}
function dayDiffLocal(ds: string): number {
  const t = new Date();
  t.setHours(0, 0, 0, 0);
  const x = new Date(`${ds}T00:00:00`);
  if (isNaN(x.getTime())) return 0;
  return Math.round((x.getTime() - t.getTime()) / 86400000);
}
function courseActiveWeek(c: Record<string, unknown>): boolean {
  const week = sideWeek.value;
  if (week == null) return true;
  const ws = Array.isArray(c.weeks) ? (c.weeks as unknown[]).map(Number).filter((x) => x >= 1) : [];
  if (!ws.length) return true;
  return ws.indexOf(Number(week)) >= 0;
}
const todayLabel = computed(() => {
  const d = new Date();
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日`;
});
const nextClass = computed<{ name: string; meta: string } | null>(() => {
  const now = new Date();
  const nowMin = now.getHours() * 60 + now.getMinutes();
  const todayIdx = ((now.getDay() + 6) % 7) + 1;
  const names: Record<number, string> = {
    1: '周一', 2: '周二', 3: '周三', 4: '周四', 5: '周五', 6: '周六', 7: '周日',
  };
  const list = sideCourses.value.filter((c) => !c.tba && c.start && courseActiveWeek(c));
  for (let off = 0; off < 7; off++) {
    const day = ((todayIdx - 1 + off) % 7) + 1;
    const cand = list
      .filter(
        (c) => Number(c.day) === day && courseActiveWeek(c)
          && (off > 0 || hm2min(String(c.start)) > nowMin),
      )
      .sort((a, b) => hm2min(String(a.start)) - hm2min(String(b.start)));
    if (cand.length) {
      const c = cand[0];
      const when = off === 0 ? '今天' : off === 1 ? '明天' : names[day];
      const place = c.place ? ' · ' + String(c.place) : '';
      return { name: String(c.name ?? ''), meta: `${when} ${String(c.start)}${place}` };
    }
  }
  return null;
});
function todoWhen(t: StudyTodo): string {
  if (t.date) {
    const dd = dayDiffLocal(t.date);
    return dd < 0 ? `逾期 ${-dd} 天` : dd === 0 ? '今天' : dd === 1 ? '明天' : '';
  }
  if (t.at) {
    const dd = dayDiffLocal(t.at.slice(0, 10));
    return (dd < 0 ? '逾期 ' : dd === 0 ? '今天 ' : dd === 1 ? '明天 ' : '') + t.at.slice(11, 16);
  }
  return '';
}
const todayTodoOpen = computed(() => sideTodos.value.filter((t) => !t.done).length);
const asideTodoTop = computed(() => {
  const today = localDay();
  const open = sideTodos.value.filter((t) => {
    if (t.done) return false;
    if (t.date) return t.date <= today;
    if (t.at) return t.at.slice(0, 10) <= today;
    return true;
  });
  const overdueSet = new Set(sideOverdue.value);
  const sorted = [...open].sort((a, b) => {
    const ka = a.at || (a.date ? a.date + 'T23:59' : '9999');
    const kb = b.at || (b.date ? b.date + 'T23:59' : '9999');
    return ka < kb ? -1 : ka > kb ? 1 : 0;
  });
  const top: Array<{ id: string; text: string; when: string; overdue: boolean }> = [];
  const seen = new Set<string>();
  sorted.forEach((t) => {
    if (overdueSet.has(t.id) && !seen.has(t.id)) {
      seen.add(t.id);
      top.push({ id: t.id, text: t.text, when: todoWhen(t), overdue: true });
    }
  });
  sorted.forEach((t) => {
    if (top.length < 4 && !seen.has(t.id)) {
      seen.add(t.id);
      top.push({ id: t.id, text: t.text, when: todoWhen(t), overdue: overdueSet.has(t.id) });
    }
  });
  return top.slice(0, 4);
});
async function loadAside() {
  try {
    const [stateRes, todosRes] = await Promise.all([
      fetchStudyState().catch(() => null),
      fetchStudyTodos().catch(() => null),
    ]);
    const st = (stateRes && stateRes.state) || {};
    sideCourses.value = (st.courses as Array<Record<string, unknown>>) || [];
    sideWeek.value = st.currentWeek != null ? Number(st.currentWeek) : null;
    if (todosRes && todosRes.ok) {
      sideTodos.value = todosRes.items || [];
      sideOverdue.value = todosRes.overdue || [];
    }
  } catch {
    // 今日安排读取失败静默
  }
}

function localDay(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, '0');
  const day = String(now.getDate()).padStart(2, '0');
  return `${now.getFullYear()}-${month}-${day}`;
}

function dayLabel(day: string): string {
  return day === localDay() ? '今天' : day;
}

function timeLabel(value: string): string {
  return value.replace('T', ' ').slice(11, 16);
}

function roleLabel(role: string): string {
  if (role === 'user') return '我';
  if (role === 'pet') return '糯米';
  return role === 'err' ? '系统' : '记录';
}

function messageClass(role: string): string {
  if (role === 'user') return 'mine';
  if (role === 'pet') return 'pet';
  return 'system';
}

async function scrollToBottom() {
  await nextTick();
  if (logRef.value) logRef.value.scrollTop = logRef.value.scrollHeight;
}

async function loadInitial(showLoader = true) {
  if (showLoader) loading.value = true;
  error.value = '';
  try {
    const [page, count] = await Promise.all([fetchChatPage(50), fetchChatCount()]);
    messages.value = page.rows;
    hasMore.value = page.hasMore;
    oldest.value = page.oldest;
    total.value = count;
    await scrollToBottom();
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '读取聊天历史失败';
  } finally {
    loading.value = false;
  }
}

async function loadEarlier() {
  if (!hasMore.value || !oldest.value || loadingMore.value) return;
  loadingMore.value = true;
  error.value = '';
  try {
    const page = await fetchChatPage(50, oldest.value);
    messages.value = [...page.rows, ...messages.value];
    hasMore.value = page.hasMore;
    oldest.value = page.oldest;
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '读取更早消息失败';
  } finally {
    loadingMore.value = false;
  }
}

async function runSearch() {
  const keyword = searchDraft.value.trim();
  if (!keyword) {
    clearSearch();
    return;
  }
  searching.value = true;
  error.value = '';
  try {
    const result = await searchChatMessages(keyword);
    searchTerm.value = keyword;
    searchRows.value = result.rows;
    await nextTick();
    if (logRef.value) logRef.value.scrollTop = 0;
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '搜索聊天记录失败';
  } finally {
    searching.value = false;
  }
}

function clearSearch() {
  searchDraft.value = '';
  searchTerm.value = '';
  searchRows.value = [];
  error.value = '';
}

function compressImage(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    const url = URL.createObjectURL(file);
    image.onload = () => {
      const max = 1600;
      let width = image.width;
      let height = image.height;
      if (Math.max(width, height) > max) {
        const scale = max / Math.max(width, height);
        width = Math.round(width * scale);
        height = Math.round(height * scale);
      }
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      canvas.getContext('2d')!.drawImage(image, 0, 0, width, height);
      URL.revokeObjectURL(url);
      resolve(canvas.toDataURL('image/jpeg', 0.82));
    };
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error('图片读取失败'));
    };
    image.src = url;
  });
}

async function onPickImages(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = Array.from(input.files || []);
  input.value = '';
  for (const file of files) {
    if (pendingImages.value.length >= 4) break;
    if (!file.type.startsWith('image/')) continue;
    try {
      pendingImages.value.push(await compressImage(file));
    } catch {
      // 忽略单张图片读取失败
    }
  }
}

function removeImage(index: number) {
  pendingImages.value.splice(index, 1);
}

async function applyApprove(item: { tool: string; args: unknown; summary: string }) {
  applyNotice.value = '';
  try {
    const result = await applyAgentAction(item.tool, item.args);
    applyNotice.value = (result.ok ? '已执行：' : '执行失败：') + (result.summary || item.tool);
  } catch (reason) {
    applyNotice.value = '执行失败：' + (reason instanceof Error ? reason.message : reason);
  } finally {
    const idx = approvals.value.findIndex((a) => a.tool === item.tool && a.summary === item.summary);
    if (idx >= 0) approvals.value.splice(idx, 1);
  }
}

function denyApprove(index: number) {
  approvals.value.splice(index, 1);
}

function startEdit(row: ChatMessage) {
  editingId.value = row.id;
  editingText.value = row.text || '';
  sendError.value = '';
}

function cancelEdit() {
  editingId.value = '';
  editingText.value = '';
}

async function saveEdit(row: ChatMessage) {
  const text = editingText.value.trim();
  if (!text || editBusy.value || !row.id) return;
  editBusy.value = true;
  sendError.value = '';
  try {
    await chatHideAfter(row.id);
    cancelEdit();
    await loadInitial(false);
    streamingText.value = '';
    await streamChatMessage(text, (chunk) => {
      streamingText.value += chunk;
      void scrollToBottom();
    });
    streamingText.value = '';
    await loadInitial(false);
  } catch (reason) {
    sendError.value = reason instanceof Error ? reason.message : '编辑重发失败';
  } finally {
    editBusy.value = false;
  }
}

async function clearHistory() {
  if (editBusy.value || sending.value) return;
  if (!window.confirm('清空全部对话？旧对话会从历史/搜索中撤下。')) return;
  editBusy.value = true;
  sendError.value = '';
  try {
    await chatReset(new Date().toISOString());
    clearSearch();
    await loadInitial(false);
  } catch (reason) {
    sendError.value = reason instanceof Error ? reason.message : '清空对话失败';
  } finally {
    editBusy.value = false;
  }
}

async function send() {
  const text = draft.value.trim();
  const images = [...pendingImages.value];
  if ((!text && !images.length) || sending.value) return;
  sending.value = true;
  sendError.value = '';
  streamingText.value = '';
  approvals.value = [];
  applyNotice.value = '';
  draft.value = '';
  if (searchingNow.value) clearSearch();
  messages.value.push({
    id: 'temp-user-' + Date.now(),
    role: 'user',
    text: text || '[图片]',
    at: new Date().toISOString(),
    hasImage: images.length > 0,
  });
  await scrollToBottom();
  try {
    await streamChatMessage(text, (chunk) => {
      streamingText.value += chunk;
      void scrollToBottom();
    }, images, (toolName) => {
      toolHint.value = `正在查 ${toolName}…`;
    }, (item) => {
      approvals.value.push(item);
    });
  } catch (reason) {
    sendError.value = reason instanceof Error ? reason.message : '发送失败';
  } finally {
    sending.value = false;
    streamingText.value = '';
    pendingImages.value = [];
    toolHint.value = '';
    await loadInitial(false);
  }
}

onMounted(() => {
  void loadInitial();
  void loadAside();
  void loadModel();
});
</script>

<template>
  <article class="feature-page chat-page">
    <div class="chat-main">
    <header class="chat-head">
      <div>
        <p class="eyebrow">聊天与记忆</p>
        <h1>对话记录</h1>
        <p>查看历史并直接和糯米对话；消息仍写入原来的 chat.db，不另存一份。</p>
      </div>
      <div class="chat-tools">
        <span class="chat-total">共 {{ total }} 条</span>
        <select v-model="modelName" class="chat-model" title="切换模型" @change="applyModel">
          <option v-for="m in modelOptions" :key="m" :value="m">{{ m }}</option>
        </select>
        <button type="button" class="study-open-btn" @click="openStudy" title="在独立窗口打开学习平台">
          📚 学习平台
        </button>
        <button type="button" :disabled="loading" @click="loadInitial(true)">
          {{ loading ? '读取中…' : '刷新' }}
        </button>
        <button type="button" class="quiet" :disabled="editBusy || !total" @click="clearHistory">
          清空
        </button>
      </div>
    </header>

    <section class="chat-toolbar">
      <div class="chat-search">
        <input
          v-model="searchDraft"
          type="search"
          placeholder="搜索聊天记录"
          aria-label="搜索聊天记录"
          @keyup.enter="runSearch"
        />
        <button type="button" :disabled="searching" @click="runSearch">
          {{ searching ? '搜索中…' : '搜索' }}
        </button>
        <button v-if="searchingNow" type="button" class="quiet" @click="clearSearch">
          退出搜索
        </button>
      </div>
      <span v-if="searchingNow" class="chat-search-note">
        “{{ searchTerm }}”找到 {{ searchRows.length }} 条
      </span>
    </section>

    <p v-if="loading && !messages.length" class="muted">正在读取聊天历史…</p>
    <section v-else-if="error && !visibleMessages.length" class="panel study-error">
      <h2>聊天历史暂时没连上</h2>
      <p>{{ error }}</p>
      <button type="button" @click="loadInitial(true)">重试</button>
    </section>

    <section v-else class="panel chat-panel">
      <div ref="logRef" class="chat-log">
        <button
          v-if="!searchingNow && hasMore"
          type="button"
          class="load-earlier"
          :disabled="loadingMore"
          @click="loadEarlier"
        >
          {{ loadingMore ? '读取中…' : '加载更早消息' }}
        </button>

        <p v-if="!visibleMessages.length" class="empty-state">
          {{ searchingNow ? '没有找到匹配的消息。' : '还没有聊天记录。' }}
        </p>

        <template v-for="group in groups" :key="group.day">
          <div class="chat-day"><span>{{ group.label }}</span></div>
          <article
            v-for="row in group.rows"
            :key="row.id"
            class="chat-msg"
            :class="messageClass(row.role)"
          >
            <div class="chat-meta">
              <span>{{ roleLabel(row.role) }}</span>
              <time>{{ timeLabel(row.at) }}</time>
              <button
                v-if="row.role === 'user' && row.id && !row.id.startsWith('temp-') && editingId !== row.id"
                type="button"
                class="chat-edit-btn"
                title="改这条，后面的对话会重来"
                @click="startEdit(row)"
              >编辑</button>
            </div>
            <form v-if="editingId === row.id" class="chat-edit-box" @submit.prevent="saveEdit(row)">
              <textarea v-model="editingText" rows="2" maxlength="4000" aria-label="编辑消息"></textarea>
              <div class="chat-edit-actions">
                <button type="submit" :disabled="editBusy || !editingText.trim()">
                  {{ editBusy ? '重发中…' : '保存并重发' }}
                </button>
                <button type="button" class="quiet" :disabled="editBusy" @click="cancelEdit">取消</button>
                <span class="chat-edit-note">将重开这条之后的对话</span>
              </div>
            </form>
            <p v-else class="chat-text">{{ row.text }}</p>
            <div v-if="row.files?.length" class="chat-files">
              <span v-for="file in row.files" :key="file.name">附件 · {{ file.name }}</span>
            </div>
            <div v-if="row.sticker" class="chat-extra">表情 · {{ row.sticker.name }}</div>
            <div v-if="row.hasImage" class="chat-extra">
              图片{{ row.imageCaption ? ` · ${row.imageCaption}` : '' }}
            </div>
          </article>
        </template>

        <p v-if="sending && !streamingText" class="chat-tool-hint">{{ toolHint || '糯米在想…' }}</p>
        <article v-if="streamingText" class="chat-msg pet streaming">
          <div class="chat-meta"><span>糯米</span><time>正在输入…</time></div>
          <p class="chat-text">{{ streamingText }}</p>
        </article>
      </div>
      <p v-if="error" class="inline-error chat-inline-error">
        读取失败，先显示已有消息：{{ error }}
      </p>
    </section>

    <section v-if="approvals.length || applyNotice" class="chat-approve">
      <p v-if="applyNotice" class="chat-approve-notice">{{ applyNotice }}</p>
      <div v-for="(item, index) in approvals" :key="index" class="chat-approve-item">
        <span class="chat-approve-text">{{ item.summary || item.tool }}</span>
        <span class="chat-approve-actions">
          <button type="button" @click="applyApprove(item)">允许</button>
          <button type="button" class="deny" @click="denyApprove(index)">拒绝</button>
        </span>
      </div>
    </section>

    <section class="chat-composer">
      <div v-if="pendingImages.length" class="chat-pending-images">
        <span v-for="(src, index) in pendingImages" :key="index" class="chat-pending-thumb">
          <img :src="src" alt="待发送图片" />
          <button type="button" class="chat-pending-del" @click="removeImage(index)">×</button>
        </span>
      </div>
      <form @submit.prevent="send">
        <label class="chat-attach-btn" title="发送图片">
          📷
          <input type="file" accept="image/*" multiple hidden @change="onPickImages" />
        </label>
        <input v-model="draft" type="text" placeholder="和糯米说点什么…" :disabled="sending" aria-label="聊天输入" />
        <button type="submit" :disabled="sending || (!draft.trim() && !pendingImages.length)">
          {{ sending ? '糯米在想…' : '发送' }}
        </button>
      </form>
      <p v-if="sendError" class="inline-error chat-send-error">{{ sendError }}</p>
    </section>
    </div>

    <aside class="chat-aside">
      <div class="aside-head">
        <span>今日安排</span>
        <small>{{ todayLabel }}</small>
      </div>

      <div class="aside-card aside-course">
        <template v-if="nextClass">
          <b>{{ nextClass.name }}</b>
          <span>下一节 · {{ nextClass.meta }}</span>
        </template>
        <template v-else>
          <b>没有课</b>
          <span>接下来 7 天</span>
        </template>
      </div>

      <div class="aside-label">
        今日待办<span v-if="todayTodoOpen > 0"> · {{ todayTodoOpen }}</span>
      </div>
      <div class="aside-todos">
        <button
          v-for="t in asideTodoTop"
          :key="t.id"
          type="button"
          class="aside-task"
          :class="{ due: t.overdue }"
          title="打开学习平台看待办"
          @click="openStudy"
        >
          <strong>{{ t.text }}</strong>
          <span>{{ t.overdue ? '已逾期' : t.when }}</span>
        </button>
        <p v-if="!asideTodoTop.length" class="aside-empty">今天没有待办</p>
      </div>

      <button type="button" class="aside-all" @click="openStudy">查看完整学习平台 ›</button>
    </aside>
  </article>
</template>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: row;
  gap: 16px;
  align-items: stretch;
}
.chat-main {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.chat-model {
  max-width: 150px;
  padding: 3px 8px;
  border: 1px solid rgba(40, 106, 132, 0.22);
  border-radius: 8px;
  background: #fff;
  color: #2f5e70;
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
}
.chat-aside {
  flex: 0 0 264px;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  border-radius: 18px;
  background: var(--paper-2, #fffaf0);
  border: 2px solid var(--paper, #f3e6cf);
  box-shadow: var(--shadow-paper, 0 8px 20px rgba(60, 40, 20, 0.12));
  color: var(--ink, #4a3f2f);
  font-size: 12.5px;
}
.aside-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  font-family: var(--font-display, inherit);
  font-size: 15px;
  color: var(--deep-2, #2c498b);
}
.aside-head small {
  font-size: 11px;
  font-weight: normal;
  color: var(--ink-3, #9a8667);
}
.aside-card {
  border-radius: 14px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: linear-gradient(135deg, var(--sky-soft, #eaf1ff), #fff);
  border: 1.5px solid var(--line-2, #dbe6f5);
}
.aside-card b {
  font-size: 14px;
  color: var(--deep-2, #2c498b);
}
.aside-card span {
  font-size: 11.5px;
  color: var(--ink-3, #8491b1);
}
.aside-label {
  font-size: 11px;
  letter-spacing: 1px;
  color: var(--ink-3, #9a8667);
}
.aside-todos {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.aside-task {
  text-align: left;
  border: 0;
  border-radius: 10px;
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 1px;
  cursor: pointer;
  background: var(--cream-soft, #fbf3e2);
}
.aside-task strong {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink, #4a3f2f);
}
.aside-task span {
  font-size: 10.5px;
  color: var(--ink-3, #9a8667);
}
.aside-task.due {
  background: var(--coral-soft, #fde8ec);
}
.aside-task.due strong {
  color: #b65468;
}
.aside-empty {
  margin: 0;
  padding: 6px 2px;
  font-size: 11.5px;
  color: var(--ink-3, #9a8667);
}
.aside-all {
  margin-top: auto;
  border: 0;
  border-radius: 999px;
  padding: 8px;
  font-weight: 600;
  color: #fff;
  cursor: pointer;
  background: linear-gradient(135deg, #6e8ad4, #3b5ea8);
}
.chat-edit-btn {
  border: 0;
  background: transparent;
  color: var(--ink-3, #8491b1);
  font-size: 11px;
  cursor: pointer;
  padding: 0 4px;
}
.chat-edit-btn:hover {
  color: var(--deep-2, #2c498b);
  text-decoration: underline;
}
.chat-edit-box {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}
.chat-edit-box textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 8px;
  padding: 7px 9px;
  font: inherit;
  resize: vertical;
  background: #fff;
  color: var(--ink, #4a3f2f);
}
.chat-edit-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.chat-edit-actions button {
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 999px;
  padding: 4px 12px;
  font-size: 11.5px;
  cursor: pointer;
  background: linear-gradient(135deg, #6e8ad4, #3b5ea8);
  color: #fff;
}
.chat-edit-actions button.quiet {
  background: transparent;
  color: var(--ink-3, #8491b1);
}
.chat-edit-note {
  font-size: 11px;
  color: var(--ink-3, #9a8667);
}
@media (max-width: 820px) {
  .chat-page {
    flex-direction: column;
  }
  .chat-aside {
    order: -1;
    flex: none;
    max-height: 42vh;
  }
}
</style>
