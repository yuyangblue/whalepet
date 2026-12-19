<template>
  <div class="msg jwgl" :class="['st-' + card.state]">
    <div class="jw-head">
      <b>{{ card.title }}</b>
      <span v-if="card.term" class="jw-term">{{ card.term }}</span>
    </div>
    <div class="jw-body">{{ card.body }}</div>
    <div class="jw-acts">
      <template v-if="card.action === 'open'">
        <button type="button" class="jw-primary" data-jwgl-act="open">{{ card.btn }}</button>
      </template>
      <template v-else-if="card.action === 'wait'">
        <span class="jw-wait">{{ card.btn }}</span>
      </template>
      <template v-else-if="card.action === 'retry'">
        <button type="button" class="jw-primary" data-jwgl-act="retry">重试</button>
        <button type="button" class="jw-ghost" data-jwgl-act="open">打开窗口</button>
      </template>
      <template v-else-if="card.action === 'merge'">
        <button type="button" class="jw-primary" data-jwgl-act="merge">合并进来</button>
        <button type="button" class="jw-ghost" data-jwgl-act="replace">覆盖</button>
        <button type="button" class="jw-ghost" data-jwgl-act="cancel">取消</button>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { JwglCard } from './types'

defineProps<{ card: JwglCard }>()
</script>
