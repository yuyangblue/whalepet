<template>
  <div id="attachBar" class="attach-bar" :hidden="!files.length">
    <span v-for="(f, i) in files" :key="f.path" class="attach-chip" :title="f.path" :data-path="f.path">
      <b role="button" tabindex="0" @click="openFile(f)" @keydown.enter.prevent="openFile(f)">{{ f.name }}</b>
      <i>{{ f.kb }} KB</i>
      <button type="button" class="ax" :data-i="i" :aria-label="'去掉 ' + f.name" @click="removeFile(i)">×</button>
    </span>
    <span v-if="uploading" class="attach-tip">正在放进收件箱…</span>
    <span v-else-if="err" class="attach-err">{{ err }}</span>
  </div>
  <div v-if="quote" id="chatQuoteBar" class="quote-bar" role="region" aria-label="引用选中内容追问">
    <span class="quote-kind">追问引用</span>
    <span class="quote-text" :title="quote">{{ quotePreview }}</span>
    <button type="button" class="quote-cancel" title="取消引用" aria-label="取消引用" @click="clearQuote">×</button>
  </div>
  <form id="chatInputRow" @submit.prevent="submit" @dragover.prevent="over = true" @dragleave="over = false"
    @drop.prevent="onDrop">
    <div ref="permRoot" class="perm-quick">
      <button id="chatPermQuick" type="button" class="perm-qbtn" :class="[permMode, { open: permOpen, busy: busy, off: permUnavailable }]"
        :title="permTitle" :aria-label="permTitle" aria-haspopup="menu"
        :aria-expanded="permOpen ? 'true' : 'false'" @click.stop="togglePermMenu">
        <i class="perm-dot"></i><span class="perm-short">{{ permShort }}</span>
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
    <button id="chatAttach" type="button" class="ghostb" title="加文件或图片（也可以直接拖进来、粘贴）"
      aria-label="添加附件" :disabled="busy" @click="pick">📎</button>
    <input id="chatFile" ref="picker" type="file" multiple hidden @change="onPicked">
    <div ref="stickerRoot" class="sticker-quick">
      <button id="chatStickerBtn" type="button" class="ghostb sticker-btn" :class="{ open: stickerOpen }"
        title="表情包（挑一张发出去；也能把自己的图存进表情包库）" aria-label="表情包" aria-haspopup="dialog"
        :aria-expanded="stickerOpen ? 'true' : 'false'" :disabled="busy" @click.stop="toggleStickerMenu">☺</button>
      <div v-if="stickerOpen" class="sticker-pop" role="dialog" aria-label="表情包">
        <div class="sticker-pop-h">
          <b>表情包</b>
          <em v-if="stickers.length">{{ stickers.length }}<template v-if="stickerTotal && stickerTotal !== stickers.length"> / {{ stickerTotal }}</template> 张</em>
          <span class="sticker-pop-sp"></span>
          <button type="button" class="sticker-add-btn" :disabled="stickerUploading" @click="pickStickerFile">
            {{ stickerUploading ? '正在存…' : '＋ 存表情' }}
          </button>
        </div>
        <input ref="stickerPicker" type="file" accept="image/png,image/jpeg,image/gif,image/webp" hidden @change="onStickerFilePicked">
        <div v-if="stickerError" class="sticker-err">{{ stickerError }}</div>
        <div v-else-if="stickerLoading && !stickers.length" class="sticker-empty">正在翻表情包…</div>
        <div v-else-if="!stickers.length" class="sticker-empty">
          <template v-if="stickerQuery">没找到「{{ stickerQuery }}」相关的表情包</template>
          <template v-else>表情包库还是空的<br><i>点右上角「＋ 存表情」或让我把图存进来</i></template>
        </div>
        <div v-else class="sticker-grid">
          <button v-for="s in stickers" :key="s.id || s.name" type="button" class="sticker-cell"
            :title="s.name + (s.mood ? ' · ' + s.mood : '')" @click="sendSticker(s)">
            <img v-if="stickerThumbs[s.id || '']" :src="stickerThumbs[s.id || '']" :alt="s.name" draggable="false">
            <span v-else class="sticker-ph">{{ String(s.name || '表').slice(0, 3) }}</span>
          </button>
        </div>
        <div class="sticker-foot">
          <input v-model="stickerQuery" type="search" class="sticker-search" placeholder="搜表情，比如 开心 / 摸鱼 / 晚安"
            aria-label="搜索表情包" maxlength="30" @input="onStickerQuery" @keydown.enter.prevent="loadStickers(true)">
          <button v-if="stickerQuery" type="button" class="sticker-clear" title="清空搜索" @click="clearStickerQuery">×</button>
        </div>
        <div v-if="stickerNote" class="sticker-note">{{ stickerNote }}</div>
      </div>
    </div>
    <button id="chatThink" type="button" class="ghostb think-btn" :class="{ on: thinkOn }"
      :aria-pressed="thinkOn ? 'true' : 'false'" :title="thinkTitle" aria-label="切换思考模式"
      @click="toggleThinkMode">思考</button>
    <textarea id="chatInput" ref="input" v-model="draft" rows="1"
      :placeholder="quote ? '接着问这段…（Enter 发送）' : '说点什么…'"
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
import type { ChatFile, ChatSticker } from './types'

