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
  const v = String(value || '');
  return /T\d{2}:\d{2}/.test(v) ? v.replace('T', ' ').slice(11, 16) : '';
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
      <div class="cchat-title">
        <img class="cchat-ava" src="/icon-whale.png" alt="" />
        <div>
          <b>和糯米聊天</b>
          <small>在线 · 随时陪你聊两句</small>
        </div>
      </div>
      <button type="button" class="cchat-expand" title="放大聊天平台" @click="openFullChat">⤢ 放大聊天平台</button>
    </div>

    <div ref="logRef" class="cchat-log">
      <p v-if="!rows.length && !sending" class="cchat-empty">
        <img src="/icon-whale.png" alt="" />
        <span>还没有聊天记录<br />和糯米说句话吧</span>
      </p>
      <div v-for="m in rows" :key="m.id" class="cchat-row" :class="roleClass(m.role)">
        <img
          v-if="roleClass(m.role) === 'pet'"
          class="cchat-mini-ava"
          src="/icon-whale.png"
          alt=""
        />
        <div class="cchat-body">
          <div class="cchat-bubble">{{ m.text }}</div>
          <time v-if="timeLabel(m.at)">{{ timeLabel(m.at) }}</time>
        </div>
      </div>
      <div v-if="sending" class="cchat-row pet cchat-typing">
        <img class="cchat-mini-ava" src="/icon-whale.png" alt="" />
        <div class="cchat-typing-bubble"><i></i><i></i><i></i></div>
      </div>
    </div>

    <p v-if="err" class="cchat-err">{{ err }}</p>
    <form class="cchat-input" @submit.prevent="send">
      <input v-model="draft" placeholder="和糯米说句话…" :disabled="sending" aria-label="和小桌宠聊天" />
      <button type="submit" :disabled="sending || !draft.trim()">{{ sending ? '…' : '发送' }}</button>
    </form>
  </div>
</template>

<style scoped>
.cchat {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  gap: 7px;
}

.cchat-head {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 1px 2px;
}
.cchat-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.cchat-ava {
  width: 30px;
  height: 30px;
  flex: none;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
  border: 1.5px solid #fff;
  box-shadow: 0 3px 8px rgba(59, 94, 168, .2);
}
.cchat-title b {
  display: block;
  font-size: 12.5px;
  color: #2c498b;
  line-height: 1.3;
}
.cchat-title small {
  display: block;
  font-size: 9.5px;
  color: #8491b1;
  line-height: 1.3;
}
.cchat-expand {
  flex: none;
  border: 1px solid rgba(59, 94, 168, .22);
  border-radius: 999px;
  background: #fff;
  color: #3b5ea8;
  font: inherit;
  font-size: 10.5px;
  padding: 4px 10px;
  cursor: pointer;
  box-shadow: 0 3px 8px -4px rgba(59, 94, 168, .35);
}
.cchat-expand:hover {
  background: #eef3fb;
}

.cchat-log {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 9px 8px;
  border-radius: 14px;
  border: 1px solid rgba(40, 106, 132, .09);
  background:
    radial-gradient(circle at 88% 6%, rgba(173, 221, 239, .22), transparent 42%),
    linear-gradient(180deg, rgba(255, 255, 255, .55), rgba(247, 251, 254, .72));
}

.cchat-empty {
  margin: auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  line-height: 1.6;
  color: #8491b1;
  text-align: center;
}
.cchat-empty img {
  width: 42px;
  height: 42px;
  border-radius: 50%;
  opacity: .85;
}

.cchat-row {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  max-width: 90%;
}
.cchat-row.pet {
  align-self: flex-start;
}
.cchat-row.me {
  align-self: flex-end;
  flex-direction: row-reverse;
}
.cchat-row.sys {
  align-self: center;
  max-width: 96%;
}
.cchat-mini-ava {
  width: 22px;
  height: 22px;
  flex: none;
  margin-top: 1px;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
  border: 1px solid #fff;
  box-shadow: 0 2px 6px rgba(59, 94, 168, .16);
}
.cchat-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.cchat-row.me .cchat-body {
  align-items: flex-end;
}
.cchat-row.sys .cchat-body {
  align-items: center;
}
.cchat-bubble {
  padding: 7px 11px;
  border-radius: 13px;
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
  box-shadow: 0 4px 10px -8px rgba(59, 94, 168, .35);
}
.cchat-row.pet .cchat-bubble {
  background: #fff;
  border: 1px solid rgba(59, 94, 168, .13);
  color: #2f3e5c;
  border-bottom-left-radius: 4px;
}
.cchat-row.me .cchat-bubble {
  background: linear-gradient(135deg, #ffe6ec, #fff6f8);
  border: 1px solid rgba(229, 138, 156, .35);
  color: #5a3b44;
  border-bottom-right-radius: 4px;
}
.cchat-row.sys .cchat-bubble {
  padding: 4px 12px;
  border-radius: 999px;
  background: rgba(110, 138, 212, .1);
  color: #5d7098;
  font-size: 10.5px;
  box-shadow: none;
  text-align: center;
}
.cchat-row time {
  padding: 0 3px;
  font-size: 9px;
  color: #b0b8c8;
}

.cchat-typing-bubble {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 9px 12px;
  border-radius: 13px 13px 13px 4px;
  background: #fff;
  border: 1px solid rgba(59, 94, 168, .13);
}
.cchat-typing-bubble i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #a8b6d8;
  animation: cchat-bounce 1.1s infinite ease-in-out;
}
.cchat-typing-bubble i:nth-child(2) {
  animation-delay: .15s;
}
.cchat-typing-bubble i:nth-child(3) {
  animation-delay: .3s;
}
@keyframes cchat-bounce {
  0%, 60%, 100% { transform: translateY(0); opacity: .55; }
  30% { transform: translateY(-3px); opacity: 1; }
}

.cchat-err {
  flex: none;
  margin: 0;
  padding: 4px 8px;
  border-radius: 8px;
  background: rgba(229, 138, 156, .12);
  font-size: 10.5px;
  color: #b65468;
}

.cchat-input {
  flex: none;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 3px 3px 5px;
  border: 1px solid rgba(40, 106, 132, .18);
  border-radius: 999px;
  background: #fff;
  box-shadow: 0 5px 14px -9px rgba(59, 94, 168, .4);
  transition: border-color .16s, box-shadow .16s;
}
.cchat-input:focus-within {
  border-color: #6e8ad4;
  box-shadow: 0 0 0 3px rgba(110, 138, 212, .13), 0 5px 14px -9px rgba(59, 94, 168, .4);
}
.cchat-input input {
  flex: 1;
  min-width: 0;
  border: 0;
  outline: none;
  background: transparent;
  padding: 7px 8px;
  font: inherit;
  font-size: 12px;
  color: #2f5e70;
}
.cchat-input input::placeholder {
  color: #a9b6c9;
}
.cchat-input button {
  flex: none;
  border: 0;
  border-radius: 999px;
  padding: 7px 15px;
  background: linear-gradient(135deg, #6e8ad4, #3b5ea8);
  color: #fff;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 4px 10px -5px rgba(59, 94, 168, .6);
}
.cchat-input button:hover:not(:disabled) {
  filter: brightness(1.06);
}
.cchat-input button:disabled {
  opacity: .45;
  cursor: not-allowed;
  box-shadow: none;
}
</style>
