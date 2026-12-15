<template>
  <div class="todo-vue">
    <div class="todo-form-top">
      <input ref="textEl" data-todo-text placeholder="写下要做的事…" aria-label="待办内容" maxlength="40" required>
      <button class="todo-save" type="submit" :disabled="busy">{{ editing ? '保存' : '添加待办' }}</button>
    </div>
    <div class="todo-form-options">
      <button ref="dateBtn" class="todo-date-trigger" :class="{ selected: !!date }" data-todo-date-button
        type="button" aria-haspopup="dialog" :aria-expanded="open ? 'true' : 'false'" @click="togglePicker">
        {{ dateLabel }}
      </button>
      <input data-todo-date type="hidden" :value="date">
      <label class="todo-remind-switch">
        <input v-model="remind" data-todo-remind type="checkbox">
        <span>{{ remind ? '取消提醒' : '提醒（可选）' }}</span>
      </label>
      <button v-if="editing" class="todo-form-cancel" data-todo-cancel type="button" @click="cancel">取消编辑</button>
    </div>
    <label class="todo-remind-time" data-todo-time-label :hidden="!remind">
      <span>提醒时间</span>
      <input v-model="at" data-todo-time type="datetime-local" aria-label="提醒日期和时间" :required="remind">
    </label>
    <p v-if="status" class="todo-form-status" data-todo-status role="status">{{ status }}</p>

    <Teleport v-if="pickerOwner === self" to="#todoDatePicker">
      <div class="todo-picker-head">
        <button type="button" aria-label="上个月" @click="shiftMonth(-1)">‹</button>
        <b id="todoPickerMonth" aria-live="polite">{{ monthLabel }}</b>
        <button type="button" aria-label="下个月" @click="shiftMonth(1)">›</button>
      </div>
      <div class="todo-picker-week" aria-hidden="true">
        <span>一</span><span>二</span><span>三</span><span>四</span><span>五</span><span>六</span><span>日</span>
      </div>
      <div id="todoPickerDays" class="todo-picker-days">
        <span v-for="(cell, i) in cells" :key="i">
          <button v-if="cell.ds" type="button" :data-picker-day="cell.ds" :aria-label="cell.ds"
            :aria-pressed="cell.selected ? 'true' : 'false'" :aria-current="cell.today ? 'date' : undefined"
            @click="pick(cell.ds)">{{ cell.n }}</button>
          <span v-else></span>
        </span>
      </div>
      <div class="todo-picker-shortcuts">
        <button type="button" data-picker-shortcut="0" @click="pick(ymd(new Date()))">今天</button>
        <button type="button" data-picker-shortcut="1" @click="pick(ymd(addDays(new Date(), 1)))">明天</button>
        <button type="button" data-picker-shortcut="" @click="pick('')">不设日期</button>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { nextPickerId, pickerOwner } from './todoPicker'

const props = defineProps<{ mode: 'main' | 'chat' }>()
const self = nextPickerId()

const text = ref('')
const date = ref('')
const at = ref('')
const remind = ref(false)
const editing = ref('')
const busy = ref(false)
const status = ref('')
const open = ref(false)
const month = ref(startOfMonth(new Date()))

const textEl = ref<HTMLInputElement>()
const dateBtn = ref<HTMLButtonElement>()
const formEl = ref<HTMLFormElement | null>(null)
let shell: HTMLElement | null = null

const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 6)
const pad = (n: number) => (n < 10 ? '0' : '') + n
const ymd = (d: Date) => d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate())
const addDays = (d: Date, n: number) => {
  const x = new Date(d.getFullYear(), d.getMonth(), d.getDate())
  x.setDate(x.getDate() + n)
  return x
}
function startOfMonth(d: Date) { return new Date(d.getFullYear(), d.getMonth(), 1) }const dateLabel = computed(() => {
  if (!date.value) return '选择日期'
  const d = new Date(date.value + 'T00:00:00')
  if (Number.isNaN(d.getTime()) || ymd(d) !== date.value) return '选择日期'
  const gap = Math.round((d.getTime() - new Date(ymd(new Date()) + 'T00:00:00').getTime()) / 86400000)
  if (gap === 0) return '今天'
  if (gap === 1) return '明天'
  return (d.getFullYear() === new Date().getFullYear() ? '' : d.getFullYear() + ' 年 ')
    + (d.getMonth() + 1) + ' 月 ' + d.getDate() + ' 日'
})
const monthLabel = computed(() => month.value.getFullYear() + ' 年 ' + (month.value.getMonth() + 1) + ' 月')
const cells = computed(() => {
  const first = month.value
  const leading = (first.getDay() + 6) % 7
  const count = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate()
  const today = ymd(new Date())
  const out: Array<{ ds?: string; n?: number; today?: boolean; selected?: boolean }> = []
  for (let i = 0; i < leading; i++) out.push({})
  for (let i = 1; i <= count; i++) {
    const ds = ymd(new Date(first.getFullYear(), first.getMonth(), i))
    out.push({ ds, n: i, today: ds === today, selected: ds === date.value })
  }
  return out
})
const bridge = () => (window as any).__todoFormBridge
const vueApi = () => (window as any).__todoFormVue

function syncShell() {
  shell = document.getElementById('todoDatePicker')
  if (!shell) return
  shell.hidden = !(open.value && pickerOwner.value === self)
  ;(window as any).__refreshHitRects?.()
}

