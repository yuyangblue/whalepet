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
    <div ref="permRoot" class="perm-quick">
      <button id="chatPermQuick" type="button" class="perm-qbtn" :class="permMode"
        :disabled="busy || permUnavailable" :title="permTitle" @click.stop="togglePermMenu">
        <i class="perm-dot"></i><span>{{ permLabel }}</span>
      </button>
      <div v-if="permOpen" class="perm-pop" role="dialog" aria-label="快捷权限设置">
        <div class="perm-pop-h">
          <b>桌宠权限</b>
          <em>{{ permHint }}</em>
        </div>
        <button type="button" class="perm-opt" :class="{ on: permMode === 'ask' }"
          :disabled="permBusy" @click="applyPreset('ask')">
          <span><b>每次询问</b><em>所有写入和敏感动作都先弹确认卡</em></span>
        </button>
        <button type="button" class="perm-opt" :class="{ on: permMode === 'daily' }"
          :disabled="permBusy" @click="applyPreset('daily')">
          <span><b>常用记录免确认</b><em>待办、打卡、专注和学习记录直接写入</em></span>
        </button>
        <button type="button" class="perm-opt danger" :class="{ on: permMode === 'all' }"
          :disabled="permBusy" @click="askAllConfirm">
          <span><b>开放所有权限</b><em>命令、文件、删除、QQ/微信发送等也不再询问</em></span>
        </button>
        <div v-if="permConfirmAll" class="perm-confirm">
          <p>全开后 Agent 执行命令、改文件、删数据或对外发消息都不会再确认。确定短时开启吗？</p>
          <div>
            <button type="button" class="perm-danger-btn" :disabled="permBusy"
              @click="applyPreset('all', true)">我了解，开启</button>
            <button type="button" class="perm-cancel-btn" :disabled="permBusy"
              @click="permConfirmAll = false">取消</button>
          </div>
        </div>
        <div v-if="permTip" class="perm-tip">{{ permTip }}</div>
      </div>
    </div>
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
import { computed, nextTick, onMounted, onUnmounted, ref, watchPostEffect } from 'vue'
import type { ChatFile } from './types'

type ApprovalPolicy = {
  ok?: boolean
  mode?: string
  allowAll?: boolean
  items?: Array<{ key: string; label?: string }>
  catalog?: Array<{ key: string; label?: string }>
  err?: string
}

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

const permRoot = ref<HTMLElement | null>(null)
const permOpen = ref(false)
const permBusy = ref(false)
const permConfirmAll = ref(false)
const permTip = ref('')
const permPolicy = ref<ApprovalPolicy | null>(null)
const permUnavailable = ref(false)
let permRetry = 0

const permMode = computed<'loading' | 'ask' | 'daily' | 'custom' | 'all'>(() => {
  const p = permPolicy.value
  if (!p) return 'loading'
  if (p.allowAll || p.mode === 'all') return 'all'
  const allowed = new Set((p.items || []).map(x => x.key))
  const catalog = p.catalog || []
  if (catalog.length && catalog.every(x => allowed.has(x.key))) return 'daily'
  return allowed.size ? 'custom' : 'ask'
})
const permLabel = computed(() => ({
  loading: '权限',
  ask: '每次询问',
  daily: '常用免确认',
  custom: '部分免确认',
  all: '全部放行'
}[permMode.value]))
const permTitle = computed(() => '快捷设置桌宠自动执行权限')
const permHint = computed(() => ({
  loading: '读取当前策略',
  ask: '最稳妥',
  daily: '只放开本机学习记录',
  custom: '已逐项授权',
  all: '高风险动作也会直接执行'
}[permMode.value]))

function approvalApi() {
  return (window as unknown as { pywebview?: { api?: Record<string, unknown> } })
    .pywebview?.api as Record<string, (...args: unknown[]) => Promise<ApprovalPolicy>> | undefined
}

async function refreshPermPolicy() {
  const api = approvalApi()
  if (!api?.approval_policy_get) {
    permUnavailable.value = true
    return
  }
  try {
    const r = await api.approval_policy_get()
    if (r && r.ok !== false) permPolicy.value = r
    else permTip.value = r?.err || '权限状态读取失败'
  } catch {
    if (permRetry++ < 4) setTimeout(refreshPermPolicy, 600)
  }
}

function onPywebviewReady() {
  void refreshPermPolicy()
}

function onDocumentPointerDown(event: PointerEvent) {
  if (!permOpen.value || !permRoot.value) return
  if (!permRoot.value.contains(event.target as Node)) closePermMenu()
}

onMounted(() => {
  void refreshPermPolicy()
  window.addEventListener('pywebviewready', onPywebviewReady)
  document.addEventListener('pointerdown', onDocumentPointerDown)
})
onUnmounted(() => {
  window.removeEventListener('pywebviewready', onPywebviewReady)
  document.removeEventListener('pointerdown', onDocumentPointerDown)
})

function togglePermMenu() {
  permOpen.value = !permOpen.value
  permConfirmAll.value = false
  permTip.value = ''
  if (permOpen.value) void refreshPermPolicy()
}

function closePermMenu() {
  permOpen.value = false
  permConfirmAll.value = false
}

function askAllConfirm() {
  permConfirmAll.value = true
  permTip.value = ''
}

async function applyPreset(preset: 'ask' | 'daily' | 'all', confirm = false) {
  const api = approvalApi()
  if (!api?.approval_policy_apply_preset) {
    permTip.value = '这个版本不支持快捷权限设置'
    return
  }
  if (preset === 'all' && !confirm) {
    askAllConfirm()
    return
  }
  permBusy.value = true
  permTip.value = ''
  try {
    const r = await api.approval_policy_apply_preset({ preset, confirm })
    if (!r?.ok) {
      permTip.value = r?.err || '切换失败'
      return
    }
    await refreshPermPolicy()
    closePermMenu()
  } catch {
    permTip.value = '切换失败，请稍后再试'
  } finally {
    permBusy.value = false
  }
}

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