<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { getJson, postJson } from '../../shared/api';

const mem = ref<Record<string, unknown> | null>(null);
const loading = ref(true);
const busy = ref(false);
const msg = ref('');

function str(v: unknown): string {
  return String(v ?? '');
}
function arr(v: unknown): string[] {
  return Array.isArray(v) ? (v as unknown[]).map((x) => str(x)).filter(Boolean) : [];
}

const core = computed<Record<string, unknown>>(() => {
  const c = mem.value?.core;
  return c && typeof c === 'object' ? (c as Record<string, unknown>) : {};
});
const items = computed<Array<Record<string, unknown>>>(() => {
  const v = mem.value?.items;
  return Array.isArray(v) ? (v as Array<Record<string, unknown>>) : [];
});
const persona = computed<Record<string, unknown>>(() => {
  const p = mem.value?.persona;
  return p && typeof p === 'object' ? (p as Record<string, unknown>) : {};
});

const facts = computed(() => {
  const c = core.value;
  const blocks: Array<{ label: string; vals: string[] }> = [];
  const pairs: Array<[string, string]> = [
    ['traits', '性格'], ['interests', '兴趣'], ['goals', '目标'],
    ['habits', '习惯'], ['current', '近况'], ['preferences', '偏好'], ['taboos', '禁忌'],
  ];
  for (const [key, label] of pairs) {
    const vals = arr(c[key]);
    if (vals.length) blocks.push({ label, vals });
  }
  return blocks;
});

async function load() {
  loading.value = true;
  try {
    mem.value = await getJson<Record<string, unknown>>('/api/pet/memory');
  } catch {
    mem.value = null;
  } finally {
    loading.value = false;
  }
}

async function tidy() {
  if (busy.value) return;
  busy.value = true;
  msg.value = '';
  try {
    await postJson('/api/agent/mindtidy', { action: 'run' });
    msg.value = '已整理一次记忆（夜间也会自动整理）';
    await load();
  } catch (reason) {
    msg.value = reason instanceof Error ? reason.message : '整理失败';
  } finally {
    busy.value = false;
  }
}

const addText = ref('');
async function addMemory() {
  const text = addText.value.trim();
  if (!text) return;
  try {
    await postJson('/api/pet/memory', { action: 'add', text });
    addText.value = '';
    await load();
  } catch (reason) {
    msg.value = reason instanceof Error ? reason.message : '添加失败';
  }
}
async function removeItem(it: Record<string, unknown>) {
  const id = String(it.id ?? '');
  if (!id) return;
  try {
    await postJson('/api/pet/memory', { action: 'delete', id });
    await load();
  } catch {
    // 删除失败静默
  }
}

onMounted(load);
</script>

<template>
  <article class="feature-page memory-page">
    <header class="study-head">
      <div>
        <p class="eyebrow">记忆</p>
        <h1>画像与记忆</h1>
        <p>糯米的长期记忆、你的画像和它自主的表达层；夜里 03:30 会自动整理。</p>
      </div>
      <div class="study-actions">
        <button type="button" :disabled="loading" @click="load">刷新</button>
        <button type="button" :disabled="busy" @click="tidy">{{ busy ? '整理中…' : '整理记忆' }}</button>
      </div>
    </header>

    <p v-if="loading && !mem" class="muted">正在读取记忆…</p>
    <p v-else-if="msg" class="write-ok">{{ msg }}</p>

    <template v-if="mem">
      <section class="panel">
        <div class="panel-title"><div><h2>画像</h2><p>核心身份不可被整理改动。</p></div></div>
        <p style="font-size: 14px; line-height: 1.6">
          {{ str(core.summary) || '（还没有画像概述，糯米会在相处中慢慢了解你）' }}
        </p>
        <div class="reminder-list" style="display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px">
          <span v-if="core.name" class="reminder-count">名字：{{ str(core.name) }}</span>
          <span v-if="core.school" class="reminder-count">学校：{{ str(core.school) }}</span>
          <span v-if="core.major" class="reminder-count">专业：{{ str(core.major) }}</span>
          <span v-if="core.city" class="reminder-count">城市：{{ str(core.city) }}</span>
        </div>
        <div v-for="blk in facts" :key="blk.label" style="margin-top: 8px">
          <small class="muted">{{ blk.label }}</small>
          <div style="display: flex; flex-wrap: wrap; gap: 6px; margin-top: 4px">
            <span v-for="v in blk.vals" :key="v" class="reminder-count">{{ v }}</span>
          </div>
        </div>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div><h2>记忆条目</h2><p>共 {{ items.length }} 条长期记忆。</p></div>
        </div>
        <ul v-if="items.length" class="todo-write-list memory-list">
          <li v-for="(it, i) in items" :key="String(it.id ?? i)">
            <span class="reminder-type">{{ str(it.kind) || 'fact' }}</span>
            <span class="todo-write-text">{{ str(it.text) }}</span>
            <small>{{ str(it.createdAt).slice(0, 10) }}</small>
            <button type="button" class="mini-btn" @click="removeItem(it)">删</button>
          </li>
        </ul>
        <p v-else class="empty-state">还没有长期记忆条目。</p>
        <div class="study-inline-add" style="margin-top: 8px">
          <input v-model="addText" placeholder="手动加一条记忆，如：喜欢喝拿铁" @keyup.enter="addMemory" />
          <button type="button" class="mini-btn" @click="addMemory">添加</button>
        </div>
      </section>

      <section class="panel">
        <div class="panel-title"><div><h2>表达层</h2><p>语气/撒娇程度/性格小传，由糯米自主调整。</p></div></div>
        <div style="display: flex; flex-wrap: wrap; gap: 8px">
          <span v-if="persona.tone" class="reminder-count">语气：{{ str(persona.tone) }}</span>
          <span v-if="persona.cling !== ''" class="reminder-count">撒娇：{{ str(persona.cling) }}</span>
        </div>
        <p v-if="persona.extra" class="muted" style="font-size: 12px; margin-top: 6px">{{ str(persona.extra) }}</p>
      </section>
    </template>
  </article>
</template>

<style scoped>
.memory-list li {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.memory-list .reminder-type {
  flex: none;
  white-space: nowrap;
}

.memory-list .todo-write-text {
  flex: 1 1 200px;
  min-width: 0;
}

.memory-list small {
  flex: none;
  white-space: nowrap;
}

.memory-list .mini-btn {
  flex: none;
  padding: 4px 12px;
  font-size: 11px;
}
</style>
