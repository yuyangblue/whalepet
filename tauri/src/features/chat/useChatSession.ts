/* 聊天页核心会话：历史加载/搜索、发送流式回复、审批动作、编辑重发、图片压缩与消息分组。 */
import { computed, nextTick, ref } from 'vue';
import {
  applyAgentAction, chatHideAfter, fetchChatCount, fetchChatPage, searchChatMessages, streamChatMessage,
} from './api';
import type { ChatMessage } from './types';

export interface ApprovalItem {
  tool: string;
  args: unknown;
  summary: string;
}

export function useChatSession() {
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
  const approvals = ref<ApprovalItem[]>([]);
  const applyNotice = ref('');
  const editingId = ref('');
  const editingText = ref('');
  const editBusy = ref(false);

  /* ---------- 展示辅助 ---------- */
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

  /* ---------- 滚动 / 历史 ---------- */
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

  /* ---------- 搜索 ---------- */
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

  /* ---------- 输入与图片 ---------- */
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

  /* ---------- 审批动作 ---------- */
  async function applyApprove(item: ApprovalItem) {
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

  /* ---------- 编辑重发 ---------- */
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

  /* ---------- 发送 ---------- */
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

  return {
    messages, total, hasMore, loading, loadingMore, error,
    searchDraft, searchTerm, searchRows, searching, logRef,
    draft, draftEl, sending, sendError, streamingText, pendingImages, toolHint,
    approvals, applyNotice, editingId, editingText, editBusy,
    searchingNow, visibleMessages, groups,
    isPetRole, roleLabel, messageClass, timeLabel,
    autoGrow, onDraftKeydown, loadInitial, loadEarlier, runSearch, clearSearch,
    onPickImages, removeImage, applyApprove, denyApprove,
    startEdit, cancelEdit, saveEdit, send,
  };
}
