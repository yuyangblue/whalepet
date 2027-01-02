<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue';
import { applyAgentAction, chatHideAfter, fetchChatCount, fetchChatPage, searchChatMessages, streamChatMessage } from './api';
import { fetchStudyState, fetchStudyTodos } from '../study/api';
import { getJson, postJson } from '../../shared/api';
import { openFeature } from '../../shared/nav';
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
const draftEl = ref<HTMLTextAreaElement | null>(null);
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
const modelBase = ref('');
const modelKeySet = ref(false);
const modelLoaded = ref(false);
const modelDefaultBase = ref('');
const modelDefaultModel = ref('');

// 输入条旁边内置的模型配置小框
const cfgOpen = ref(false);
const cfgBase = ref('');
const cfgKey = ref('');
const cfgModel = ref('');
const cfgBusy = ref(false);
const cfgMsg = ref('');
const cfgMsgBad = ref(false);
const cfgPop = ref<HTMLElement | null>(null);
const cfgBtn = ref<HTMLElement | null>(null);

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

async function openTimetable() {
  try {
    await invoke('open_study_view', { view: 'plan' });
  } catch {
    await openStudy();
  }
}

async function loadModel() {
  try {
    const data = await getJson<{
      ok: boolean; model?: string; base?: string; keySet?: boolean;
      defaultBase?: string; defaultModel?: string;
    }>('/api/settings/model');
    if (data && data.ok) {
      if (data.model) {
        modelName.value = data.model;
        if (!modelOptions.value.includes(data.model)) modelOptions.value.unshift(data.model);
      }
      modelBase.value = data.base || '';
      modelKeySet.value = !!data.keySet;
      modelDefaultBase.value = data.defaultBase || '';
      modelDefaultModel.value = data.defaultModel || '';
      modelLoaded.value = true;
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

function openSettings() {
  cfgOpen.value = false;
  openFeature('settings', 'model');
}

function openModelConfig() {
  cfgBase.value = modelBase.value || modelDefaultBase.value || 'https://api.deepseek.com';
  cfgModel.value = modelName.value || modelDefaultModel.value || 'deepseek-chat';
  cfgKey.value = '';
  cfgMsg.value = '';
  cfgMsgBad.value = false;
  cfgOpen.value = true;
}
function toggleModelConfig() {
  if (cfgOpen.value) {
    cfgOpen.value = false;
    return;
  }
  openModelConfig();
}
function notifyModelChanged() {
  window.dispatchEvent(new CustomEvent('whalepet:model-changed'));
}
async function saveModelConfig() {
  if (cfgBusy.value) return;
  cfgBusy.value = true;
  cfgMsg.value = '';
  cfgMsgBad.value = false;
  const payload: Record<string, string> = {
    base: cfgBase.value.trim(),
    model: cfgModel.value.trim(),
  };
  const key = cfgKey.value.trim();
  if (key) payload.key = key;
  try {
    const data = await postJson<{ ok: boolean; err?: string }>('/api/settings/model', payload);
    if (data && data.ok) {
      cfgKey.value = '';
      cfgMsg.value = key ? '已保存，Key 已加密保存' : '已保存';
      await loadModel();
      if (modelBase.value && !cfgBase.value) cfgBase.value = modelBase.value;
      notifyModelChanged();
    } else {
      cfgMsg.value = '保存失败：' + ((data && data.err) || '未知错误');
      cfgMsgBad.value = true;
    }
  } catch (reason) {
    cfgMsg.value = '保存失败：' + (reason instanceof Error ? reason.message : reason);
    cfgMsgBad.value = true;
  } finally {
    cfgBusy.value = false;
  }
}
async function testModelConfig() {
  if (cfgBusy.value) return;
  cfgBusy.value = true;
  cfgMsg.value = '正在连接…';
  cfgMsgBad.value = false;
  const payload: Record<string, string> = { base: cfgBase.value.trim() };
  const key = cfgKey.value.trim();
  if (key) payload.key = key;
  try {
    const data = await postJson<{ ok: boolean; err?: string }>('/api/settings/model/test', payload);
    if (data && data.ok) {
      cfgMsg.value = '连接正常，可以聊天了';
    } else {
      cfgMsg.value = '连接失败：' + ((data && data.err) || '检查 Key / 地址');
      cfgMsgBad.value = true;
    }
  } catch (reason) {
    cfgMsg.value = '连接失败：' + (reason instanceof Error ? reason.message : reason);
    cfgMsgBad.value = true;
  } finally {
    cfgBusy.value = false;
  }
}
async function clearModelKey() {
  if (cfgBusy.value) return;
  cfgBusy.value = true;
  cfgMsg.value = '';
  cfgMsgBad.value = false;
  try {
    const data = await postJson<{ ok: boolean }>('/api/settings/model/clear', {});
    if (data && data.ok) {
      cfgKey.value = '';
      cfgMsg.value = '已清除密钥';
      await loadModel();
      notifyModelChanged();
    } else {
      cfgMsg.value = '清除失败';
      cfgMsgBad.value = true;
    }
  } catch (reason) {
    cfgMsg.value = '清除失败：' + (reason instanceof Error ? reason.message : reason);
    cfgMsgBad.value = true;
  } finally {
    cfgBusy.value = false;
  }
}
function onDocMouseDown(event: MouseEvent) {
  if (!cfgOpen.value) return;
  const target = event.target as Node | null;
  if (!target) return;
  if (cfgPop.value && cfgPop.value.contains(target)) return;
  if (cfgBtn.value && cfgBtn.value.contains(target)) return;
  cfgOpen.value = false;
}
function onDocKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && cfgOpen.value) cfgOpen.value = false;
}
function onModelChanged() {
  void loadModel();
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
    return dd < 0 ? `逾期 ${-dd} 天` : dd === 0 ? '今天' : dd === 1 ? '明天' : t.date.slice(5);
  }
  if (t.at) {
    const dd = dayDiffLocal(t.at.slice(0, 10));
    const hm = t.at.slice(11, 16);
    const day = dd < 0 ? `逾期 ${-dd} 天 ` : dd === 0 ? '今天 ' : dd === 1 ? '明天 ' : `${t.at.slice(5, 10)} `;
    return day + hm;
  }
  return '';
}
const openTodoCount = computed(() => sideTodos.value.filter((t) => !t.done).length);
const asideTodoTop = computed(() => {
  const overdueSet = new Set(sideOverdue.value);
  return sideTodos.value
    .filter((t) => !t.done)
    .slice()
    .sort((a, b) => {
      const ka = a.at || (a.date ? a.date + 'T23:59' : '9999');
      const kb = b.at || (b.date ? b.date + 'T23:59' : '9999');
      return ka < kb ? -1 : ka > kb ? 1 : 0;
    })
    .slice(0, 4)
    .map((t) => {
      const when = todoWhen(t);
      return {
        id: t.id,
        text: t.text,
        when,
        overdue: overdueSet.has(t.id) || when.startsWith('逾期'),
      };
    });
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

function autoGrow() {
  const el = draftEl.value;
  if (!el) return;
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 132) + 'px';
}

function onDraftKeydown(event: KeyboardEvent) {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229) return;
  event.preventDefault();
  if (!sending.value) void send();
}

