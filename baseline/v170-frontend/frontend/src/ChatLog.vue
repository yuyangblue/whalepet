<template>
  <div class="chat-vue" :class="{ 'is-empty': state.empty }">
    <div v-if="state.empty" class="chat-empty">
      <span class="ce-av" aria-hidden="true"><img :src="iconUrl" alt=""></span>
      <b>今天想从哪儿开始？</b>
      <p>问课表、记一件事，或者只是说说话。说过的事她会记住。</p>
    </div>
    <template v-else>
      <div
        v-for="(item, idx) in state.items"
        :key="item.key || idx"
        class="msg-slot"
      >
        <ChatMessage v-if="item.kind && item.kind !== 'none'" :item="item" />
        <div v-else-if="item.html" v-html="item.html"></div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import type { ChatViewState } from './types'
import ChatMessage from './ChatMessage.vue'

const iconUrl = '/assets/icon-whale.png'

defineProps<{ state: ChatViewState }>()
</script>
