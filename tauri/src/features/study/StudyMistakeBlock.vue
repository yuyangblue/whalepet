<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { fetchStudyMistakes, mistakeAdd, mistakeDelete, mistakeReview, mistakeUpdate } from './api';

const items = ref<Array<Record<string, unknown>>>([]);
const addKind = ref<'mistake' | 'doubt'>('mistake');
const addSubject = ref('');
const addText = ref('');
const addWhy = ref('');
const addCategory = ref('');
const addTags = ref('');
const fKind = ref('');
const fSubject = ref('');
const fCategory = ref('');
const fTag = ref('');
const expandedId = ref('');
const editingId = ref('');
const eKind = ref('mistake');
const eSubject = ref('');
const eText = ref('');
const eWhy = ref('');
const eCategory = ref('');
const eTags = ref('');
const msg = ref('');
const err = ref('');

function kindOf(item: Record<string, unknown>): string {
  return item.kind === 'doubt' ? 'doubt' : 'mistake';
}

function kindLabel(item: Record<string, unknown>): string {
  return kindOf(item) === 'doubt' ? '疑惑' : '错题';
}

function categoryOf(item: Record<string, unknown>): string {
  return String(item.category ?? '') || '未分类';
}

function tagsOf(item: Record<string, unknown>): string[] {
  const v = item.tags;
  return Array.isArray(v) ? (v as string[]) : [];
}

function subjectOf(item: Record<string, unknown>): string {
  return String(item.subject ?? '') || '未分类';
}

const subjects = computed(() =>
  Array.from(new Set(items.value.map((m) => subjectOf(m)))).sort(),
);
const categories = computed(() =>
  Array.from(new Set(items.value.map((m) => categoryOf(m)))).sort(),
);
const allTags = computed(() =>
  Array.from(new Set(items.value.reduce<string[]>((acc, m) => acc.concat(tagsOf(m)), []))).sort(),
);

const filtered = computed(() =>
  items.value.filter((m) => {
    if (fKind.value && kindOf(m) !== fKind.value) return false;
    if (fSubject.value && subjectOf(m) !== fSubject.value) return false;
    if (fCategory.value && categoryOf(m) !== fCategory.value) return false;
    if (fTag.value && tagsOf(m).indexOf(fTag.value) < 0) return false;
    return true;
  }),
);

function splitTags(text: string): string[] {
  return text
    .split(/[,，]/)
    .map((t) => t.trim())
    .filter(Boolean);
}

async function load() {
  try {
    items.value = (await fetchStudyMistakes()).items || [];
  } catch {
    // 读取失败保持空
  }
}

async function addMistake() {
  const text = addText.value.trim();
  if (!text) return;
  err.value = '';
  try {
    await mistakeAdd(text, {
      kind: addKind.value,
      subject: addSubject.value.trim(),
      why: addWhy.value.trim(),
      category: addCategory.value.trim(),
      tags: splitTags(addTags.value),
    });
    addText.value = '';
    addWhy.value = '';
    addCategory.value = '';
    addTags.value = '';
    msg.value = '已记下';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '记下失败';
  }
}

function toggleDetail(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  expandedId.value = expandedId.value === id ? '' : id;
  editingId.value = '';
}

function startEdit(item: Record<string, unknown>) {
  editingId.value = String(item.id ?? '');
  expandedId.value = String(item.id ?? '');
  eKind.value = kindOf(item);
  eSubject.value = String(item.subject ?? '');
  eText.value = String(item.text ?? '');
  eWhy.value = String(item.why ?? '');
  eCategory.value = String(item.category ?? '');
  eTags.value = tagsOf(item).join(', ');
}

async function saveEdit(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  const text = eText.value.trim();
  if (!id || !text) return;
  err.value = '';
  try {
    await mistakeUpdate(id, {
      kind: eKind.value,
      subject: eSubject.value.trim() || '未分类',
      text,
      why: eWhy.value.trim(),
      category: eCategory.value.trim(),
      tags: splitTags(eTags.value),
    });
    editingId.value = '';
    msg.value = '已保存';
    await load();
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '保存失败';
  }
}

async function review(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
  if (!id) return;
  try {
    await mistakeReview(id);
    await load();
  } catch {
    // 复习推档失败静默
  }
}