type StickerItem = ChatSticker & { caption?: string; scene?: string; category?: string; thumb?: string }
type StickerApi = {
  stickers_list?: (opts?: Record<string, unknown>) => Promise<{ ok?: boolean; items?: StickerItem[]; total?: number; err?: string }>
  stickers_thumb?: (id: string) => Promise<{ ok?: boolean; dataUrl?: string; err?: string }>
  stickers_upload?: (payload: Record<string, unknown>) => Promise<{ ok?: boolean; duplicate?: boolean; item?: StickerItem; summary?: string; err?: string }>
}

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
  onSend: (text: string, files?: ChatFile[], sticker?: ChatSticker) => boolean
  onStop: () => void
  onSent: () => void
}>()
const input = ref<HTMLTextAreaElement>()
const picker = ref<HTMLInputElement>()
const draft = ref('')
/* v245：选中文字点「追问」时把原文作为引用挂在输入区上方，输入框留空直接问；
   发送时把引用片段一起带给模型（不再预填“关于「…」：”让用户接着删改）。 */
const quote = ref('')
const quotePreview = computed(() => {
  const one = quote.value.replace(/\s+/g, ' ').trim()
  return one.length > 72 ? one.slice(0, 72) + '…' : one
})
const files = ref<ChatFile[]>([])
const uploading = ref(false)
const err = ref('')
const over = ref(false)

type CtxCfgApi = {
  __ctxCfg?: () => { think?: number | boolean; comp?: number | boolean }
  __ctxSet?: (patch: { think?: boolean; comp?: boolean }) => unknown
}
const thinkOn = ref(false)
const thinkTitle = computed(() => thinkOn.value
  ? '思考模式已开启：会先推理再回答，推理 token 也按输出计费，费用更高；点一下关闭'
  : '思考模式已关闭：直接回答更省钱；点一下开启（会先推理再答，费用更高）')

function readThinkMode() {
  try {
    const api = window as unknown as CtxCfgApi
    const c = api.__ctxCfg?.()
    if (c && c.think !== undefined) thinkOn.value = !!c.think
  } catch { /* 配置接口还没挂好时保持原状态 */ }
}
function toggleThinkMode() {
  const next = !thinkOn.value
  try {
    const api = window as unknown as CtxCfgApi
    if (typeof api.__ctxSet === 'function') {
      api.__ctxSet({ think: next })
      readThinkMode()
      return
    }
  } catch { /* 回退到设置面板按钮 */ }
  const fallback = document.getElementById('stThink') as HTMLButtonElement | null
  if (fallback) fallback.click()
  readThinkMode()
}

