<template>
  <div v-if="item.kind === 'user'" class="msg me" :class="{ cont: item.cont }" :data-mid="item.id">
    <MessageActions role="me" />{{ item.text }}
  </div>

  <div v-else-if="item.kind === 'pet'" class="msg pet" :class="{ cont: item.cont }" :data-mid="item.id">
    <MessageActions role="pet" /><div v-if="item.think" class="think"><b>想过<span v-if="item.think.secs"> {{ item.think.secs }} 秒</span> ▸</b><div class="thx">{{ item.think.text }}</div></div>{{ item.text }}
  </div>

  <div v-else-if="item.kind === 'err'" class="msg err" :class="{ cont: item.cont }">{{ item.text }}</div>
  <div v-else-if="item.kind === 'act'" class="msg act" :class="{ cont: item.cont }">{{ item.text }}</div>
  <div v-else-if="item.kind === 'in'" class="msg in" :class="{ cont: item.cont }">{{ item.text }}</div>

  <div
    v-else-if="item.kind === 'approve' && item.approve"
    class="msg approve"
    :class="[item.approve.done === 'yes' ? 'ok' : item.approve.done === 'no' ? 'no' : item.approve.done === 'err' ? 'bad' : '', { cont: item.cont }]"
  >
    <div class="ap-t">
      <i v-if="item.approve.tag" class="ap-id">#{{ item.approve.tag }}</i>{{ item.approve.text }}
    </div>
    <div v-if="!item.approve.done" class="ap-b">
      <button class="ap-yes" :data-ap="item.approve.token">允许</button>
      <button class="ap-no" :data-ap="item.approve.token">不了</button>
    </div>
  </div>

  <PlanCard v-else-if="item.kind === 'plan' && item.plan" :card="item.plan" />
</template>

<script setup lang="ts">
import type { ChatViewItem } from './types'
import MessageActions from './MessageActions.vue'
import PlanCard from './PlanCard.vue'

defineProps<{ item: ChatViewItem }>()
</script>
