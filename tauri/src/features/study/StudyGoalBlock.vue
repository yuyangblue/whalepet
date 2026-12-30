<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { fetchStudyGoals, goalAdd, goalDelete, goalDone, goalPatch } from './api';

const goals = ref<Array<Record<string, unknown>>>([]);
const newTitle = ref('');
const newWhy = ref('');
const newSteps = ref('');
const expandedId = ref('');
const newStepText = ref('');
const msg = ref('');
const err = ref('');

const statusLabels: Record<string, string> = { active: '进行中', paused: '已搁置', done: '已完成' };

function titleOf(item: Record<string, unknown>): string {
  return String(item.title ?? item.name ?? item.text ?? '（未命名目标）');
}

function statusOf(item: Record<string, unknown>): string {
  return String(item.status ?? 'active');
}

function stepsOf(item: Record<string, unknown>): Array<{ text?: string; done?: boolean }> {
  const v = item.steps;
  return Array.isArray(v) ? (v as Array<{ text?: string; done?: boolean }>) : [];
}

function stepStat(item: Record<string, unknown>): string {
  const steps = stepsOf(item);
  if (!steps.length) return '未拆步骤';
  const done = steps.filter((s) => s.done).length;
  return `${done}/${steps.length} 步`;
}

async function load() {
  try {
    goals.value = (await fetchStudyGoals()).items || [];
  } catch {
    // 读取失败保持空
  }
}

async function addGoal() {
  const title = newTitle.value.trim();
  if (!title) return;
  err.value = '';
  const steps = newSteps.value
    .split(/\r?\n/)
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 30);
  try {
    await goalAdd(title, newWhy.value.trim(), steps);
    newTitle.value = '';
    newWhy.value = '';
    newSteps.value = '';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '添加目标失败';
  }
}

function toggleExpand(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  expandedId.value = expandedId.value === id ? '' : id;
  newStepText.value = '';
}

async function completeStep(item: Record<string, unknown>, step: { text?: string; done?: boolean }) {
  if (step.done) return;
  const id = String(item.id ?? '');
  const text = String(step.text ?? '');
  if (!id || !text) return;
  try {
    await goalPatch(id, { done_step: text });
    await load();
  } catch {
    // 划掉失败静默
  }
}

async function addStep(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  const text = newStepText.value.trim();
  if (!id || !text) return;
  try {
    await goalPatch(id, { add_step: text });
    newStepText.value = '';
    await load();
  } catch {
    // 加步骤失败静默
  }
}

async function toggleDone(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  const done = statusOf(item) === 'done';
  try {
    await goalDone(id, !done);
    await load();
  } catch {
    // 切换失败静默
  }
}

async function removeGoal(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  try {
    await goalDelete(id);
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
        <h2>目标</h2>
        <p>把大目标拆成小步骤，一步步划掉。</p>
      </div>
      <span class="reminder-count">{{ goals.length }} 个</span>
    </div>
    <div class="study-inline-add">
      <input v-model="newTitle" placeholder="目标名称" @keyup.enter="addGoal" />
      <input v-model="newWhy" placeholder="为什么(可选)" />
      <button type="button" class="mini-btn" @click="addGoal">添加</button>
    </div>
    <textarea
      v-model="newSteps"
      placeholder="拆步骤(可选，一行一个)"
      rows="2"
      style="width: 100%; box-sizing: border-box; margin-top: 6px"
    />
    <p v-if="msg" class="write-ok">{{ msg }}</p>
    <p v-if="err" class="inline-error">{{ err }}</p>
    <ul v-if="goals.length" class="goal-list">
      <li v-for="(item, index) in goals" :key="String(item.id ?? index)" class="goal-item">
        <div class="todo-main-row" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
          <span>{{ titleOf(item) }}</span>
          <span class="reminder-count">{{ statusLabels[statusOf(item)] || statusOf(item) }}</span>
          <small class="muted">{{ stepStat(item) }}</small>
        </div>
        <div v-if="item.why" class="muted" style="font-size: 12px">{{ String(item.why) }}</div>
        <div class="todo-row-actions">
          <button type="button" class="mini-btn" @click="toggleExpand(item)">
            {{ expandedId === item.id ? '收起' : '步骤' }}
          </button>
          <button type="button" class="mini-btn" @click="toggleDone(item)">
            {{ statusOf(item) === 'done' ? '重新开始' : '完成' }}
          </button>
          <button type="button" class="mini-btn" @click="removeGoal(item)">删除</button>
        </div>
        <div v-if="expandedId === item.id" class="goal-steps">
          <ul v-if="stepsOf(item).length">
            <li v-for="(step, si) in stepsOf(item)" :key="si">
              <label style="display: flex; align-items: center; gap: 6px">
                <input type="checkbox" :checked="Boolean(step.done)" :disabled="Boolean(step.done)" @change="completeStep(item, step)" />
                <span :style="step.done ? 'text-decoration: line-through; opacity: .6' : ''">{{ step.text || '（步骤）' }}</span>
              </label>
            </li>
          </ul>
          <p v-else class="empty-state">还没有步骤。</p>
          <div class="study-inline-add">
            <input v-model="newStepText" placeholder="加一步…" @keyup.enter="addStep(item)" />
            <button type="button" class="mini-btn" @click="addStep(item)">加</button>
          </div>
        </div>
      </li>
    </ul>
    <p v-else class="empty-state">暂无目标</p>
  </section>
</template>