const stickerRoot = ref<HTMLElement | null>(null)
const stickerPicker = ref<HTMLInputElement>()
const stickerOpen = ref(false)
const stickerLoading = ref(false)
const stickerUploading = ref(false)
const stickerError = ref('')
const stickerNote = ref('')
const stickerQuery = ref('')
const stickerTotal = ref(0)
const stickers = ref<StickerItem[]>([])
const stickerThumbs = ref<Record<string, string>>({})
let stickerSeq = 0
let stickerSearchTimer = 0
let stickerNoteTimer = 0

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
const permShort = computed(() => ({
  loading: '…',
  ask: '问',
  daily: '免',
  custom: '选',
  all: '全'
}[permMode.value]))
const permTitle = computed(() => '点击选择桌宠权限（当前：' + permLabel.value + '）')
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
    // 页面挂载可能早于 pywebview 注入 api，持续退避重试；按钮本身仍可点开菜单。
    if (permRetry++ < 80) setTimeout(refreshPermPolicy, Math.min(2500, 400 + permRetry * 80))
    return
  }
  permUnavailable.value = false
  try {
    const r = await api.approval_policy_get()
    if (r && r.ok !== false) permPolicy.value = r
    else permTip.value = r?.err || '权限状态读取失败'
  } catch {
    if (permRetry++ < 4) setTimeout(refreshPermPolicy, 600)
  }
}

function onPywebviewReady() {
  permRetry = 0
  void refreshPermPolicy()
  if (stickerOpen.value) void loadStickers(true)
}

function onDocumentPointerDown(event: PointerEvent) {
  const target = event.target as Node
  if (permOpen.value && permRoot.value && !permRoot.value.contains(target)) closePermMenu()
  if (stickerOpen.value && stickerRoot.value && !stickerRoot.value.contains(target)) stickerOpen.value = false
}

onMounted(() => {
  void refreshPermPolicy()
  readThinkMode()
  window.setTimeout(readThinkMode, 400)
  window.addEventListener('pywebviewready', onPywebviewReady)
  window.addEventListener('ctxcfgchange', readThinkMode)
  document.addEventListener('pointerdown', onDocumentPointerDown)
})
onUnmounted(() => {
  window.removeEventListener('pywebviewready', onPywebviewReady)
  window.removeEventListener('ctxcfgchange', readThinkMode)
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  if (stickerSearchTimer) window.clearTimeout(stickerSearchTimer)
  if (stickerNoteTimer) window.clearTimeout(stickerNoteTimer)
})

function stickerApi() {
  return window.pywebview?.api as unknown as StickerApi | undefined
}

function showStickerNote(text: string) {
  stickerNote.value = text
  if (stickerNoteTimer) window.clearTimeout(stickerNoteTimer)
  stickerNoteTimer = window.setTimeout(() => { stickerNote.value = '' }, 3600)
}

async function fillThumbs(seq: number, list: StickerItem[]) {
  const api = stickerApi()
  if (!api?.stickers_thumb) return
  const queue = list.filter(s => s.id && !stickerThumbs.value[s.id])
  let cursor = 0
  const worker = async () => {
    while (cursor < queue.length && seq === stickerSeq) {
      const it = queue[cursor++]
      try {
        const r = await api.stickers_thumb!(it.id!)
        if (seq !== stickerSeq) return
        if (r?.ok && r.dataUrl) stickerThumbs.value = { ...stickerThumbs.value, [it.id!]: r.dataUrl }
      } catch { /* 单张失败就留文字占位 */ }
    }
  }
  await Promise.all(Array.from({ length: Math.min(4, queue.length) }, () => worker()))
}

async function loadStickers(force = false) {
  const api = stickerApi()
  if (!api?.stickers_list) {
    stickerError.value = '这个版本还不能发表情包，重启一次'
    return
  }
  const seq = ++stickerSeq
  stickerLoading.value = true
  stickerError.value = ''
  try {
    const r = await api.stickers_list({ query: stickerQuery.value.trim(), limit: 60 })
    if (seq !== stickerSeq) return
    if (!r?.ok) {
      stickerError.value = r?.err || '表情包没读出来'
      stickers.value = []
      stickerTotal.value = 0
      return
    }
    stickers.value = Array.isArray(r.items) ? r.items : []
    stickerTotal.value = Number(r.total || stickers.value.length) || stickers.value.length
    void fillThumbs(seq, stickers.value)
  } catch (e) {
    if (seq === stickerSeq) {
      stickerError.value = '表情包没读出来：' + ((e as Error)?.message || e)
      stickers.value = []
    }
  } finally {
    if (seq === stickerSeq) stickerLoading.value = false
  }
  void force
}

function toggleStickerMenu() {
  if (stickerOpen.value) {
    stickerOpen.value = false
    return
  }
  closePermMenu()
  stickerOpen.value = true
  stickerError.value = ''
  void loadStickers()
}

