<template>
  <div id="chatChips" :class="{ empty }" :hidden="!showChips">
    <button v-for="chip in chips" :key="chip.query" type="button" class="chip"
      :data-say="chip.query" @click="sendPrompt(chip.query)">{{ chip.label }}</button>
  </div>
  <div id="attachBar" class="attach-bar" :hidden="!files.length">
    <span v-for="(f, i) in files" :key="f.path" class="attach-chip" :title="f.path" :data-path="f.path">
      <b role="button" tabindex="0" @click="openFile(f)" @keydown.enter.prevent="openFile(f)">{{ f.name }}</b>
      <i>{{ f.kb }} KB</i>
      <button type="button" class="ax" :data-i="i" :aria-label="'去掉 ' + f.name" @click="removeFile(i)">×</button>
    </span>
    <span v-if="uploading" class="attach-tip">正在放进收件箱…</span>
    <span v-else-if="err" class="attach-err">{{ err }}</span>
  </div>
  <form id="chatInputRow" @submit.prevent="submit" @dragover.prevent="over = true" @dragleave="over = false"
    @drop.prevent="onDrop">
    <button id="chatAttach" type="button" class="ghostb" title="加文件（也可以直接把文件拖进来）"
      :disabled="busy" @click="pick">📎</button>
    <input id="chatFile" ref="picker" type="file" multiple hidden @change="onPicked">
    <textarea id="chatInput" ref="input" v-model="draft" rows="1" placeholder="说点什么…"
      aria-label="聊天消息" title="Enter 发送，Shift+Enter 换行" maxlength="400" @keydown="onKeydown"
      @paste="onPaste"></textarea>
    <div class="ci-btns">
      <button id="chatStop" type="button" class="ghostb" :hidden="!canStop" @click="onStop">停止</button>
      <button id="chatSend" type="submit" :disabled="busy">发送</button>
    </div>
    <div v-if="over" class="drop-hint">松手就放进收件箱</div>
  </form>
</template>

<script setup lang="ts">
import { nextTick, ref, watchPostEffect } from 'vue'
import type { ChatFile } from './types'

const props = defineProps<{
  showChips: boolean
  empty: boolean
  busy: boolean
  canStop: boolean
  onSend: (text: string, files?: ChatFile[]) => boolean
  onStop: () => void
  onSent: () => void
}>()
const input = ref<HTMLTextAreaElement>()
const picker = ref<HTMLInputElement>()
const draft = ref('')
const files = ref<ChatFile[]>([])
const uploading = ref(false)
const err = ref('')
const over = ref(false)
const chips = [
  { label: '查今天', query: '今天该干什么好' },
  { label: '安排今晚', query: '帮我安排今晚' },
  { label: '复盘本周', query: '帮我复盘本周' }
]

watchPostEffect(() => {
  const el = input.value
  if (!el) return
  el.style.height = 'auto'
  if (draft.value) el.style.height = Math.min(el.scrollHeight, 132) + 'px'
})

function submit() {
  if (props.busy) return
  if (!draft.value.trim() && !files.value.length) return
  if (props.onSend(draft.value, files.value.slice())) {
    draft.value = ''
    files.value = []
    err.value = ''
    props.onSent()
  }
}

function sendPrompt(query: string) {
  if (!props.busy) props.onSend(query)
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && event.keyCode !== 229) {
    event.preventDefault()
    submit()
  }
}

function pick() {
  if (!props.busy) picker.value?.click()
}

function onPicked() {
  const el = picker.value
  if (!el?.files?.length) return
  void addFiles(el.files)
  el.value = ''
}

function onDrop(event: DragEvent) {
  over.value = false
  const dt = event.dataTransfer
  if (!dt) return
  if (dt.files?.length) {
    void addFiles(dt.files)
    return
  }
  /* 拖进来的是文本/链接就照常填进输入框，不吞掉 */
  const text = dt.getData('text/plain')
  if (text) draft.value = (draft.value ? draft.value + '\n' : '') + text
}

function onPaste(event: ClipboardEvent) {
  const items = event.clipboardData?.files
  if (items?.length) {
    event.preventDefault()
    void addFiles(items)
  }
}

function readB64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const fr = new FileReader()
    fr.onload = () => {
      const s = String(fr.result || '')
      resolve(s.indexOf(',') >= 0 ? s.slice(s.indexOf(',') + 1) : s)
    }
    fr.onerror = () => reject(fr.error || new Error('读不出这个文件'))
    fr.readAsDataURL(file)
  })
}

/* 拖拽、粘贴、文件对话框最后都走这里：一份字节送到 Python 落盘，回来一条可读路径。 */
async function addFiles(list: FileList | File[] | null): Promise<ChatFile[]> {
  const arr = Array.from(list || [])
  if (!arr.length) return []
  const api = window.pywebview?.api as Record<string, unknown> | undefined
  const up = api?.attach_upload as ((n: string, b: string) => Promise<{ ok?: boolean; entry?: ChatFile; err?: string }>) | undefined
  if (!up) {
    err.value = '这个版本还不能收文件，重启一次'
    return []
  }
  const cap = 40 * 1024 * 1024
  const added: ChatFile[] = []
  uploading.value = true
  err.value = ''
  try {
    for (const f of arr.slice(0, 6)) {
      if (f.size > cap) {
        err.value = f.name + ' 超过 40 MB，先压缩一下'
        continue
      }
      try {
        const b64 = await readB64(f)
        const r = await up(f.name, b64)
        if (r?.ok && r.entry) {
          if (!files.value.some(x => x.path === r.entry!.path)) files.value.push(r.entry)
          added.push(r.entry)
        } else {
          err.value = (r?.err || '没放进去') + ''
        }
      } catch (e) {
        err.value = '上传失败：' + ((e as Error)?.message || e)
      }
    }
  } finally {
    uploading.value = false
  }
  return added
}

function removeFile(i: number) {
  files.value.splice(i, 1)
}

async function openFile(f: ChatFile) {
  const api = window.pywebview?.api as Record<string, unknown> | undefined
  const open = api?.attach_open as ((p: string) => Promise<unknown>) | undefined
  if (open) await open(f.path)
}

async function setDraft(text: string) {
  draft.value = text
  await nextTick()
  input.value?.focus()
  input.value?.setSelectionRange(text.length, text.length)
}

defineExpose({ setDraft, addFiles, files })
</script>