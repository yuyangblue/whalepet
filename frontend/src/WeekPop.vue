<template>
  <div v-for="d in days" :key="d.ds" class="wkp-day">
    <div class="wkp-dh">
      <b>{{ d.label }}</b><em>{{ d.md }}</em>
    </div>
    <template v-if="d.lines.length">
      <div v-for="(ln, j) in d.lines" :key="j" class="wkp-line">
        <i>{{ ln.tag }}</i>
        <span :class="{ over: ln.over }">{{ ln.text }}</span>
        <button
          v-if="ln.mv"
          class="wkp-mv"
          type="button"
          :data-mv="ln.mv"
          title="挪到明天"
        >→明天</button>
      </div>
    </template>
    <div v-else class="wkp-none">空着</div>
  </div>
</template>

<script setup lang="ts">
/* v194：主窗紧凑「本周」弹层的七天分组改由 Vue 渲染。
   日期/课程周次/逾期等计算仍在 app.js，组件只画；data-mv 点击由 #weekPop 委托。 */
import { ref } from 'vue'

type WeekLine = { tag: string; text: string; over?: boolean; mv?: string | null }
type WeekDay = { ds: string; label: string; md: string; lines: WeekLine[] }

const days = ref<WeekDay[]>([])

function setState(payload: unknown) {
  const p = payload as { days?: WeekDay[] } | null
  days.value = p && Array.isArray(p.days) ? p.days : []
}

defineExpose({ setState })
</script>