function onStickerQuery() {
  if (stickerSearchTimer) window.clearTimeout(stickerSearchTimer)
  stickerSearchTimer = window.setTimeout(() => { void loadStickers() }, 260)
}

function clearStickerQuery() {
  stickerQuery.value = ''
  if (stickerSearchTimer) window.clearTimeout(stickerSearchTimer)
  void loadStickers()
}

function pickStickerFile() {
  if (!stickerUploading.value) stickerPicker.value?.click()
}

async function onStickerFilePicked() {
  const el = stickerPicker.value
  const f = el?.files?.[0]
  if (!f) return
  el.value = ''
  if (!/^image\/(png|jpe?g|gif|webp)$/i.test(f.type) && !/\.(png|jpe?g|gif|webp)$/i.test(f.name)) {
    stickerError.value = '只支持 PNG / JPG / GIF / WebP 图片'
    return
  }
  if (f.size > 10 * 1024 * 1024) {
    stickerError.value = '图片超过 10 MB，表情包库存不下'
    return
  }
  const api = stickerApi()
  if (!api?.stickers_upload) {
    stickerError.value = '这个版本还不能存表情包，重启一次'
    return
  }
  stickerUploading.value = true
  stickerError.value = ''
  try {
    const b64 = await readB64(f)
    const name = f.name.replace(/\.[^.]+$/, '').slice(0, 24) || '新表情'
    const r = await api.stickers_upload({ name, filename: f.name, b64 })
    if (!r?.ok) {
      stickerError.value = r?.err || '没存进去'
      return
    }
    showStickerNote(r.summary || (r.duplicate ? '库里已经有这张了' : '已存进表情包库：' + name))
    stickerQuery.value = ''
    await loadStickers()
  } catch (e) {
    stickerError.value = '存表情包失败：' + ((e as Error)?.message || e)
  } finally {
    stickerUploading.value = false
  }
}

async function sendSticker(s: StickerItem) {
  if (props.busy) return
  let thumb = stickerThumbs.value[s.id || ''] || s.thumb || ''
  if (!thumb && s.id) {
    try {
      const r = await stickerApi()?.stickers_thumb?.(s.id)
      if (r?.ok && r.dataUrl) {
        thumb = r.dataUrl
        stickerThumbs.value = { ...stickerThumbs.value, [s.id]: r.dataUrl }
      }
    } catch { /* 没缩略图也能发 */ }
  }
  const st: ChatSticker = {
    id: s.id || '', name: s.name || '表情包', mood: s.mood || '',
    tags: Array.isArray(s.tags) ? s.tags : [], thumb
  }
  if (props.onSend(draft.value, files.value.slice(), st)) {
    draft.value = ''
    files.value = []
    err.value = ''
    props.onSent()
    stickerOpen.value = false
  }
}

function togglePermMenu() {
  permOpen.value = !permOpen.value
  permConfirmAll.value = false
  permTip.value = ''
  if (permOpen.value) {
    if (permUnavailable.value) permRetry = 0
    void refreshPermPolicy()
  }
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

watchPostEffect(() => {
  const el = input.value
  if (!el) return
  el.style.height = 'auto'
  if (draft.value) el.style.height = Math.min(el.scrollHeight, 132) + 'px'
})

function outgoing(text: string) {
  const q = quote.value.trim()
  if (!q) return text
  return '引用：' + q + '\n' + text
}

function submit() {
  if (props.busy) return
  if (!draft.value.trim() && !files.value.length) return
  if (props.onSend(outgoing(draft.value), files.value.slice())) {
    draft.value = ''
    quote.value = ''
    files.value = []
    err.value = ''
    props.onSent()
  }
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && quote.value) {
    event.preventDefault()
    clearQuote()
    return
  }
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

async function setQuote(text: string) {
  const full = String(text || '').replace(/\r\n/g, '\n').trim()
  if (!full) return
  quote.value = full.slice(0, 800)
  await nextTick()
  input.value?.focus()
  const end = draft.value.length
  input.value?.setSelectionRange(end, end)
}

function clearQuote() {
  quote.value = ''
  void nextTick(() => input.value?.focus())
}

defineExpose({ setDraft, setQuote, clearQuote, addFiles, files })
</script>