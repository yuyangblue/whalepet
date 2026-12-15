<template>
  <span class="m-act">
    <button type="button" data-mact="copy" title="复制这条" @click="copy">{{ copied ? '已复制' : '复制' }}</button>
    <button v-if="role === 'pet'" type="button" data-mact="ask" title="把这条带上，接着问" @click="$emit('quote')">追问</button>
    <button v-else type="button" data-mact="edit" title="改这条，后面的对话会重来" @click="$emit('edit')">编辑</button>
  </span>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'

const props = defineProps<{ role: 'me' | 'pet'; text: string }>()
defineEmits<{ quote: []; edit: [] }>()
const copied = ref(false)
let timer: number | undefined

async function copy() {
  try {
    await navigator.clipboard.writeText(props.text)
  } catch {
    const area = document.createElement('textarea')
    const previous = document.activeElement
    area.value = props.text
    area.style.cssText = 'position:fixed;left:-9999px;top:0'
    document.body.appendChild(area)
    area.select()
    try {
      if (!document.execCommand('copy')) return
    } finally {
      area.remove()
      if (previous instanceof HTMLElement) previous.focus()
    }
  }
  copied.value = true
  window.clearTimeout(timer)
  timer = window.setTimeout(() => { copied.value = false }, 1100)
}

onBeforeUnmount(() => window.clearTimeout(timer))
</script>
