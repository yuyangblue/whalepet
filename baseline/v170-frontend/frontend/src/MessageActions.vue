<template>
  <span class="m-act">
    <button type="button" data-mact="copy" title="复制这条">复制</button>
    <button
      type="button"
      :data-mact="role === 'pet' ? 'ask' : 'edit'"
      :title="role === 'pet' ? '把这条带上，接着问' : '改这条，后面的对话会重来'"
    >{{ role === 'pet' ? '追问' : '编辑' }}</button>
  </span>
</template>

<script setup lang="ts">
defineProps<{ role: 'me' | 'pet' }>()
</script>