function place() {
  if (!open.value || pickerOwner.value !== self || !shell || !dateBtn.value) return
  const r = dateBtn.value.getBoundingClientRect()
  if (!r.width) { close(false); return }
  const w = shell.offsetWidth || 280
  const h = shell.offsetHeight || 300
  const top = r.bottom + h + 8 <= innerHeight ? r.bottom + 5 : r.top - h - 5
  shell.style.left = Math.max(8, Math.min(r.left, innerWidth - w - 8)) + 'px'
  shell.style.top = Math.max(8, Math.min(top, innerHeight - h - 8)) + 'px'
  ;(window as any).__refreshHitRects?.()
}

function togglePicker() {
  if (open.value) { close(true); return }
  vueApi()?.closeAll?.(formEl.value)
  open.value = true
  pickerOwner.value = self
  const d = date.value ? new Date(date.value + 'T00:00:00') : new Date()
  month.value = startOfMonth(Number.isNaN(d.getTime()) ? new Date() : d)
  nextTick(() => {
    syncShell()
    place()
    const grid = document.getElementById('todoPickerDays')
    const focus = grid?.querySelector('[aria-pressed="true"], [aria-current="date"]') as HTMLElement | null
    focus?.focus()
  })
}

function shiftMonth(n: number) {
  month.value = new Date(month.value.getFullYear(), month.value.getMonth() + n, 1)
  nextTick(place)
}

function pick(ds: string) {
  date.value = ds
  close(true)
}

function close(restore: boolean) {
  if (!open.value && pickerOwner.value !== self) return
  open.value = false
  if (pickerOwner.value === self) pickerOwner.value = null
  if (shell) shell.hidden = true
  dateBtn.value?.setAttribute('aria-expanded', 'false')
  ;(window as any).__refreshHitRects?.()
  if (restore) dateBtn.value?.focus()
}

function reset() {
  text.value = ''
  date.value = ''
  at.value = ''
  remind.value = false
  editing.value = ''
  status.value = ''
  busy.value = false
  const f = formEl.value
  if (f) delete f.dataset.todoId
  close(false)
  nextTick(() => {
    if (textEl.value) textEl.value.value = ''
    textEl.value?.focus()
  })
}

function edit(t: any) {
  if (!t) return
  text.value = String(t.text || '')
  date.value = String(t.date || '')
  at.value = String(t.at || '')
  remind.value = !!t.at
  editing.value = String(t.id || '')
  status.value = ''
  busy.value = false
  const f = formEl.value
  if (f && t.id) f.dataset.todoId = String(t.id)
  close(false)
  nextTick(() => {
    if (textEl.value) textEl.value.value = String(t.text || '')
    dateBtn.value?.focus()
  })
}

function values() {
  const f = formEl.value
  if (!f) return { text: '', date: '', remind: false, at: '' }
  const q = (sel: string) => f.querySelector(sel) as HTMLInputElement | null
  return {
    text: String(q('[data-todo-text]')?.value || '').trim(),
    date: String(q('[data-todo-date]')?.value || ''),
    remind: !!q('[data-todo-remind]')?.checked,
    at: String(q('[data-todo-time]')?.value || '')
  }
}

async function submit(e: Event) {
  e.preventDefault()
  if (busy.value) return
  const v = values()
  if (!v.text) { status.value = '先写一句要做的事'; textEl.value?.focus(); return }
  if (v.remind && !v.at) { status.value = '选一下提醒日期和时间'; return }
  const op = {
    op_id: 'todo:' + uid(),
    kind: editing.value ? 'todo_update' : 'todo_add',
    id: editing.value || undefined,
    text: v.text,
    date: v.date,
    at: v.remind ? v.at : ''
  }
  busy.value = true
  status.value = ''
  try {
    const r = await bridge()?.submit?.(op, props.mode)
    if (r && r.ok) reset()
    else status.value = (r && (r.err || r.summary)) || '没保存成功，稍后再试'
  } catch (err: any) {
    status.value = String(err?.message || err || '没保存成功，稍后再试')
  } finally {
    busy.value = false
  }
}

function cancel() {
  reset()
}

function onDocDown(e: PointerEvent) {
  if (!open.value) return
  const t = e.target as Node | null
  if (t && (shell?.contains(t) || dateBtn.value?.contains(t))) return
  close(false)
}

function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape' || !open.value) return
  e.preventDefault()
  e.stopImmediatePropagation()
  close(true)
}

function onViewport() {
  if (open.value) place()
}

onMounted(() => {
  formEl.value = textEl.value?.closest('form') as HTMLFormElement | null
  formEl.value?.addEventListener('submit', submit)
  document.addEventListener('pointerdown', onDocDown, true)
  document.addEventListener('keydown', onKey, true)
  window.addEventListener('resize', onViewport)
  document.addEventListener('scroll', onViewport, true)
  syncShell()
})

onBeforeUnmount(() => {
  formEl.value?.removeEventListener('submit', submit)
  document.removeEventListener('pointerdown', onDocDown, true)
  document.removeEventListener('keydown', onKey, true)
  window.removeEventListener('resize', onViewport)
  document.removeEventListener('scroll', onViewport, true)
  if (pickerOwner.value === self) pickerOwner.value = null
  if (shell) shell.hidden = true
  ;(window as any).__refreshHitRects?.()
})

defineExpose({ reset, edit, close: () => close(false), focus: () => textEl.value?.focus() })
</script>

<style scoped>
.todo-vue { display: grid; gap: 8px; min-width: 0; }
</style>
