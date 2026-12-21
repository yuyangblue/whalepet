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
  <div v-if="sel" id="chatSelBar" class="chat-sel-bar" :style="selStyle" role="toolbar"
    aria-label="选中文字操作" @mousedown.prevent.stop @pointerdown.prevent.stop @mouseup.stop>
    <button type="button" class="sel-btn" :title="'复制选中的 ' + sel.text.length + ' 个字'"
      @click="copySel">{{ copied ? '已复制' : '复制' }}</button>
    <button type="button" class="sel-btn primary" title="针对选中的内容继续追问"
      @click="askSel">追问</button>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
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

/* v245：在聊天记录里用鼠标/触屏选中文字后，浮出「复制 / 追问」小条。
   追问把选中原文作为引用卡挂在输入框上方，不再预填一段让用户删改的文字。 */
const sel = ref<{ text: string; x: number; y: number } | null>(null)
const copied = ref(false)
const selStyle = computed(() => sel.value
  ? { left: sel.value.x + 'px', top: sel.value.y + 'px' }
  : { left: '0px', top: '-999px' })
let selPointerDown = false
let suppressSelChange = false
let copyTimer = 0
let selTimer = 0

function insideLog(node: Node | null) {
  const el = log.value
  return !!(el && node && (node === el || el.contains(node)))
}

function readLogSelection() {
  const s = window.getSelection()
  if (!s || !s.rangeCount || s.isCollapsed) return null
  const range = s.getRangeAt(0)
  const anchor = range.commonAncestorContainer
  if (!insideLog(anchor)) return null
  const text = String(s.toString() || '').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim()
  if (!text) return null
  let rect = range.getBoundingClientRect()
  if (!rect || (!rect.width && !rect.height)) {
    const rects = range.getClientRects()
    rect = rects[rects.length - 1]
  }
  if (!rect || (!rect.width && !rect.height)) return null
  const x = Math.max(92, Math.min(window.innerWidth - 92, rect.left + rect.width / 2))
  const above = rect.top - 44
  const y = above >= 8 ? above : Math.min(window.innerHeight - 48, rect.bottom + 10)
  return { text, x, y }
}

function updateSelBar() {
  if (suppressSelChange) return
  const next = readLogSelection()
  if (!next) {
    sel.value = null
    copied.value = false
    return
  }
  const same = !!sel.value && sel.value.text === next.text
  if (!same) copied.value = false
  sel.value = next
}

function scheduleSelBar() {
  if (selTimer) window.clearTimeout(selTimer)
  selTimer = window.setTimeout(updateSelBar, 0)
}

function hideSelBar() {
  if (sel.value) sel.value = null
  copied.value = false
}

function isSelBarTarget(target: EventTarget | null) {
  return !!(target && typeof (target as Element).closest === 'function'
    && (target as Element).closest('#chatSelBar'))
}

function onSelPointerDown(event: PointerEvent) {
  if (isSelBarTarget(event.target)) return
  selPointerDown = true
  hideSelBar()
}

function onSelPointerUp(event: PointerEvent) {
  if (isSelBarTarget(event.target)) return
  selPointerDown = false
  scheduleSelBar()
}

function onSelKeyUp(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    hideSelBar()
    return
  }
  scheduleSelBar()
}

function onSelectionChange() {
  if (selPointerDown || suppressSelChange) return
  scheduleSelBar()
}

function onViewportChange() {
  hideSelBar()
}

function legacyCopyText(text: string) {
  const ta = document.createElement('textarea')
  ta.value = text
  ta.setAttribute('readonly', '')
  ta.style.position = 'fixed'
  ta.style.left = '-9999px'
  ta.style.top = '0'
  ta.style.opacity = '0'
  document.body.appendChild(ta)
  suppressSelChange = true
  ta.select()
  let ok = false
  try { ok = document.execCommand('copy') } catch { ok = false }
  ta.remove()
  window.setTimeout(() => { suppressSelChange = false }, 60)
  return ok
}

async function copySel() {
  const cur = sel.value
  if (!cur) return
  let ok = false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(cur.text)
      ok = true
    }
  } catch { ok = false }
  if (!ok) ok = legacyCopyText(cur.text)
  copied.value = true
  if (copyTimer) window.clearTimeout(copyTimer)
  copyTimer = window.setTimeout(() => {
    copied.value = false
    sel.value = null
  }, 900)
}

function askSel() {
  const cur = sel.value
  if (!cur) return
  const text = cur.text
  hideSelBar()
  if (copyTimer) {
    window.clearTimeout(copyTimer)
    copyTimer = 0
  }
  quote(text)
  try { window.getSelection()?.removeAllRanges() } catch { /* ignore */ }
}

onMounted(() => {
  document.addEventListener('pointerdown', onSelPointerDown)
  document.addEventListener('pointerup', onSelPointerUp)
  document.addEventListener('keyup', onSelKeyUp)
  document.addEventListener('selectionchange', onSelectionChange)
  window.addEventListener('scroll', onViewportChange, true)
  window.addEventListener('resize', onViewportChange)
})

onUnmounted(() => {
  document.removeEventListener('pointerdown', onSelPointerDown)
  document.removeEventListener('pointerup', onSelPointerUp)
  document.removeEventListener('keyup', onSelKeyUp)
  document.removeEventListener('selectionchange', onSelectionChange)
  window.removeEventListener('scroll', onViewportChange, true)
  window.removeEventListener('resize', onViewportChange)
  if (copyTimer) window.clearTimeout(copyTimer)
  if (selTimer) window.clearTimeout(selTimer)
})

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
  composer.value?.setQuote(text)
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
