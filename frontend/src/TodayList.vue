<template>
  <template v-if="kind === 'todo'">
    <div
      v-for="t in items"
      :key="t.id"
      class="tp-todo"
      :data-ttodo="t.id"
      title="开始专注"
    >
      <b>{{ t.text }}</b>
      <em v-if="t.when" :class="{ od: t.od }">{{ t.when }}</em>
      <span class="tp-go">开始 ›</span>
    </div>
    <div v-if="!items.length" class="tp-none">今天没有待办，点「✎」加一条</div>
  </template>

  <template v-else>
    <div
      v-for="x in items"
      :key="x.id"
      :class="['tp-todo', x.done ? 'done' : '']"
      :data-tck="x.id"
      :title="x.done ? '再来一轮专注' : '打卡并开始专注'"
    >
      <b>{{ x.name }}</b>
      <span class="tk">{{ x.done ? '✓ 已打卡' : '连续 ' + x.streak + ' 天' }}</span>
      <span class="tp-go">{{ x.done ? '再来一轮 ›' : '打卡 ›' }}</span>
    </div>
    <div v-if="!items.length" class="tp-none">还没有打卡任务，下面加一个</div>
  </template>
</template>

<script setup lang="ts">
/* v194：主窗紧凑「今天」弹层里的待办 / 打卡列表改由 Vue 渲染。
   行上保留 data-ttodo / data-tck，点击仍由 bindToday() 委托到 #todayPop，
   组件只负责画；折叠态只显示前 1 条、专注任务置顶等裁剪由 app.js 算好。 */
import { ref } from 'vue'

const props = withDefaults(defineProps<{ kind?: 'todo' | 'ck' }>(), { kind: 'todo' })

type Row = {
  id: string
  // 待办行
  text?: string
  when?: string
  od?: boolean
  // 打卡行
  name?: string
  done?: boolean
  streak?: number | string
}

const items = ref<Row[]>([])

function setItems(next: unknown) {
  items.value = Array.isArray(next) ? (next as Row[]) : []
}

defineExpose({ setItems })
</script>