async function removeMistake(item: Record<string, unknown>) {
  const id = String(item.id ?? '');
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
  <section class="panel study-more-panel">
    <div class="panel-title">
      <div>
        <h2>错题与疑惑</h2>
        <p>错题按 1/3/7/15/30 天提醒复习，过一遍推一档；可分类打标签、筛选、编辑。</p>
      </div>
      <span class="reminder-count">{{ filtered.length }}/{{ items.length }}</span>
    </div>
    <div class="study-inline-add">
      <button type="button" class="mini-btn" :style="addKind === 'mistake' ? 'font-weight:700' : ''" @click="addKind = 'mistake'">错题</button>
      <button type="button" class="mini-btn" :style="addKind === 'doubt' ? 'font-weight:700' : ''" @click="addKind = 'doubt'">疑惑</button>
      <input v-model="addSubject" placeholder="科目" style="max-width: 96px" />
      <input v-model="addText" :placeholder="addKind === 'doubt' ? '哪里没弄懂/卡在哪' : '题目 / 错在哪'" @keyup.enter="addMistake" />
      <button type="button" class="mini-btn" @click="addMistake">记下</button>
    </div>
    <div class="study-inline-add" style="margin-top: 6px">
      <input v-model="addWhy" :placeholder="addKind === 'doubt' ? '疑问/想查什么(可选)' : '错因/正确思路(可选)'" />
      <input v-model="addCategory" placeholder="分类(可选)" style="max-width: 110px" />
      <input v-model="addTags" placeholder="标签,逗号分隔" style="max-width: 160px" />
    </div>
    <p v-if="msg" class="write-ok">{{ msg }}</p>
    <p v-if="err" class="inline-error">{{ err }}</p>

    <div class="mk-filters" style="display: flex; flex-direction: column; gap: 4px; margin: 8px 0">
      <div class="study-inline-add">
        <button type="button" class="mini-btn" :style="!fKind ? 'font-weight:700' : ''" @click="fKind = ''">全部</button>
        <button type="button" class="mini-btn" :style="fKind === 'mistake' ? 'font-weight:700' : ''" @click="fKind = 'mistake'">错题</button>
        <button type="button" class="mini-btn" :style="fKind === 'doubt' ? 'font-weight:700' : ''" @click="fKind = 'doubt'">疑惑</button>
      </div>
      <div class="study-inline-add">
        <span class="muted">科目</span>
        <button type="button" class="mini-btn" :style="!fSubject ? 'font-weight:700' : ''" @click="fSubject = ''">全部</button>
        <button v-for="s in subjects" :key="s" type="button" class="mini-btn" :style="fSubject === s ? 'font-weight:700' : ''" @click="fSubject = s">{{ s }}</button>
      </div>
      <div class="study-inline-add">
        <span class="muted">分类</span>
        <button type="button" class="mini-btn" :style="!fCategory ? 'font-weight:700' : ''" @click="fCategory = ''">全部</button>
        <button v-for="c in categories" :key="c" type="button" class="mini-btn" :style="fCategory === c ? 'font-weight:700' : ''" @click="fCategory = c">{{ c }}</button>
      </div>
      <div v-if="allTags.length" class="study-inline-add">
        <span class="muted">标签</span>
        <button type="button" class="mini-btn" :style="!fTag ? 'font-weight:700' : ''" @click="fTag = ''">全部</button>
        <button v-for="t in allTags" :key="t" type="button" class="mini-btn" :style="fTag === t ? 'font-weight:700' : ''" @click="fTag = t">#{{ t }}</button>
      </div>
    </div>

    <ul v-if="filtered.length" class="mistake-list">
      <li v-for="(item, index) in filtered" :key="String(item.id ?? index)" class="mistake-item">
        <div class="todo-main-row" style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
          <span class="reminder-count">{{ kindLabel(item) }}</span>
          <span>{{ String(item.text ?? '') }}</span>
        </div>
        <div class="muted" style="font-size: 12px">
          {{ subjectOf(item) }} · {{ categoryOf(item) }} · 第 {{ String(item.stage ?? 0) }} 档 · 过了 {{ String(item.hits ?? 0) }} 次
          <template v-if="item.archived"> · 已记住</template>
          <template v-else> · {{ item.due ? '今天该过' : (item.next ? item.next + ' 再过' : '待排') }}</template>
        </div>
        <div v-if="item.why" class="muted" style="font-size: 12px">{{ String(item.why) }}</div>
        <div v-if="tagsOf(item).length" class="muted" style="font-size: 12px">
          <span v-for="t in tagsOf(item)" :key="t">#{{ t }} </span>
        </div>
        <div class="todo-row-actions">
          <button v-if="!item.archived" type="button" class="mini-btn" @click="review(item)">过一遍</button>
          <button type="button" class="mini-btn" @click="toggleDetail(item)">{{ expandedId === item.id ? '收起' : '详情' }}</button>
          <button type="button" class="mini-btn" @click="startEdit(item)">编辑</button>
          <button type="button" class="mini-btn" @click="removeMistake(item)">删除</button>
        </div>
        <div v-if="editingId === item.id" class="mistake-edit">
          <div class="study-inline-add">
            <select v-model="eKind" style="width: auto">
              <option value="mistake">错题</option>
              <option value="doubt">疑惑</option>
            </select>
            <input v-model="eSubject" placeholder="科目" style="max-width: 96px" />
            <input v-model="eCategory" placeholder="分类" style="max-width: 110px" />
            <input v-model="eTags" placeholder="标签,逗号分隔" />
          </div>
          <textarea v-model="eText" rows="2" placeholder="题目 / 内容" style="width: 100%; box-sizing: border-box; margin-top: 6px" />
          <textarea v-model="eWhy" rows="2" placeholder="错因 / 正确思路(可选)" style="width: 100%; box-sizing: border-box; margin-top: 6px" />
          <button type="button" class="mini-btn" @click="saveEdit(item)">保存修改</button>
          <button type="button" class="mini-btn" @click="editingId = ''">取消</button>
        </div>
        <div v-else-if="expandedId === item.id && item.why" class="mistake-detail muted" style="font-size: 12px">
          {{ String(item.why) }}
        </div>
      </li>
    </ul>
    <p v-else class="empty-state">{{ items.length ? '这个筛选下没有记录' : '暂无错题或疑惑' }}</p>
  </section>
</template>
