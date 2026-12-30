<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { dueAdd, dueDelete, fetchStudyDues } from '../study/api';
import './compact-mini.css';

const items = ref<Array<Record<string, unknown>>>([]);
const name = ref('');
const date = ref('');

function daysTo(ds: string): number {
  const t = new Date();
  t.setHours(0, 0, 0, 0);
  const x = new Date(`${ds}T00:00:00`);
  return Math.round((x.getTime() - t.getTime()) / 86400000);
}
async function load() {
  try {
    items.value = (await fetchStudyDues()).items || [];
  } catch {
    // 读取失败保持空
  }
}
async function add() {
  const n = name.value.trim();
  if (!n || !date.value) return;
  try {
    await dueAdd(n, date.value);
    name.value = '';
    date.value = '';
    await load();
  } catch {
    // 添加失败静默
  }
}
async function del(it: Record<string, unknown>) {
  const id = String(it.id ?? '');
  if (!id) return;
  try {
    await dueDelete(id);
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
      <div v-if="!items.length" class="mini-empty">还没有倒数日</div>
      <div v-for="it in items" :key="String(it.id)" class="mini-row">
        <span class="mini-name">{{ String(it.name ?? '') }}</span>
        <span class="mini-meta">{{ daysTo(String(it.date)) }} 天</span>
        <button class="mini-x" type="button" @click="del(it)">×</button>
      </div>
    </div>
    <div class="mini-add">
      <input v-model="name" class="r" placeholder="倒数日名称" />
      <input v-model="date" type="date" />
      <button type="button" @click="add">＋</button>
    </div>
  </div>
</template>
