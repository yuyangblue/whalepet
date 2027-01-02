<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { listen } from '@tauri-apps/api/event';
import { invoke } from '@tauri-apps/api/core';
import { FEATURES, type FeatureId } from './features/registry';
import { appVersion, getJson, restartSidecar, sidecarStatus } from './shared/api';
import { openFeature } from './shared/nav';

const active = ref<FeatureId>('chat');
const version = ref('连接中…');
const backend = ref('Python 连接中…');
const backendFailed = ref(false);
const backendEpoch = ref(0);
let backendDown = true;
const current = computed(() => FEATURES.find((item) => item.id === active.value) || FEATURES[0]);
const FEATURE_COLORS: Record<string, string> = { chat: '#A8D8F0', study: '#F6D98B', memory: '#CDBDF2', plugins: '#A8E0D0', qq: '#8FD3E8', pet: '#F2A0AE', settings: '#B9C8F2' };
function openFeatureFromEvent(event: Event) {
  const detail = (event as CustomEvent<{ id?: string }>).detail;
  const id = detail && detail.id;
  if (id && FEATURES.some((item) => item.id === id)) active.value = id as FeatureId;
}
function featColor(id: string): string {
  return FEATURE_COLORS[id] || '#A8D8F0';
}
const theme = ref<'light' | 'dark'>(
  (localStorage.getItem('whalepet.theme') as 'light' | 'dark') || 'light',
);
function applyTheme() {
  document.documentElement.setAttribute('data-theme', theme.value);
}
function toggleTheme() {
  theme.value = theme.value === 'dark' ? 'light' : 'dark';
  localStorage.setItem('whalepet.theme', theme.value);
  applyTheme();
}
async function openStudyPlatform() {
  try {
    await invoke('open_study');
  } catch {
    // 打开学习平台失败静默
  }
}
const notifications = ref<Array<{ id: number; text: string; kind?: string }>>([]);
let healthTimer: ReturnType<typeof setInterval> | undefined;
let unlistenNav: (() => void) | undefined;
let unlistenAnchor: (() => void) | undefined;
let unlistenEvents: (() => void) | undefined;
let eventSeq = 0;
const mailDetail = ref('');
function openMail(n: { kind?: string; text: string }) {
  if (n.kind !== 'mail') return;
  mailDetail.value = n.text.replace(/^📧\s*糯米：/, '');
}

async function connectBackend() {
  backendFailed.value = false;
  try {
    const status = await sidecarStatus();
    if (!status.ok || !status.port) throw new Error(status.err || '后端未启动');
    await getJson<{ ok: boolean }>('/api/study/health');
    backend.value = `Python 已连接 · ${status.port}`;
    if (backendDown) {
      backendDown = false;
      backendEpoch.value += 1;
    }
  } catch {
    backend.value = 'Python 未连接';
    backendFailed.value = true;
    backendDown = true;
  }
}

async function reconnectBackend() {
  backend.value = 'Python 重连中…';
  backendFailed.value = false;
  await restartSidecar();
  await connectBackend();
}

function showToast(kind: string, text: string) {
  if (!text) return;
  const id = ++eventSeq;
  notifications.value.push({ id, text, kind: kind || undefined });
  window.setTimeout(() => {
    notifications.value = notifications.value.filter((n) => n.id !== id);
  }, kind === 'mail' ? 12000 : kind === 'bg' ? 9000 : 6000);
}

onMounted(async () => {
  applyTheme();
  try {
    version.value = await appVersion();
  } catch {
    version.value = '开发壳';
  }
  await connectBackend();
  healthTimer = setInterval(() => void connectBackend(), 5000);
  unlistenEvents = await listen<{ kind?: string; text?: string }>('agent-event', (event) => {
    const payload = event.payload || {};
    showToast(String(payload.kind || ''), String(payload.text || '').trim());
  });
  unlistenNav = await listen<string>('navigate-feature', (event) => {
    const id = event.payload as FeatureId;
    if (FEATURES.some((item) => item.id === id)) active.value = id;
  });
  window.addEventListener('whalepet:open-feature', openFeatureFromEvent);
  unlistenAnchor = await listen<string>('navigate-anchor', (event) => {
    const anchor = String(event.payload || '');
    if (anchor) openFeature(active.value, anchor);
  });
  try {
    const pending = await invoke<{ feature?: string; anchor?: string }>('main_ready');
    if (pending && pending.feature && FEATURES.some((item) => item.id === pending.feature)) {
      openFeature(pending.feature, pending.anchor || '');
    }
  } catch {
    // 旧内核没有 main_ready 时忽略
  }
});

onUnmounted(() => {
  if (healthTimer) clearInterval(healthTimer);
  if (unlistenNav) unlistenNav();
  if (unlistenAnchor) unlistenAnchor();
  if (unlistenEvents) unlistenEvents();
  window.removeEventListener('whalepet:open-feature', openFeatureFromEvent);
});
</script>

<template>
  <main class="shell star">
    <div class="app-toasts">
      <div v-for="n in notifications" :key="n.id" class="app-toast" :class="[n.kind ? `k-${n.kind}` : '', { clickable: n.kind === 'mail' }]" @click="openMail(n)">{{ n.text }}</div>
    </div>
    <div v-if="mailDetail" class="mail-detail-mask" @click.self="mailDetail = ''">
      <div class="mail-detail-card">
        <h3>📧 邮件提醒</h3>
        <p>{{ mailDetail }}</p>
        <div class="mail-detail-actions">
          <button type="button" @click="mailDetail = ''">知道了</button>
        </div>
      </div>
    </div>
    <aside class="sidebar">
      <div class="brand">
        <img src="/icon-whale.png" alt="糯米" />
        <div class="brand-tx">
          <b>糯米</b>
          <span>陪在你身边</span>
        </div>
      </div>
      <div class="nav-label">· 功能</div>
      <nav>
        <button
          v-for="feature in FEATURES"
          :key="feature.id"
          :class="{ active: active === feature.id }"
          :style="{ '--tab': featColor(feature.id) }"
          type="button"
          @click="active = feature.id"
        >
          <span class="nav-dot"></span>
          <span class="nav-tx">
            <b>{{ feature.title }}</b>
            <small>{{ feature.caption }}</small>
          </span>
        </button>
        <button
          type="button"
          class="shortcut-study"
          style="--tab: #F6D98B"
          title="在独立窗口打开完整学习平台"
          @click="openStudyPlatform"
        >
          <span class="nav-dot"></span>
          <span class="nav-tx">
            <b>学习平台</b>
            <small>独立窗口快捷打开</small>
          </span>
        </button>
      </nav>
      <footer>
        <button type="button" class="theme-toggle" @click="toggleTheme">
          {{ theme === 'dark' ? '☀ 浅色' : '☾ 深色' }}
        </button>
        <div>Tauri {{ version }}</div>
        <div class="backend-state">{{ backend }}</div>
        <button v-if="backendFailed" class="backend-retry" type="button" @click="reconnectBackend">
          重连后端
        </button>
      </footer>
    </aside>
    <section class="workspace">
      <component :is="current.component" :key="`${current.id}-${backendEpoch}`" />
    </section>
  </main>
</template>
