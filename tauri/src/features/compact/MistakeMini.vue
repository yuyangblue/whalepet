<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { fetchStudyMistakes, mistakeAdd, mistakeDelete, mistakeReview } from '../study/api';
import './compact-mini.css';

const items = ref<Array<Record<string, unknown>>>([]);
const text = ref('');

async function load() {
  try {
    items.value = (await fetchStudyMistakes()).items || [];
  } catch {
    // 读取失败保持空
  }
}
async function add() {
  const t = text.value.trim();
  if (!t) return;
  try {
    await mistakeAdd(t);
    text.value = '';
    await load();
  } catch {
    // 添加失败静默
  }
}
async function review(it: Record<string, unknown>) {
  const id = String(it.id ?? '');
  if (!id) return;
  try {
    await mistakeReview(id);
    await load();
  } catch {
    // 过一遍失败静默
  }
}
async function del(it: Record<string, unknown>) {
  const id = String(it.id ?? '');
  if (!id) return;
  try {
    await mistakeDelete(id);
    await load();
  } catch {
    // 删除失败静默
  }
}
onMounted(load);
defineExpose({ reload: load });
</script>

<template>
  <div class="mini-page">
    <div class="mini-list">
      <div v-if="!items.length" class="mini-empty">还没有错题</div>
      <div v-for="it in items" :key="String(it.id)" class="mini-row">
        <span class="mini-tag">{{ it.kind === 'doubt' ? '疑惑' : '错题' }}</span>
        <span class="mini-name">{{ String(it.text ?? '') }}</span>
        <button v-if="!it.archived" class="mini-btn" type="button" @click="review(it)">过一遍</button>
        <button class="mini-x" type="button" @click="del(it)">×</button>
      </div>
    </div>
    <div class="mini-add">
      <input v-model="text" class="r" placeholder="记一道错题" @keyup.enter="add" />
      <button type="button" @click="add">＋</button>
    </div>
  </div>
</template>
