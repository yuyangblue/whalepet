<template>
  <form class="m-edit-box" @submit.prevent="save">
    <textarea ref="editor" v-model="draft" class="m-edit-ta" maxlength="4000" aria-label="编辑消息"
      :disabled="saving" @input="remember" @keydown.esc.stop.prevent="cancel"></textarea>
    <div class="m-edit-btns">
      <button type="submit" data-mact="save" :disabled="saving">保存并重发</button>
      <button type="button" data-mact="cancel" :disabled="saving" @click="cancel">取消</button>
      <span class="m-edit-note" aria-live="polite">{{ error || (after ? '将重开后面的 ' + after + ' 条对话' : '') }}</span>
    </div>
  </form>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import type { ChatActions, ChatEditRequest } from './types'

/* 编辑框可能因为消息列表重绘而卸载；失败重试时把草稿留在模块缓存里。 */
const draftCache = new Map<string, string>()

const props = defineProps<{
  id: string
  text: string
  after: number
  editRequest: ChatActions['editRequest']
  saveEdit: ChatActions['edit']
}>()
const emit = defineEmits<{ cancel: [] }>()
const editor = ref<HTMLTextAreaElement>()
const draft = ref(draftCache.get(props.id) ?? props.text)
const saving = ref(false)
const error = ref('')
let request: ChatEditRequest | undefined

watch(draft, value => { draftCache.set(props.id, value) })

function remember(e: Event) {
  draft.value = (e.target as HTMLTextAreaElement).value
  draftCache.set(props.id, draft.value)
}

onMounted(() => {
  editor.value?.focus()
  editor.value?.setSelectionRange(draft.value.length, draft.value.length)
})

function cancel() {
  if (!saving.value) {
    draftCache.delete(props.id)
    emit('cancel')
  }
}

async function save() {
  const text = draft.value.trim()
  if (!text.trim()) { editor.value?.focus(); return }
  if (saving.value) return
  if (request?.text !== text) request = props.editRequest(text, props.id)
  saving.value = true
  error.value = ''
  try {
    const result = await props.saveEdit(props.id, request)
    if (result.err) {
      error.value = result.err
      if (result.retryWithNewId) request = undefined
    } else {
      draftCache.delete(props.id)
      emit('cancel')
    }
  } catch {
    error.value = '历史库暂时不可用，请重试。'
  } finally {
    saving.value = false
  }
}
</script>
