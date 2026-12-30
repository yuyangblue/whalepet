<script setup lang="ts">
import { invoke } from '@tauri-apps/api/core';
import { nextTick, onMounted, ref } from 'vue';
import { fetchChatPage, sendChatMessage } from '../chat/api';
import type { ChatMessage } from '../chat/types';

// 小蓝单里的「简略聊天」：只做最近历史 + 发送，比放大聊天窗轻量
const rows = ref<ChatMessage[]>([]);
const draft = ref('');
const sending = ref(false);
const err = ref('');
const logRef = ref<HTMLElement | null>(null);

function timeLabel(value: string): string {
  return value.replace('T', ' ').slice(11, 16);
}
function roleClass(role: string): string {
  return role === 'user' ? 'me' : role === 'pet' ? 'pet' : 'sys';
}

async function scroll() {
  await nextTick();
  if (logRef.value) logRef.value.scrollTop = logRef.value.scrollHeight;
}

async function load() {
  try {
    const page = await fetchChatPage(30);
    rows.value = page.rows;
    await scroll();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '读取历史失败';
  }
}

async function send() {
  const text = draft.value.trim();
  if (!text || sending.value) return;
  sending.value = true;
  err.value = '';
  draft.value = '';
  rows.value.push({ id: 'tmp-' + Date.now(), role: 'user', text, at: new Date().toISOString() });
  await scroll();
  try {
    const result = await sendChatMessage(text);
    rows.value.push({ id: 'r-' + Date.now(), role: 'pet', text: result.reply, at: new Date().toISOString() });
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '发送失败';
  } finally {
    sending.value = false;
    await scroll();
  }
}

async function openFullChat() {
  await invoke('open_main_feature', { feature: 'chat' });
  await invoke('hide_compact_panel');
}

onMounted(load);
defineExpose({ reload: load });
</script>

<template>
  <div class="cchat">
    <div class="cchat-head">
      <span>和糯米聊天</span>
      <button type="button" class="cchat-expand" @click="openFullChat">⤢ 放大聊天平台</button>
    </div>
    <div ref="logRef" class="cchat-log">
      <p v-if="!rows.length" class="cchat-empty">还没有聊天记录，和糯米说句话吧。</p>
      <div v-for="m in rows" :key="m.id" class="cchat-row" :class="roleClass(m.role)">
        <div class="cchat-bubble">{{ m.text }}</div>
        <time>{{ timeLabel(m.at) }}</time>
      </div>
      <p v-if="sending" class="cchat-typing">糯米在想…</p>
    </div>
    <p v-if="err" class="cchat-err">{{ err }}</p>
    <form class="cchat-input" @submit.prevent="send">
      <input v-model="draft" placeholder="和糯米说句话…" :disabled="sending" />
      <button type="submit" :disabled="sending || !draft.trim()">{{ sending ? '…' : '发送' }}</button>
    </form>
  </div>
</template>

<style scoped>
.cchat { display: flex; flex-direction: column; height: 100%; min-height: 0; gap: 8px; }
.cchat-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex: none; font-size: 11.5px; color: #6b7a9c; padding: 1px 2px; }
.cchat-expand { border: 1px solid rgba(59, 94, 168, 0.22); border-radius: 999px; background: #fff; color: #3b5ea8; font: inherit; font-size: 11px; padding: 3px 10px; cursor: pointer; }
.cchat-expand:hover { background: #eef3fb; }
.cchat-log { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; padding: 2px; }
.cchat-empty { font-size: 11.5px; color: #8491b1; text-align: center; padding: 20px 0; }
.cchat-row { display: flex; flex-direction: column; gap: 2px; max-width: 82%; }
.cchat-row.me { margin-left: auto; align-items: flex-end; }
.cchat-row time { font-size: 9px; color: #b0b8c8; }
.cchat-bubble { padding: 7px 11px; border-radius: 12px; font-size: 12px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
.cchat-row.pet .cchat-bubble { background: #fff; border: 1px solid rgba(59, 94, 168, 0.14); color: #2f3e5c; border-bottom-left-radius: 5px; }
.cchat-row.me .cchat-bubble { background: linear-gradient(135deg, #fde8ec, #fff); border: 1px solid rgba(229, 138, 156, 0.35); color: #5a3b44; border-bottom-right-radius: 5px; }
.cchat-row.sys .cchat-bubble { background: #eef3fb; color: #6b7a9c; }
.cchat-typing { font-size: 11px; color: #8491b1; padding-left: 4px; }
.cchat-err { font-size: 11px; color: #b65468; margin: 0; }
.cchat-input { display: flex; gap: 6px; flex: none; }
.cchat-input input { flex: 1; min-width: 0; border: 1px solid rgba(40, 106, 132, 0.2); border-radius: 999px; padding: 8px 12px; font: inherit; font-size: 12px; color: #2f5e70; background: #fff; outline: none; }
.cchat-input button { border: 0; border-radius: 999px; padding: 0 16px; background: linear-gradient(135deg, #6e8ad4, #3b5ea8); color: #fff; font: inherit; font-weight: 600; cursor: pointer; }
.cchat-input button:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
