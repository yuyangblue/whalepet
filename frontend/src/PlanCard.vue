<template>
  <div
    class="msg plan"
    :class="{ ok: applied, no: cancelled }"
    :data-pl-id="card.id"
  >
    <div class="pl-head">
      <b>{{ title }}</b>
      <span>{{ dateLabel }}</span>
    </div>

    <div v-if="rows.length" class="pl-rows">
      <div
        v-for="(row, i) in rows"
        :key="i"
        class="pl-row"
        :class="{ 'pl-edit': editing }"
        :data-i="i"
      >
        <template v-if="editing">
          <input class="pl-t" type="time" :value="row.start || ''" aria-label="开始时间">
          <span class="pl-dash">–</span>
          <input class="pl-t" type="time" :value="row.end || ''" aria-label="结束时间">
          <input class="pl-name" :value="row.text || ''" maxlength="24" aria-label="事项">
          <button
            type="button"
            class="pl-del"
            :data-pl="card.id"
            data-pl-act="del"
            :data-i="i"
            title="删掉这项"
          >×</button>
        </template>
        <template v-else>
          <b>{{ row.start || '' }}{{ row.end ? '–' + row.end : '' }}</b>
          <span>{{ row.text || '' }}</span>
          <em>{{ source(row) }}</em>
        </template>
      </div>
    </div>
    <div v-else-if="emptyText" class="pl-empty">{{ emptyText }}</div>

    <div v-if="conflictText" class="pl-conf">{{ conflictText }}</div>

    <div v-if="applied" class="pl-result ok">
      {{ card.summary || ('已写入 ' + (card.applied ?? rows.length) + ' 项') }}<em v-if="skipped.length">没写进去：{{ skipped.join('、') }}</em>
    </div>
    <div v-else-if="cancelled" class="pl-result no">已取消，存档没有改动。</div>
    <div v-else-if="card.status === 'error'" class="pl-result bad">{{ card.err || '这次没排成' }}</div>

    <div class="pl-acts">
      <template v-if="applied">
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="today">看待办</button>
      </template>
      <template v-else-if="cancelled">
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="regen">重新生成</button>
      </template>
      <template v-else-if="!rows.length">
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="regen">重新生成</button>
        <button
          v-if="card.status === 'empty'"
          type="button"
          class="pl-ghost"
          :data-pl="card.id"
          data-pl-act="today"
        >看待办</button>
      </template>
      <template v-else-if="editing">
        <button type="button" class="pl-primary" :data-pl="card.id" data-pl-act="apply" :disabled="!!card.busy">{{ applyText }}</button>
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="regen">重新生成</button>
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="fold">收起</button>
      </template>
      <template v-else-if="card.status === 'error'">
        <button v-if="rows.length" type="button" class="pl-primary" :data-pl="card.id" data-pl-act="edit">调整时间</button>
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="regen">重新生成</button>
      </template>
      <template v-else>
        <button type="button" class="pl-primary" :data-pl="card.id" data-pl-act="apply" :disabled="!!card.busy">{{ applyText }}</button>
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="edit">调整</button>
        <button type="button" class="pl-ghost" :data-pl="card.id" data-pl-act="cancel">取消</button>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { ChatPlan, ChatPlanRow } from './types'

const props = defineProps<{ card: ChatPlan }>()

const rows = computed(() => Array.isArray(props.card.blocks) ? props.card.blocks : [])
const editing = computed(() => !!props.card.editing && props.card.status !== 'applied' && props.card.status !== 'cancelled')
const applied = computed(() => props.card.status === 'applied' || props.card.status === 'partial')
const cancelled = computed(() => props.card.status === 'cancelled')
const skipped = computed(() => Array.isArray(props.card.skipped) ? props.card.skipped : [])

const dateLabel = computed(() => String(props.card.date || '').slice(5).replace('-', '/'))

const title = computed(() => {
  const d = String(props.card.date || '')
  const now = new Date()
  const today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  if (!d || d === today) return '今晚计划'
  const p = d.split('-')
  return `${+p[1] || 0} 月 ${+p[2] || 0} 日计划`
})

const emptyText = computed(() => {
  if (props.card.emptyText) return props.card.emptyText
  return props.card.status === 'empty' ? '今晚没有要安排的事项。可以看待办，或重新生成。' : ''
})

const conflictText = computed(() => {
  const list = Array.isArray(props.card.conflicts) ? props.card.conflicts : []
  if (!list.length) return ''
  return '已避开 ' + list.map(x => `${x.start || ''}–${x.end || ''} ${x.name || ''}`).join('、')
})

const applyText = computed(() => {
  if (props.card.busy) return '正在写入…'
  if (props.card.err) return '重新检查'
  return `写入 ${rows.value.length} 项待办`
})

function source(row: ChatPlanRow): string {
  if (row.todo_id) return row.existing ? '改期' : '待办'
  if (row.mistake_ids && row.mistake_ids.length) return '错题'
  return row.source === 'overdue' ? '逾期' : '待办'
}
</script>
