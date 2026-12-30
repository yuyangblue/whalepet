<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { endStudyFocus, fetchStudyFocus, fetchStudyState, focusDecide, focusPause, focusResultSave, focusResume, playSound, startStudyFocus } from '../study/api';
import './compact-focus.css';

const status = ref<Record<string, unknown> | null>(null);
const today = ref<{ rounds?: number; mins?: number; week?: number }>({});
const weekRounds = ref<Array<Record<string, unknown>>>([]);
const selMin = ref(25);
const nowMs = ref(Date.now());
const busy = ref(false);
let ticker: ReturnType<typeof setInterval> | undefined;

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function fmt(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  return `${pad2(Math.floor(s / 60))}:${pad2(s % 60)}`;
}

const focus = computed<Record<string, unknown> | null>(() => {
  const f = status.value && status.value.focus;
  return f && typeof f === 'object' ? (f as Record<string, unknown>) : null;
});
const running = computed(() => !!focus.value && focus.value.status !== 'ended');
const paused = computed(() => !!focus.value && focus.value.status === 'paused');
const countup = computed(() => !!focus.value && focus.value.mode === 'countup');
const totalSec = computed(() => (focus.value ? Number(focus.value.minutes || 25) * 60 : selMin.value * 60));
const elapsedSec = computed(() =>
  focus.value ? Math.max(0, (nowMs.value - Number(focus.value.at || 0)) / 1000) : 0,
);
const displaySec = computed(() =>
  focus.value ? (countup.value ? elapsedSec.value : Math.max(0, totalSec.value - elapsedSec.value)) : selMin.value * 60,
);
const barOffset = computed(() => {
  const p = focus.value && !countup.value ? Math.min(1, elapsedSec.value / totalSec.value) : 0;
  return (326.7 * p).toFixed(1);
});
const phaseText = computed(() => {
  if (!focus.value) return '准备开始';
  if (paused.value) return '已暂停';
  return String(focus.value.todo || '自由专注');
});
const ended = computed<Record<string, unknown> | null>(() => {
  const e = status.value && status.value.ended;
  return e && typeof e === 'object' ? (e as Record<string, unknown>) : null;
});
const resultText = ref('');
const endedRecAt = computed(() => Number(ended.value?.recAt || 0));
const endedTodo = computed(() => String(ended.value?.todo || '自由专注'));
const endedMin = computed(() => Number(ended.value?.mins || ended.value?.min || 0));

async function persistResult() {
  const at = endedRecAt.value;
  const text = resultText.value.trim();
  if (at && text) {
    try {
      await focusResultSave(at, text, []);
    } catch {
      // 记录回顾失败静默
    }
  }
}
async function decide(action: 'done' | 'again' | 'later') {
  if (busy.value) return;
  busy.value = true;
  try {
    await persistResult();
    const at = endedRecAt.value;
    if (at) await focusDecide(action, at);
    resultText.value = '';
    await load();
  } catch {
    // 结束决定失败静默
  } finally {
    busy.value = false;
  }
}

async function load() {
  const results = await Promise.allSettled([fetchStudyFocus(), fetchStudyState()]);
  if (results[0].status === 'fulfilled') {
    const s = results[0].value;
    status.value = s as unknown as Record<string, unknown>;
    today.value = s.focusToday || {};
  }
  if (results[1].status === 'fulfilled') {
    const st = (results[1].value.state || {}) as Record<string, unknown>;
    weekRounds.value = Array.isArray(st.weekRounds) ? (st.weekRounds as Array<Record<string, unknown>>) : [];
  }
}

async function start() {
  if (busy.value) return;
  busy.value = true;
  try {
    await startStudyFocus(selMin.value);
    await load();
  } catch {
    // 开始失败静默
  } finally {
    busy.value = false;
  }
}
async function togglePause() {
  if (busy.value || !focus.value) return;
  busy.value = true;
  try {
    if (paused.value) await focusResume(Number(focus.value.at));
    else await focusPause(Number(focus.value.at));
    await load();
  } catch {
    // 暂停/继续失败静默
  } finally {
    busy.value = false;
  }
}
async function end() {
  if (busy.value || !focus.value) return;
  busy.value = true;
  try {
    await endStudyFocus(Number(focus.value.at));
    playSound('focus');
    await load();
  } catch {
    // 结束失败静默
  } finally {
    busy.value = false;
  }
}

onMounted(() => {
  void load();
  ticker = setInterval(() => {
    nowMs.value = Date.now();
  }, 500);
});
onUnmounted(() => {
  if (ticker) clearInterval(ticker);
});

defineExpose({ reload: load });
</script>

<template>
  <div class="focuspage" :class="{ run: running }">
    <div id="fxRing">
      <svg viewBox="0 0 120 120" id="fxSvg">
        <circle cx="60" cy="60" r="52" class="fxTrack"></circle>
        <circle cx="60" cy="60" r="52" class="fxBar" :style="{ strokeDashoffset: barOffset }"></circle>
      </svg>
      <div class="fxCenter">
        <b>{{ fmt(displaySec) }}</b>
        <span>{{ phaseText }}</span>
      </div>
    </div>

    <div v-if="ended && !running" class="fxEndCard">
      <b>这轮结束了</b>
      <span>{{ endedTodo }} · {{ endedMin }} 分钟</span>
      <input v-model="resultText" placeholder="一句话记录这轮学了什么（可留空）" @keyup.enter="decide('done')" />
      <div class="fxend-btns">
        <button type="button" :disabled="busy" @click="decide('done')">完成</button>
        <button type="button" class="ghost" :disabled="busy" @click="decide('again')">再来一轮</button>
        <button type="button" class="ghost" :disabled="busy" @click="decide('later')">稍后</button>
      </div>
    </div>

    <div class="fxBtns">
      <button v-if="!running && !ended" id="fxMain" type="button" :disabled="busy" @click="start">
        开始专注 · {{ selMin }} 分钟
      </button>
      <template v-else-if="running">
        <button id="fxMain" class="run" type="button" :disabled="busy" @click="togglePause">
          {{ paused ? '继续' : '暂停' }}
        </button>
        <button id="fxReset" type="button" :disabled="busy" @click="end">结束</button>
      </template>
    </div>

    <div v-if="!running && !ended" class="fxLens">
      <button
        v-for="m in [25, 15, 45, 5]"
        :key="m"
        type="button"
        class="fxLen"
        :class="{ on: selMin === m }"
        @click="selMin = m"
      >
        {{ m === 5 ? '休息 5' : m }}
      </button>
    </div>

    <div id="fxStats">
      <div><b>{{ today.rounds || 0 }}</b><span>今日轮次</span></div>
      <div><b>{{ today.mins || 0 }}</b><span>今日分钟</span></div>
      <div><b>{{ today.week || 0 }}</b><span>本周分钟</span></div>
    </div>

    <div v-if="weekRounds.length" class="fx-history">
      <div class="fxh-title">本周专注记录</div>
      <div v-for="(r, i) in weekRounds.slice(-8).reverse()" :key="i" class="fxh-row">
        <span>{{ String(r.todo || r.text || '自由专注') }}</span>
        <small>{{ String(r.d || '') }} · {{ Number(r.min || 0) }} 分</small>
      </div>
    </div>
  </div>
</template>
