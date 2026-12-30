<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { dueAdd, dueDelete, fetchStudyDues } from './api';

const dues = ref<Array<Record<string, unknown>>>([]);
const newDueName = ref('');
const newDueDate = ref('');

async function load() {
  try {
    dues.value = (await fetchStudyDues()).items || [];
  } catch {
    // 读取失败保持空
  }
}

async function addDue() {
  const name = newDueName.value.trim();
  const date = newDueDate.value.trim();
  if (!name || !date) return;
  try {
    await dueAdd(name, date);
    newDueName.value = '';
    newDueDate.value = '';
    await load();
  } catch {
    // 添加失败静默
  }
}

async function removeDue(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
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
  <section class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>倒数日</h2>
        <p>考试 / ddl / 生日倒数。</p>
      </div>
    </div>
    <div class="study-inline-add">
      <input v-model="newDueName" placeholder="名称" />
      <input v-model="newDueDate" placeholder="YYYY-MM-DD" @keyup.enter="addDue" />
      <button type="button" class="mini-btn" @click="addDue">添加</button>
    </div>
    <ul v-if="dues.length" class="due-list">
      <li v-for="(item, index) in dues" :key="index">
        <span>{{ String(item.name ?? '') }}</span>
        <small>{{ String(item.date ?? '') }}（{{ String(item.diff ?? '') }} 天）</small>
        <button type="button" class="mini-btn" @click="removeDue(item)">删除</button>
      </li>
    </ul>
    <p v-else class="empty-state">还没有倒数日。</p>
  </section>
</template>
