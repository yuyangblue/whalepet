<template>
  <div class="chat-vue" :class="{ 'is-empty': state.empty, 'has-progress': !!state.progress }">
    <div v-if="state.empty" class="chat-empty">
      <span class="ce-av" aria-hidden="true"><img :src="'/assets/icon-whale.png'" alt=""></span>
      <b>今天想从哪儿开始？</b>
      <p>问课表、记一件事，或者只是说说话。说过的事她会记住。</p>
    </div>
    <div v-for="(item, index) in state.items" :key="item.key" class="msg-slot">
      <ChatMessage v-if="item.kind !== 'none'" :item="item" :after="state.items.length - index - 1"
        :editing="editing === item.id && !!item.id" :edit-request="actions.editRequest"
        :save-edit="actions.edit" @edit="editing = item.id" @cancel="editing = undefined"
        @quote="quote" />
    </div>
    <slot />
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { ChatActions, ChatSurfaceState } from './types'
import ChatMessage from './ChatMessage.vue'

defineProps<{ state: ChatSurfaceState; actions: ChatActions; quote: (text: string) => void }>()
const editing = ref<string>()
</script>
