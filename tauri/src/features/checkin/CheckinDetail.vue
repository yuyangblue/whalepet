<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import { checkinMark, checkinPlan, checkinStep, checkinUpdate } from '../study/api';

const props = defineProps<{ task: Record<string, unknown> }>();
const emit = defineEmits<{ (e: 'back'): void; (e: 'changed'): void }>();

interface PlanStep {
  id: string;
  text: string;
}

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function todayKey(): string {
  const d = new Date();
  return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

const taskId = computed(() => String(props.task.id ?? ''));
const taskName = computed(() => String(props.task.name ?? '打卡'));
const streak = computed(() => Number(props.task.streak ?? 0));
const total = computed(() => Number(props.task.total ?? 0));
const daysMap = computed<Record<string, boolean>>(() => {
  const v = props.task.days;
  return v && typeof v === 'object' ? (v as Record<string, boolean>) : {};
});
const notesMap = computed<Record<string, { text?: string }>>(() => {
  const v = props.task.notes;
  return v && typeof v === 'object' ? (v as Record<string, { text?: string }>) : {};
});
const steps = computed<PlanStep[]>(() => {
  const raw = props.task.plan;
  if (!Array.isArray(raw)) return [];
  return raw
    .filter((p): p is Record<string, unknown> => Boolean(p) && typeof p === 'object')
    .map((p) => ({ id: String(p.id ?? ''), text: String(p.text ?? '') }))
    .filter((p) => p.id && p.text);
});
const today = ref(todayKey());
const doneIds = computed<string[]>(() => {
  const planDays = props.task.planDays;
  if (!planDays || typeof planDays !== 'object') return [];
  const list = (planDays as Record<string, unknown>)[today.value];
  return Array.isArray(list) ? list.map((x) => String(x)) : [];
});
function stepDone(id: string): boolean {
  return doneIds.value.includes(id);
}
const doneCount = computed(() => steps.value.filter((s) => stepDone(s.id)).length);
const todayDone = computed(() => Boolean(daysMap.value[today.value]));
const currentIndex = computed(() => {
  const idx = steps.value.findIndex((s) => !stepDone(s.id));
  return idx < 0 ? steps.value.length : idx;
});
const allStepsDone = computed(() => steps.value.length > 0 && doneCount.value >= steps.value.length);

const noteDraft = ref('');
watch(
  () => [taskId.value, todayDone.value, notesMap.value[today.value]?.text],
  () => {
    noteDraft.value = String(notesMap.value[today.value]?.text || '');
  },
  { immediate: true },
);

const busy = ref(false);
const msg = ref('');
const err = ref('');

const scrollEl = ref<HTMLElement | null>(null);
function scrollToCurrent() {
  void nextTick(() => {
    const host = scrollEl.value;
    if (!host) return;
    const node = host.querySelector<HTMLElement>('.cd-node.current') || host.querySelector<HTMLElement>('.cd-node');
    if (node && typeof node.scrollIntoView === 'function') {
      node.scrollIntoView({ block: 'center', behavior: 'smooth' });
    }
  });
}
watch(taskId, () => {
  today.value = todayKey();
  msg.value = '';
  err.value = '';
  editingPlan.value = false;
  scrollToCurrent();
});
watch(currentIndex, () => scrollToCurrent());

async function toggleStep(step: PlanStep) {
  if (busy.value || !taskId.value) return;
  busy.value = true;
  err.value = '';
  msg.value = '';
  try {
    const nextDone = !stepDone(step.id);
    const res = await checkinStep(taskId.value, { stepId: step.id, done: nextDone });
    if (res && res.ok === false) {
      err.value = String(res.err || res.summary || '操作失败');
      return;
    }
    msg.value = String(res?.summary || '');
    emit('changed');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '操作失败';
  } finally {
    busy.value = false;
  }
}

async function saveNote() {
  if (busy.value || !taskId.value) return;
  busy.value = true;
  err.value = '';
  msg.value = '';
  try {
    const text = noteDraft.value.trim() || '';
    const res =
      !todayDone.value && !steps.value.length
        ? // 没有计划也没打卡：这是「完成打卡」按钮
          await checkinMark(taskId.value, undefined, { note: text, done: true })
        : // 已有计划或今天已打卡：只保存今日记录，不动打卡/步骤状态
          await checkinUpdate(taskId.value, { date: today.value, note: text });
    if (res && res.ok === false) {
      err.value = String(res.err || res.summary || '保存失败');
      return;
    }
    msg.value = text ? '记录已保存' : todayDone.value ? '已保存' : '完成打卡';
    emit('changed');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '保存失败';
  } finally {
    busy.value = false;
  }
}

async function undoToday() {
  if (busy.value || !taskId.value) return;
  busy.value = true;
  err.value = '';
  msg.value = '';
  try {
    const res = await checkinMark(taskId.value, undefined, { done: false });
    if (res && res.ok === false) {
      err.value = String(res.err || res.summary || '取消失败');
      return;
    }
    msg.value = '已撤销今日打卡';
    emit('changed');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '取消失败';
  } finally {
    busy.value = false;
  }
}

interface DraftRow {
  id?: string;
  text: string;
}
const editingPlan = ref(false);
const planDraft = ref<DraftRow[]>([]);

function openPlanEditor() {
  planDraft.value = steps.value.length
    ? steps.value.map((s) => ({ id: s.id, text: s.text }))
    : [{ text: '' }];
  editingPlan.value = true;
}

function addPlanRow() {
  if (planDraft.value.length >= 30) return;
  planDraft.value.push({ text: '' });
}

function removePlanRow(index: number) {
  planDraft.value.splice(index, 1);
}

function movePlanRow(index: number, delta: number) {
  const to = index + delta;
  if (to < 0 || to >= planDraft.value.length) return;
  const rows = planDraft.value;
  const [item] = rows.splice(index, 1);
  rows.splice(to, 0, item);
}

async function savePlan() {
  if (busy.value || !taskId.value) return;
  const plan = planDraft.value
    .map((r) => ({ id: r.id, text: r.text.trim() }))
    .filter((r) => r.text)
    .map((r) => (r.id ? { id: r.id, text: r.text } : { text: r.text }));
  busy.value = true;
  err.value = '';
  msg.value = '';
  try {
    const res = await checkinPlan(taskId.value, plan);
    if (res && res.ok === false) {
      err.value = String(res.err || res.summary || '保存计划失败');
      return;
    }
    msg.value = plan.length ? `计划已保存（${plan.length} 步）` : '已清空计划';
    editingPlan.value = false;
    emit('changed');
  } catch (reason) {
    err.value = reason instanceof Error ? reason.message : '保存计划失败';
  } finally {
    busy.value = false;
  }
}

function stepStateText(step: PlanStep, index: number): string {
  if (stepDone(step.id)) return '已完成';
  if (index === currentIndex.value) return '当前这一步';
  return index < currentIndex.value ? '待补上' : '还没到';
}
</script>

<template>
  <div class="cd-page">
    <header class="cd-head">
      <button type="button" class="cd-back" @click="emit('back')">‹ 返回</button>
      <div class="cd-title">
        <h3>{{ taskName }}</h3>
        <p>连续 {{ streak }} 天 · 累计 {{ total }} 天 · {{ todayDone ? '今天已打卡' : '今天待打卡' }}</p>
      </div>
      <button type="button" class="cd-plan-btn" @click="editingPlan ? (editingPlan = false) : openPlanEditor()">
        {{ editingPlan ? '收起' : steps.length ? '改计划' : '＋ 订计划' }}
      </button>
    </header>

    <section v-if="editingPlan" class="cd-editor">
      <p class="cd-editor-tip">提前把这次打卡要做的事按顺序排好；每天顺着这份计划一步步打卡，全部做完自动算今天已打卡。</p>
      <div v-for="(row, index) in planDraft" :key="index" class="cd-editor-row">
        <span class="cd-editor-no">{{ index + 1 }}</span>
        <input
          v-model="row.text"
          maxlength="80"
          :placeholder="`第 ${index + 1} 步做什么…`"
          @keyup.enter="index === planDraft.length - 1 && addPlanRow()"
        />
        <button type="button" title="上移" :disabled="index === 0" @click="movePlanRow(index, -1)">↑</button>
        <button type="button" title="下移" :disabled="index === planDraft.length - 1" @click="movePlanRow(index, 1)">↓</button>
        <button type="button" title="删除" @click="removePlanRow(index)">×</button>
      </div>
      <div class="cd-editor-actions">
        <button type="button" class="cd-ghost" :disabled="planDraft.length >= 30" @click="addPlanRow">＋ 加一步</button>
        <button type="button" class="cd-primary" :disabled="busy" @click="savePlan">保存计划</button>
      </div>
    </section>

    <p v-if="msg" class="cd-msg">{{ msg }}</p>
    <p v-if="err" class="cd-err">{{ err }}</p>

    <div ref="scrollEl" class="cd-scroll">
      <div class="cd-timeline">
        <div class="cd-line" aria-hidden="true"><i class="cd-flow"></i></div>

        <div
          v-for="(step, index) in steps"
          :key="step.id"
          class="cd-node"
          :class="{ done: stepDone(step.id), current: index === currentIndex && !todayDone }"
        >
          <span class="cd-dot" aria-hidden="true">
            <template v-if="stepDone(step.id)">✓</template>
            <template v-else>{{ index + 1 }}</template>
          </span>
          <button type="button" class="cd-card" :disabled="busy" @click="toggleStep(step)">
            <div class="cd-step-top">
              <em>第 {{ index + 1 }} 步</em>
              <span class="cd-state">{{ stepStateText(step, index) }}</span>
            </div>
            <p class="cd-step-text">{{ step.text }}</p>
            <div class="cd-hint">
              {{ stepDone(step.id) ? '已勾上 · 再点可以取消这一步' : index === currentIndex ? '顺着计划，点这里完成这一步' : '也可以先点；没到顺序的会记为待补' }}
            </div>
          </button>
        </div>

        <div class="cd-node cd-final" :class="{ done: todayDone, current: todayDone || !steps.length }">
          <span class="cd-dot" aria-hidden="true">★</span>
          <div class="cd-card cd-card-final">
            <div class="cd-step-top">
              <em>本次打卡</em>
              <span class="cd-state">{{ todayDone ? '✓ 今天已完成' : '待完成' }}</span>
            </div>
            <p v-if="steps.length" class="cd-step-text">
              {{ allStepsDone ? '计划全部走完，今天的卡已经打上啦。' : `计划进度 ${doneCount}/${steps.length}，全部完成会自动打上今天的卡。` }}
            </p>
            <p v-else class="cd-step-text">还没有订计划：可以直接打卡，也可以点右上角「订计划」提前排好步骤。</p>
            <textarea v-model="noteDraft" rows="2" maxlength="1000" placeholder="今天做了什么 / 感想（可选）"></textarea>
            <div class="cd-final-actions">
              <button type="button" class="cd-primary" :disabled="busy" @click="saveNote">
                {{ todayDone ? '保存今日记录' : steps.length ? '保存今日记录' : '完成打卡' }}
              </button>
              <button v-if="todayDone" type="button" class="cd-ghost" :disabled="busy" @click="undoToday">撤销今日打卡</button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cd-page {
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex: 1;
  height: 100%;
  color: var(--ink, #33415e);
}
.cd-head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  flex: none;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--line-2, #dbe6f5);
}
.cd-back {
  flex: none;
  margin-top: 2px;
  padding: 4px 10px;
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 999px;
  background: var(--paper-2, #fff);
  color: var(--ink-2, #4a5875);
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
}
.cd-back:hover {
  background: var(--sky-soft, #eaf1ff);
  border-color: var(--deep, #6e8ad4);
}
.cd-title {
  flex: 1;
  min-width: 0;
}
.cd-title h3 {
  margin: 0;
  font-family: var(--font-display, inherit);
  font-size: 17px;
  line-height: 1.25;
  letter-spacing: 0.5px;
  overflow-wrap: anywhere;
}
.cd-title p {
  margin: 2px 0 0;
  color: var(--ink-3, #7a86a3);
  font-size: 11px;
}
.cd-plan-btn {
  flex: none;
  padding: 4px 10px;
  border: 0;
  border-radius: 999px;
  background: linear-gradient(135deg, #7a95d6, #3b5ea8);
  color: #fff;
  font: inherit;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 5px 12px -8px rgba(59, 94, 168, 0.65);
}
.cd-plan-btn:hover {
  filter: brightness(1.08);
}
.cd-editor {
  flex: none;
  margin: 8px 0 2px;
  padding: 10px;
  border: 1.5px solid var(--line-2, #dbe6f5);
  border-radius: 14px;
  background: var(--cream-soft, #fbf3e2);
}
.cd-editor-tip {
  margin: 0 0 8px;
  color: var(--ink-2, #4a5875);
  font-size: 11px;
  line-height: 1.5;
}
.cd-editor-row {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 6px;
}
.cd-editor-no {
  flex: none;
  width: 18px;
  color: var(--ink-3, #7a86a3);
  font-size: 11px;
  text-align: center;
}
.cd-editor-row input {
  flex: 1;
  min-width: 0;
  padding: 5px 8px;
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 8px;
  background: var(--paper-2, #fff);
  color: inherit;
  font: inherit;
  font-size: 12px;
  outline: none;
}
.cd-editor-row input:focus {
  border-color: var(--deep, #6e8ad4);
  box-shadow: 0 0 0 3px rgba(110, 138, 212, 0.14);
}
.cd-editor-row button {
  flex: none;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 7px;
  background: var(--paper-2, #fff);
  color: var(--ink-2, #4a5875);
  font-size: 12px;
  line-height: 1;
  cursor: pointer;
}
.cd-editor-row button:disabled {
  opacity: 0.35;
  cursor: default;
}
.cd-editor-actions,
.cd-final-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.cd-primary,
.cd-ghost {
  padding: 5px 14px;
  border-radius: 999px;
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
}
.cd-primary {
  border: 0;
  background: linear-gradient(135deg, #7a95d6, #3b5ea8);
  color: #fff;
  font-weight: 600;
  box-shadow: 0 5px 12px -8px rgba(59, 94, 168, 0.65);
}
.cd-primary:disabled {
  opacity: 0.5;
  cursor: default;
}
.cd-ghost {
  border: 1px solid var(--line-2, #dbe6f5);
  background: transparent;
  color: var(--ink-2, #4a5875);
}
.cd-ghost:hover:not(:disabled) {
  background: var(--sky-soft, #eaf1ff);
}
.cd-ghost:disabled {
  opacity: 0.45;
  cursor: default;
}
.cd-msg {
  margin: 6px 2px 0;
  color: #2f8a5e;
  font-size: 11.5px;
}
.cd-err {
  margin: 6px 2px 0;
  color: #c0392b;
  font-size: 11.5px;
}
.cd-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 10px 4px 14px 0;
  scroll-behavior: smooth;
  overscroll-behavior: contain;
}
.cd-timeline {
  position: relative;
  padding-left: 2px;
}
.cd-line {
  position: absolute;
  left: 17px;
  top: 8px;
  bottom: 10px;
  width: 3px;
  border-radius: 3px;
  background: linear-gradient(180deg, rgba(110, 138, 212, 0.22), rgba(110, 138, 212, 0.6), rgba(110, 138, 212, 0.22));
  overflow: hidden;
}
.cd-flow {
  position: absolute;
  left: 0;
  width: 100%;
  height: 56px;
  background: linear-gradient(180deg, rgba(255, 255, 255, 0), rgba(168, 216, 240, 0.95), rgba(255, 255, 255, 0));
  animation: cd-drop 2.6s linear infinite;
}
@keyframes cd-drop {
  from {
    top: -60px;
  }
  to {
    top: 100%;
  }
}
.cd-node {
  position: relative;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 6px 0;
}
.cd-dot {
  position: relative;
  z-index: 1;
  flex: none;
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  margin-top: 6px;
  border: 3px solid var(--line-2, #c9d8f0);
  border-radius: 50%;
  background: var(--paper-2, #fff);
  color: var(--ink-3, #7a86a3);
  font-size: 12px;
  font-weight: 700;
  box-shadow: 0 0 0 4px var(--paper-2, #fff);
  transition: background 0.18s ease, border-color 0.18s ease, color 0.18s ease, transform 0.18s ease;
}
.cd-node.done .cd-dot {
  border-color: #3e9e78;
  background: linear-gradient(135deg, #5cc79a, #2f8a5e);
  color: #fff;
}
.cd-node.current .cd-dot {
  border-color: var(--deep, #3b5ea8);
  color: var(--deep, #3b5ea8);
  animation: cd-pulse 1.8s ease-out infinite;
}
.cd-node.done.current .cd-dot {
  animation: none;
}
@keyframes cd-pulse {
  0% {
    box-shadow: 0 0 0 4px var(--paper-2, #fff), 0 0 0 7px rgba(110, 138, 212, 0.45);
  }
  70% {
    box-shadow: 0 0 0 4px var(--paper-2, #fff), 0 0 0 13px rgba(110, 138, 212, 0);
  }
  100% {
    box-shadow: 0 0 0 4px var(--paper-2, #fff), 0 0 0 7px rgba(110, 138, 212, 0);
  }
}
.cd-card {
  flex: 1;
  min-width: 0;
  display: block;
  padding: 9px 11px;
  border: 1.5px solid var(--line-2, #dbe6f5);
  border-radius: 14px;
  background: var(--paper-2, #fff);
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  box-shadow: 0 6px 14px -12px rgba(59, 94, 168, 0.4);
  transition: transform 0.15s ease, border-color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
}
button.cd-card:hover:not(:disabled) {
  transform: translateY(-1px);
  border-color: var(--deep, #6e8ad4);
  box-shadow: 0 10px 18px -12px rgba(59, 94, 168, 0.55);
}
.cd-node.done .cd-card {
  border-color: rgba(62, 158, 120, 0.45);
  background: linear-gradient(180deg, rgba(92, 199, 154, 0.12), var(--paper-2, #fff));
}
.cd-node.current .cd-card {
  border-color: var(--deep, #6e8ad4);
  background: linear-gradient(135deg, var(--sky-soft, #eaf1ff), var(--paper-2, #fff));
}
.cd-step-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 2px;
}
.cd-step-top em {
  font-style: normal;
  color: var(--ink-3, #7a86a3);
  font-size: 10.5px;
  letter-spacing: 0.4px;
}
.cd-state {
  flex: none;
  padding: 1px 8px;
  border-radius: 999px;
  background: var(--cream-soft, #f6f1e4);
  color: var(--ink-2, #4a5875);
  font-size: 10px;
}
.cd-node.done .cd-state {
  background: rgba(62, 158, 120, 0.16);
  color: #23765a;
}
.cd-node.current .cd-state {
  background: rgba(110, 138, 212, 0.18);
  color: var(--deep, #3b5ea8);
}
.cd-step-text {
  margin: 0;
  font-size: 13px;
  line-height: 1.55;
  overflow-wrap: anywhere;
}
.cd-node.done .cd-step-text {
  text-decoration: line-through;
  text-decoration-color: rgba(62, 158, 120, 0.5);
  color: var(--ink-2, #4a5875);
}
.cd-hint {
  margin-top: 3px;
  color: var(--ink-3, #7a86a3);
  font-size: 10px;
}
.cd-final .cd-dot {
  border-color: #d8a93a;
  color: #b8860b;
  font-size: 13px;
}
.cd-final.done .cd-dot {
  border-color: #d8a93a;
  background: linear-gradient(135deg, #f6d98b, #e3ad3a);
  color: #fff;
}
.cd-card-final {
  cursor: default;
}
.cd-final.current .cd-card-final {
  border-color: #d8a93a;
  background: linear-gradient(135deg, #fffaf0, var(--paper-2, #fff));
}
.cd-node.current .cd-card-final {
  cursor: default;
}
.cd-card-final textarea {
  width: 100%;
  box-sizing: border-box;
  margin-top: 7px;
  padding: 7px 9px;
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 10px;
  background: var(--paper-2, #fff);
  color: inherit;
  font: inherit;
  font-size: 12px;
  resize: vertical;
  outline: none;
}
.cd-card-final textarea:focus {
  border-color: var(--deep, #6e8ad4);
  box-shadow: 0 0 0 3px rgba(110, 138, 212, 0.14);
}
@media (max-width: 420px) {
  .cd-title h3 {
    font-size: 15px;
  }
  .cd-step-text {
    font-size: 12.5px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .cd-flow,
  .cd-node.current .cd-dot {
    animation: none;
  }
  .cd-scroll {
    scroll-behavior: auto;
  }
}
</style>