function isPetRole(role: string): boolean {
  // 主动陪伴等后台消息历史里存的是 assistant，展示和正常糯米回复一致
  return role === 'pet' || role === 'assistant';
}

function roleLabel(role: string): string {
  if (role === 'user') return '我';
  if (isPetRole(role)) return '糯米';
  return role === 'err' ? '系统' : '记录';
}

function messageClass(role: string): string {
  if (role === 'user') return 'mine';
  if (isPetRole(role)) return 'pet';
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
    await nextTick();
    autoGrow();
  }
}

onMounted(() => {
  void loadInitial();
  void loadAside();
  void loadModel();
  document.addEventListener('mousedown', onDocMouseDown);
  document.addEventListener('keydown', onDocKeydown);
  window.addEventListener('whalepet:model-changed', onModelChanged);
});
onUnmounted(() => {
  document.removeEventListener('mousedown', onDocMouseDown);
  document.removeEventListener('keydown', onDocKeydown);
  window.removeEventListener('whalepet:model-changed', onModelChanged);
});
</script>

<template>
  <article class="feature-page chat-page">
    <div class="chat-main">
    <section class="chat-toolbar">
      <div class="chat-search">
        <svg class="chat-search-ico" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <circle cx="11" cy="11" r="6.5" />
          <path d="M20 20l-4.2-4.2" />
        </svg>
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
      <span v-else class="chat-total">共 {{ total }} 条</span>
    </section>

    <p v-if="loading && !messages.length" class="muted">正在读取聊天历史…</p>
    <section v-else-if="error && !visibleMessages.length" class="panel study-error">
      <h2>聊天历史暂时没连上</h2>
      <p>{{ error }}</p>
      <button type="button" @click="loadInitial(true)">重试</button>
    </section>

    <section v-else class="panel chat-panel">
      <div class="nb-rings" aria-hidden="true"></div>
      <div class="nb-tabs" aria-hidden="true"><i></i><i></i><i></i></div>
      <span class="nb-star" aria-hidden="true">✦</span>
      <img class="nb-whale" src="/icon-whale.png" alt="" aria-hidden="true" />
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
            <img v-if="isPetRole(row.role)" class="chat-avatar" src="/icon-whale.png" alt="糯米" />
            <span v-else-if="row.role === 'user'" class="chat-avatar me" aria-hidden="true">我</span>
            <div class="chat-body">
              <div class="chat-meta">
                <span class="chat-role">{{ roleLabel(row.role) }}</span>
                <time>{{ timeLabel(row.at) }}</time>
                <button
                  v-if="row.role === 'user' && row.id && !row.id.startsWith('temp-') && editingId !== row.id"
                  type="button"
                  class="chat-edit-btn"
                  title="改这条，后面的对话会重来"
                  @click="startEdit(row)"
                >编辑</button>
              </div>
              <div class="chat-bubble">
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
              </div>
            </div>
          </article>
        </template>

        <article
          v-if="modelLoaded && !modelKeySet && !searchingNow"
          class="chat-msg pet chat-setup-tip"
        >
          <img class="chat-avatar" src="/icon-whale.png" alt="糯米" />
          <div class="chat-body">
            <div class="chat-meta"><span class="chat-role">糯米</span><time>还没配置模型</time></div>
            <div class="chat-bubble">
              <p class="chat-text">
                我还连不上大模型呢～先点
                <button type="button" class="chat-setup-link" @click="openSettings">「去设置里填 API Key」</button>
                配好，我就能陪你聊天、记待办、查学习进度啦。
              </p>
            </div>
          </div>
        </article>

        <p v-if="sending && !streamingText" class="chat-thinking">
          <span class="chat-typing-dots" aria-hidden="true"><i></i><i></i><i></i></span>
          <span>{{ toolHint || '糯米在想…' }}</span>
        </p>
        <article v-if="streamingText" class="chat-msg pet streaming">
          <img class="chat-avatar" src="/icon-whale.png" alt="糯米" />
          <div class="chat-body">
            <div class="chat-meta"><span class="chat-role">糯米</span><time>正在输入…</time></div>
            <div class="chat-bubble">
              <p class="chat-text">{{ streamingText }}<span class="chat-caret" aria-hidden="true"></span></p>
            </div>
          </div>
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
        <label class="chat-attach-btn" title="发送图片（可多选，最多 4 张）" aria-label="发送图片">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M4 8.5h3.2L8.8 6h6.4l1.6 2.5H20V19H4z" />
            <circle cx="12" cy="13.4" r="3.2" />
          </svg>
          <input type="file" accept="image/*" multiple hidden @change="onPickImages" />
        </label>
        <textarea
          ref="draftEl"
          v-model="draft"
          class="chat-input"
          rows="1"
          placeholder="和糯米说点什么…"
          title="Enter 发送，Shift+Enter 换行"
          :disabled="sending"
          aria-label="聊天输入"
          @input="autoGrow"
          @keydown="onDraftKeydown"
        ></textarea>
        <select v-model="modelName" class="chat-model" title="切换模型" aria-label="切换模型" @change="applyModel">
          <option v-for="m in modelOptions" :key="m" :value="m">{{ m }}</option>
        </select>
        <button
          ref="cfgBtn"
          type="button"
          class="chat-model-cfg"
          :class="{ on: cfgOpen }"
          title="配置模型（接口地址 / API Key / 模型）"
          aria-label="配置模型"
          aria-haspopup="dialog"
          :aria-expanded="cfgOpen"
          @click="toggleModelConfig"
        >⚙</button>
        <button type="submit" :disabled="sending || (!draft.trim() && !pendingImages.length)">
          <span>{{ sending ? '发送中' : '发送' }}</span>
        </button>
      </form>
      <div
        v-if="cfgOpen"
        ref="cfgPop"
        class="chat-model-pop"
        role="dialog"
        aria-label="模型配置"
        @keydown.enter.prevent="saveModelConfig"
        @keydown.esc.stop="cfgOpen = false"
      >
        <div class="chat-model-pop-head">
          <b>模型配置</b>
          <button type="button" class="chat-model-pop-x" aria-label="关闭模型配置" @click="cfgOpen = false">×</button>
        </div>
        <p v-if="!modelKeySet" class="chat-model-pop-hint">还没配置 API Key，填好保存就能开始聊天。</p>
        <label class="chat-model-field">
          接口地址
          <input v-model="cfgBase" type="text" placeholder="https://api.deepseek.com" autocomplete="off" />
        </label>
        <label class="chat-model-field">
          API Key
          <input
            v-model="cfgKey"
            type="password"
            autocomplete="off"
            :placeholder="modelKeySet ? '已设置，留空不改' : 'sk-…'"
          />
        </label>
        <label class="chat-model-field">
          模型
          <input v-model="cfgModel" type="text" list="chatModelList" placeholder="deepseek-chat" autocomplete="off" />
          <datalist id="chatModelList">
            <option v-for="m in modelOptions" :key="m" :value="m"></option>
          </datalist>
        </label>
        <div class="chat-model-pop-actions">
          <button type="button" class="pri" :disabled="cfgBusy" @click="saveModelConfig">
            {{ cfgBusy ? '处理中…' : '保存配置' }}
          </button>
          <button type="button" :disabled="cfgBusy" @click="testModelConfig">测一下</button>
          <button v-if="modelKeySet" type="button" class="danger" :disabled="cfgBusy" @click="clearModelKey">清除密钥</button>
        </div>
        <p v-if="cfgMsg" class="chat-model-pop-msg" :class="{ bad: cfgMsgBad }" role="status">{{ cfgMsg }}</p>
      </div>
      <p v-if="sendError" class="inline-error chat-send-error">{{ sendError }}</p>
    </section>
    </div>

    <aside class="chat-aside">
      <div class="aside-head">
        <span>今日安排</span>
        <small>{{ todayLabel }}</small>
      </div>

      <button type="button" class="aside-card aside-course" title="打开完整课表" @click="openTimetable">
        <template v-if="nextClass">
          <b>{{ nextClass.name }}</b>
          <span>下一节 · {{ nextClass.meta }}</span>
        </template>
        <template v-else>
          <b>没有课</b>
          <span>接下来 7 天</span>
        </template>
        <em class="aside-course-more">看课表</em>
      </button>

      <div class="aside-label">
        待办 <span v-if="openTodoCount > 0">{{ openTodoCount }}</span>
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
          <span>{{ t.when || (t.overdue ? '已逾期' : '待办') }}</span>
        </button>
        <p v-if="!asideTodoTop.length" class="aside-empty">暂时没有待办</p>
      </div>

      <button type="button" class="aside-all" @click="openStudy">打开学习平台</button>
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
  padding: 4px 10px;
  border: 1px solid var(--line, rgba(40, 106, 132, 0.22));
  border-radius: 999px;
  background: var(--paper-2, #fff);
  color: var(--ink-2, #2f5e70);
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease;
}
.chat-model:hover,
.chat-model:focus {
  outline: none;
  border-color: var(--deep, #6e8ad4);
  box-shadow: 0 0 0 3px rgba(110, 138, 212, .12);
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
  background: linear-gradient(135deg, var(--sky-soft, #eaf1ff), var(--paper-2, #fff));
  border: 1.5px solid var(--line-2, #dbe6f5);
  font: inherit;
  text-align: left;
  color: inherit;
}
button.aside-card {
  cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease;
}
button.aside-card:hover {
  border-color: var(--deep, #6e8ad4);
  box-shadow: 0 6px 14px -10px rgba(59, 94, 168, .5);
}
button.aside-card:focus-visible {
  outline: 2px solid rgba(110, 138, 212, .55);
  outline-offset: 1px;
}
.aside-course-more {
  align-self: flex-end;
  margin-top: 2px;
  font-style: normal;
  font-size: 10px;
  color: var(--deep, #5b78c7);
  white-space: nowrap;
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
  transition: background .15s ease, transform .15s ease, box-shadow .15s ease;
}
.aside-task:hover {
  background: var(--cream, #f6d98b);
  transform: translateY(-1px);
  box-shadow: 0 5px 12px -8px rgba(59, 94, 168, .45);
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
  background: linear-gradient(135deg, #7a95d6, #3b5ea8);
  box-shadow: 0 7px 14px -9px rgba(59, 94, 168, .7);
  transition: transform .15s ease, filter .15s ease;
}
.aside-all:hover {
  filter: brightness(1.07);
  transform: translateY(-1px);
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
  background: var(--paper-2, #fff);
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
