<template>
  <summary>专注回顾</summary>
  <label for="fxRecallText" id="fxRecallLabel">{{ label }}</label>
  <input ref="inputEl" id="fxRecallText" maxlength="180" placeholder="这轮我学会了…"
    style="box-sizing:border-box;width:100%" :value="text" @input="onInput" @change="onChange" @keydown.enter.prevent="onEnter">
  <div v-if="conflict" class="fx-recall-conflict" role="alert"
    style="margin-top:6px;padding:6px 8px;border:1px solid rgba(191,82,56,.35);border-radius:8px;background:#fff8f5;font-size:11.5px;color:#7a3b2a">
    <span>另一扇窗刚保存了这条回顾，当前输入没有覆盖它。</span>
    <div style="display:flex;gap:6px;margin-top:5px">
      <button type="button" data-fxconflict="remote" @click="useRemote">用对方的</button>
      <button type="button" data-fxconflict="mine" @click="keepMine">保留我的</button>
    </div>
  </div>
  <ul v-if="history.length" id="fxRecallHistory" aria-label="最近的学习回顾">
    <li v-for="(line, i) in history" :key="i">{{ line }}</li>
  </ul>
</template>

<script setup lang="ts">
import { ref } from 'vue'

interface RecallState {
  show: boolean
  at: string
  text: string
  label: string
  history: string[]
}

const label = ref('用一句话记录刚才学会的一点。')
const text = ref('')
const history = ref<string[]>([])
const at = ref('')
const dirty = ref(false)
/* 本窗最后一次拿到的已保存正文，以及这次草稿开始时的基线。
   另一窗先保存后，基线会和已保存正文分叉；失焦提交必须先停下来问一句。 */
const savedText = ref('')
const baseText = ref('')
const conflict = ref(false)
const inputEl = ref<HTMLInputElement>()
let shell: HTMLDetailsElement | null = null

function host() {
  if (!shell) shell = inputEl.value?.closest('details') as HTMLDetailsElement | null
  return shell
}

function render(next: RecallState) {
  label.value = next.label || '这轮学会了什么？'
  const nextAt = String(next.at || '')
  const nextText = String(next.text || '')
  const sameRound = nextAt === at.value
  at.value = nextAt
  if (!sameRound) {
    text.value = nextText
    savedText.value = nextText
    baseText.value = nextText
    dirty.value = false
    conflict.value = false
  } else {
    savedText.value = nextText
    if (!dirty.value) {
      text.value = nextText
      baseText.value = nextText
      conflict.value = false
    } else if (nextText !== baseText.value && nextText !== text.value) {
      /* 本窗有没提交的草稿，另一窗已经保存了新正文：不覆盖输入，挂冲突条。 */
      conflict.value = true
    }
  }
  history.value = next.history || []
  const el = host()
  if (el) {
    el.hidden = !next.show
    if (next.show) el.open = true
  }
}

function setVisible(show: boolean) {
  const el = host()
  if (!el) return
  el.hidden = !show
  if (show) el.open = true
}

function onInput(e: Event) {
  text.value = (e.target as HTMLInputElement).value
  dirty.value = true
}

function save(force = false) {
  if (!at.value) return false
  const value = inputEl.value?.value ?? text.value
  if (value === savedText.value) {
    text.value = value
    baseText.value = value
    dirty.value = false
    conflict.value = false
    return true
  }
  if (!force && dirty.value && savedText.value !== baseText.value && value !== savedText.value) {
    conflict.value = true
    return false
  }
  const ok = (window as any).__fxRecallBridge?.save?.(at.value, value)
  if (ok === false) {
    conflict.value = true
    return false
  }
  text.value = value
  savedText.value = value
  baseText.value = value
  dirty.value = false
  conflict.value = false
  return true
}

function useRemote() {
  text.value = savedText.value
  baseText.value = savedText.value
  dirty.value = false
  conflict.value = false
}

function keepMine() {
  save(true)
}

function onChange() {
  save()
}

function onEnter() {
  if (save()) inputEl.value?.blur()
}

defineExpose({ render, setVisible })
</script>
