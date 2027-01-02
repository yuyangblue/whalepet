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
interface MailBrief { from?: string; subject?: string }
interface ToastItem { id: number; text: string; kind?: string; items?: MailBrief[] }
const notifications = ref<ToastItem[]>([]);
let healthTimer: ReturnType<typeof setInterval> | undefined;
let unlistenNav: (() => void) | undefined;
let unlistenAnchor: (() => void) | undefined;
let unlistenEvents: (() => void) | undefined;
let eventSeq = 0;
const mailDetail = ref<{ text: string; items: MailBrief[] } | null>(null);
function dismissToast(id: number) {
  notifications.value = notifications.value.filter((n) => n.id !== id);
}
function openMail(n: ToastItem) {
  if (n.kind !== 'mail') return;
  mailDetail.value = {
    text: n.text.replace(/^📧\s*糯米：/, ''),
    items: Array.isArray(n.items) ? n.items : [],
  };
  dismissToast(n.id);
}
function closeMail() {
  mailDetail.value = null;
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

function showToast(kind: string, text: string, extra?: { items?: MailBrief[] }) {
  if (!text) return;
  const id = ++eventSeq;
  const items = Array.isArray(extra?.items) ? extra?.items : undefined;
  notifications.value.push({ id, text, kind: kind || undefined, items });
  // 邮件提醒不自动消失：留在右下角直到点开看详情或手动关闭
  if (kind === 'mail') return;
  window.setTimeout(() => dismissToast(id), kind === 'bg' ? 9000 : 6000);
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
  unlistenEvents = await listen<{ kind?: string; text?: string; items?: MailBrief[] }>('agent-event', (event) => {
    const payload = event.payload || {};
    showToast(String(payload.kind || ''), String(payload.text || '').trim(), { items: payload.items });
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
      <div
        v-for="n in notifications"
        :key="n.id"
        class="app-toast"
        :class="[n.kind ? `k-${n.kind}` : '', { clickable: n.kind === 'mail' }]"
        @click="openMail(n)"
      >
        <span class="app-toast-text">{{ n.text }}</span>
        <em v-if="n.kind === 'mail'" class="app-toast-hint">点开看详情</em>
        <button
          v-if="n.kind === 'mail'"
          type="button"
          class="app-toast-x"
          aria-label="关闭邮件提醒"
          title="关闭"
          @click.stop="dismissToast(n.id)"
        >×</button>
      </div>
    </div>
    <div v-if="mailDetail" class="mail-detail-mask" @click.self="closeMail">
      <div class="mail-detail-card" role="dialog" aria-label="邮件提醒">
        <h3>📧 邮件提醒</h3>
        <p class="mail-detail-text">{{ mailDetail.text }}</p>
        <ul v-if="mailDetail.items.length" class="mail-detail-list">
          <li v-for="(m, i) in mailDetail.items" :key="i">
            <b>{{ m.subject || '(无主题)' }}</b>
            <span>{{ m.from || '未知发件人' }}</span>
          </li>
        </ul>
        <div class="mail-detail-actions">
          <button type="button" @click="closeMail">知道了</button>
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
