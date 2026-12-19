<template>
  <div v-if="item.kind === 'user'" class="msg me" :class="{ cont: item.cont, editing }" :data-mid="item.id">
    <MessageEditor v-if="editing && item.id" :id="item.id" :text="item.text || ''" :after="after"
      :edit-request="editRequest" :save-edit="saveEdit" @cancel="$emit('cancel')" />
    <template v-else><MessageActions role="me" :text="item.text || ''" @edit="$emit('edit')" />{{ item.text }}
      <div v-if="item.files && item.files.length" class="msg-files">
        <span v-for="f in item.files" :key="f.path" class="msg-file" :title="f.path" :data-path="f.path">
          {{ fileIcon(f) }} {{ f.name }} <i>{{ f.kb }}KB</i>
        </span>
      </div>
    </template>
  </div>

  <div v-else-if="item.kind === 'pet'" class="msg pet" :class="{ cont: item.cont }" :data-mid="item.id">
    <MessageActions role="pet" :text="item.rawText || item.text || ''" @quote="$emit('quote', item.rawText || item.text || '')" />
    <div v-if="item.think" class="think" :class="{ open: showThinking }">
      <b role="button" tabindex="0" :aria-expanded="showThinking" @click="toggleThinking"
        @keydown.enter.prevent="toggleThinking" @keydown.space.prevent="toggleThinking">想过<span v-if="item.think.secs"> {{ item.think.secs }} 秒</span> ▸</b>
      <div class="thx">{{ item.think.text }}</div>
    </div>{{ item.text }}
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
      <label v-if="item.approve.rememberable && item.approve.permKey" class="ap-keep">
        <input type="checkbox" :data-remember="item.approve.token">
        <span>以后「{{ item.approve.permLabel || '这类记录' }}」直接执行</span>
      </label>
    </div>
  </div>

  <PlanCard v-else-if="item.kind === 'plan' && item.plan" :card="item.plan" />
  <JwglCard v-else-if="item.kind === 'jwgl' && item.jwgl" :card="item.jwgl" />
</template>

<script setup lang="ts">
import { ref } from 'vue'
import type { ChatActions, ChatViewItem } from './types'
import MessageEditor from './MessageEditor.vue'
import MessageActions from './MessageActions.vue'
import PlanCard from './PlanCard.vue'
import JwglCard from './JwglCard.vue'

defineProps<{
  item: ChatViewItem
  editing: boolean
  after: number
  editRequest: ChatActions['editRequest']
  saveEdit: ChatActions['edit']
}>()
defineEmits<{ edit: []; cancel: []; quote: [text: string] }>()
const showThinking = ref(false)
function toggleThinking() { showThinking.value = !showThinking.value }

const ICONS: Record<string, string> = {
  text: '📄', pdf: '📕', doc: '📘', sheet: '📊', slide: '📽', image: '🖼', archive: '🗜', other: '📎'
}
function fileIcon(f: { kind?: string }) {
  return ICONS[String(f?.kind || 'other')] || ICONS.other
}
</script>
