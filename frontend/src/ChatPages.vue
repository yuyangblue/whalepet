<template>
  <div v-if="kind === 'today'" class="cwp-page-body">
    <div class="cwp-row"><span>下一节课</span><b>{{ today.next ? today.next.name : '接下来 7 天没课' }}</b><em>{{ today.next ? today.next.meta : '' }}</em></div>
    <div class="cwp-row"><span>最近截止</span><b>{{ today.due ? today.due.name : '没有临近的事' }}</b><em>{{ today.due ? (today.due.diff === 0 ? '今晚截止' : '还有 ' + today.due.diff + ' 天') : '' }}</em></div>
    <div class="cwp-sec">今天要做<em>{{ today.items.length ? today.items.length + ' 件' : '' }}</em></div>
    <div class="cwp-list">
      <div v-for="it in today.items" :key="it.id || it.text" :class="['cwp-item', it.od ? 'od' : '', it.done ? 'done' : '']">
        <div class="cwp-item-text"><b>{{ it.text }}</b><em v-if="it.when">{{ it.when }}</em></div>
        <button v-if="it.id && !it.done" class="cwp-act" type="button" :data-done="it.id">完成</button>
        <button v-if="it.id && !it.done" class="cwp-act go" type="button" :data-start="it.id">开始</button>
      </div>
      <div v-if="!today.items.length" class="cwp-empty">今天没有待办</div>
    </div>
    <div class="cwp-sec">今天要打卡</div>
    <div class="cwp-list">
      <div v-for="(x, i) in today.cks" :key="x.name + i" :class="['cwp-item', x.done ? 'done' : '']">
        <div class="cwp-item-text"><b>{{ x.name }}</b><em>{{ x.done ? '✓ 已打卡' : '还没打卡' }}</em></div>
      </div>
      <div v-if="!today.cks.length" class="cwp-empty">还没有打卡任务</div>
    </div>
  </div>

  <div v-else-if="kind === 'todo'" class="cwp-page-body">
    <template v-for="g in groups" :key="g.key">
      <div v-if="g.items.length" class="cwp-sec">{{ g.title }}<em>{{ g.items.length }} 件</em></div>
      <div v-if="g.items.length" class="cwp-list">
        <div v-for="it in g.items" :key="it.id" :class="['cwp-item', it.od ? 'od' : '', it.done ? 'done' : '']">
          <div class="cwp-item-text"><b>{{ it.text }}</b><em v-if="it.when">{{ it.when }}</em></div>
          <button class="cwp-act" type="button" :data-done="it.id">完成</button>
          <button class="cwp-act go" type="button" :data-start="it.id">开始</button>
          <button class="cwp-act" type="button" :data-todo-schedule="it.id">安排</button>
        </div>
      </div>
    </template>
    <div v-if="!todo.items.length" class="cwp-empty">没有待办，去桌宠那边加一条。</div>
  </div>

  <div v-else class="cwp-page-body">
    <div class="cwp-nums">
      <div><b>{{ focus.rounds }}</b><span>今日轮次</span></div>
      <div><b>{{ focus.mins }}</b><span>今日分钟</span></div>
      <div><b>{{ focus.week }}</b><span>本周分钟</span></div>
    </div>
    <div class="cwp-sec">今天每一轮</div>
    <div class="cwp-list">
      <div v-for="(r, i) in focus.roundsList" :key="(r.at || '') + i" class="cwp-item">
        <div class="cwp-item-text">
          <b>{{ r.todo || '自由专注' }}</b>
          <em>{{ Number(r.min) || 0 }} 分钟{{ r.recall ? ' · ' + String(r.recall).slice(0, 18) : '' }}</em>
        </div>
      </div>
      <div v-if="!focus.roundsList.length" class="cwp-empty">今天还没有完成的轮次</div>
    </div>
  </div>
</template>

<script setup lang="ts">
/* v182：独立窗的「今天 / 待办 / 专注」三页改由 Vue 渲染。
   按钮继续带 data-done / data-start / data-todo-schedule，点击仍由 app.js 里
   那一处业务分发处理，组件只负责画。 */
import { computed, reactive } from 'vue'

type Item = { id?: string; text: string; when?: string; od?: boolean; done?: boolean; group?: 'od' | 'td' | 'later' }
const props = withDefaults(defineProps<{ kind?: 'today' | 'todo' | 'focus' }>(), { kind: 'today' })

const today = reactive<{ next: { name: string; meta: string } | null; due: { name: string; diff: number } | null; items: Item[]; cks: { name: string; done: boolean }[] }>({
  next: null, due: null, items: [], cks: []
})
const todo = reactive<{ items: Item[] }>({ items: [] })
const focus = reactive<{ rounds: number; mins: number; week: number; roundsList: { todo?: string; min?: number; recall?: string; at?: string }[] }>({
  rounds: 0, mins: 0, week: 0, roundsList: []
})

const groups = computed(() => [
  { key: 'od', title: '逾期', items: todo.items.filter(x => x.group === 'od') },
  { key: 'td', title: '今天', items: todo.items.filter(x => x.group === 'td') },
  { key: 'later', title: '以后', items: todo.items.filter(x => x.group === 'later') }
])

function setState(payload: any) {
  if (!payload || typeof payload !== 'object') return
  if (props.kind === 'today') {
    today.next = payload.next || null
    today.due = payload.due || null
    today.items = Array.isArray(payload.items) ? payload.items : []
    today.cks = Array.isArray(payload.cks) ? payload.cks : []
  } else if (props.kind === 'todo') {
    todo.items = Array.isArray(payload.items) ? payload.items : []
  } else {
    focus.rounds = Number(payload.rounds) || 0
    focus.mins = Number(payload.mins) || 0
    focus.week = Number(payload.week) || 0
    focus.roundsList = Array.isArray(payload.roundsList) ? payload.roundsList : []
  }
}

defineExpose({ setState })
</script>
