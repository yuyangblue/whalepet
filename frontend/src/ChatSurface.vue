<template>
  <div id="chatWrap" @dragover.prevent @drop.prevent="onDrop">
    <div id="chatLog" ref="log" @scroll.passive="onScroll">
      <ChatLog :state="state" :actions="actions" :quote="quote">
      <div v-if="state.progress === 'typing'" class="msg pet typing" role="status" aria-label="正在回复">
        <span></span><span></span><span></span>
      </div>
      <div v-else-if="state.progress === 'streaming'" class="msg pet streaming">
        <span class="stx">{{ state.streamText }}</span>
      </div>
      </ChatLog>
    </div>
    <button id="chatNewMsg" type="button" :hidden="!showJump" :class="{ 'has-new': unread }"
      :aria-label="unread ? '有新消息，回到底部' : '回到底部'" @click="scrollToEnd">
      <i v-if="unread" class="jump-dot" aria-hidden="true"></i>{{ unread ? '有新消息' : '回到底部' }} <span class="jump-arrow" aria-hidden="true">↓</span>
    </button>
  </div>
  <ChatComposer ref="composer" :show-chips="state.showChips" :empty="state.empty" :busy="state.busy"
    :can-stop="state.canStop" :on-send="actions.send" :on-stop="actions.stop" :on-sent="scrollAfterSend" />
</template>

<script setup lang="ts">
import { nextTick, ref } from 'vue'
import ChatComposer from './ChatComposer.vue'
import ChatLog from './ChatLog.vue'
import type { ChatActions, ChatSurfaceState } from './types'

defineProps<{ state: ChatSurfaceState; actions: ChatActions }>()
const log = ref<HTMLDivElement>()
const composer = ref<InstanceType<typeof ChatComposer>>()
const unread = ref(false)
const showJump = ref(false)
/* v192：窗口刚打开时列表还停在顶部，历史一长就停在最老那条上。
   第一次填内容不管多长都先贴到底部，之后才按「原本是否在底部」决定跟不跟。 */
let painted = false

function atEnd() {
  const el = log.value
  return !el || el.scrollHeight - el.scrollTop - el.clientHeight < 48
}

function refreshJump() {
  const el = log.value
  showJump.value = !!el && el.clientHeight > 0 && !atEnd()
}

function onScroll() {
  if (atEnd()) unread.value = false
  refreshJump()
}

function scrollToEnd() {
  if (log.value) log.value.scrollTop = log.value.scrollHeight
  unread.value = false
  showJump.value = false
}

function setUnread(on: boolean) {
  unread.value = !!on
  if (on) showJump.value = true
  else refreshJump()
}

async function scrollAfterSend() {
  await nextTick()
  scrollToEnd()
}

async function updateScroll(update: () => void, announcesMessage = true) {
  const follow = atEnd() || !painted
  const top = log.value?.scrollTop ?? 0
  update()
  await nextTick()
  if (follow) scrollToEnd()
  else if (log.value) {
    log.value.scrollTop = top
    if (announcesMessage) unread.value = true
  }
  /* 页面藏着时量不到高度（主窗还没切到聊天页），别当成「已经画过」 */
  if (log.value && log.value.clientHeight > 0) painted = true
  refreshJump()
}

function quote(text: string) {
  const one = text.replace(/\s+/g, ' ').trim()
  const excerpt = one.length > 42 ? one.slice(0, 42) + '…' : one
  composer.value?.setDraft('关于「' + excerpt + '」：')
}

/* 消息区也能接住拖进来的文件，统一交给输入框那一条通道。 */
async function onDrop(event: DragEvent) {
  const files = event.dataTransfer?.files
  if (files?.length) await addFiles(files)
}

async function addFiles(list: FileList | File[] | null) {
  return (await composer.value?.addFiles(list)) || []
}

function pendingFiles() {
  return composer.value?.files?.slice() || []
}

defineExpose({ updateScroll, setUnread, scrollToEnd, setDraft: (text: string) => composer.value?.setDraft(text), addFiles, pendingFiles })
</script>
