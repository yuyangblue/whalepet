<script setup lang="ts">
import { invoke } from '@tauri-apps/api/core';
import { emit } from '@tauri-apps/api/event';
import { getJson } from './shared/api';
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { fetchPetStatus, fetchPetUsage, fetchWardrobe, saveWardrobe, type WardrobePatch } from './features/pet/api';
import type { PetStatus, PetUsage, Wardrobe } from './features/pet/types';
import { WEAR_PARTS, THEME_DOTS, wearLabel, isWearSelected, type WearPart } from './features/pet/wardrobe';
import { fetchStudyOverview } from './features/study/api';
import { sendChatMessage } from './features/chat/api';
import CheckinPanel from './features/compact/CheckinPanel.vue';
import CalendarPanel from './features/compact/CalendarPanel.vue';
import TodoPanel from './features/compact/TodoPanel.vue';
import FocusPanel from './features/compact/FocusPanel.vue';
import MorePanel from './features/compact/MorePanel.vue';
import CompactChat from './features/compact/CompactChat.vue';
import type { StudyOverview } from './features/study/types';

const now = ref(new Date());
const status = ref<PetStatus | null>(null);
const usage = ref<PetUsage | null>(null);
const overview = ref<StudyOverview | null>(null);
const showUsage = ref(false);
const showActions = ref(false);
const busy = ref(false);
let clockTimer: ReturnType<typeof setInterval> | undefined;
let refreshTimer: ReturnType<typeof setInterval> | undefined;
const showWardrobe = ref(false);
const wardrobe = ref<Wardrobe | null>(null);
const openPart = ref('');
const activeTab = ref('');
const wx = ref<{ temp?: string; desc?: string; city?: string; code?: number } | null>(null);
const pinned = ref(localStorage.getItem('whalepet.panelPin') !== '0');
let wxTimer: ReturnType<typeof setInterval> | undefined;

const timeText = computed(() =>
  now.value.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }),
);
const dateText = computed(() =>
  now.value.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'short' }),
);
const moodText = computed(() => {
  if (!status.value) return '糯米在线';
  return `${status.value.state.mood.label} · ${status.value.state.affinity.level}`;
});
const todoDue = computed(() => overview.value?.summary.todoDue || 0);
const costText = computed(() => `¥${Number(usage.value?.cost || 0).toFixed(2)}`);
const reviewDue = computed(() => overview.value?.summary.reviewDue || 0);
const ckDone = computed(() => overview.value?.summary.checkinDone || 0);
const ckTotal = computed(() => overview.value?.summary.checkinTotal || 0);
const quickMsg = ref('');
const quickBusy = ref(false);
const quickReply = ref('');
async function quickSend() {
  const text = quickMsg.value.trim();
  if (!text || quickBusy.value) return;
  quickBusy.value = true;
  quickReply.value = '';
  try {
    const r = await sendChatMessage(text);
    quickMsg.value = '';
    const reply = (r as unknown as { reply?: string; text?: string }).reply
      || (r as unknown as { text?: string }).text || '已发送';
    quickReply.value = reply;
  } catch (reason) {
    quickReply.value = reason instanceof Error ? reason.message : '发送失败';
  } finally {
    quickBusy.value = false;
  }
}

function wxText(): string {
  if (!wx.value) return '';
  const bits: string[] = [];
  if (wx.value.desc) bits.push(wx.value.desc);
  if (wx.value.temp !== undefined && wx.value.temp !== null && wx.value.temp !== '') bits.push(wx.value.temp + '°');
  if (wx.value.city) bits.push(wx.value.city);
  return bits.join(' ');
}
async function loadWeather() {
  try {
    const rest = await getJson<{ ok: boolean; weather?: boolean }>('/api/settings/rest').catch(() => null);
    if (rest && rest.ok && rest.weather === false) {
      wx.value = null;
      return;
    }
    const w = await getJson<{ ok: boolean; temp?: string; desc?: string; city?: string; code?: number }>(
      '/api/settings/weather',
    );
    wx.value = w && w.ok && w.temp != null ? w : null;
  } catch {
    wx.value = null;
  }
}
async function togglePin() {
  pinned.value = !pinned.value;
  localStorage.setItem('whalepet.panelPin', pinned.value ? '1' : '0');
  try {
    await invoke('set_panel_on_top', { enabled: pinned.value });
  } catch {
    // 置顶切换失败静默
  }
}
function scalePet(delta: number) {
  void emit('pet-scale-step', delta);
}

async function loadAll() {
  const results = await Promise.allSettled([fetchPetStatus(), fetchPetUsage(), fetchStudyOverview()]);
  if (results[0].status === 'fulfilled') status.value = results[0].value;
  if (results[1].status === 'fulfilled') usage.value = results[1].value;
  if (results[2].status === 'fulfilled') overview.value = results[2].value;
}

async function toggleUsage() {
  showActions.value = false;
  showUsage.value = !showUsage.value;
  if (showUsage.value && !usage.value) await loadAll();
}

function toggleActions() {
  showUsage.value = false;
  showActions.value = !showActions.value;
}

async function toggleWardrobe() {
  showUsage.value = false;
  showActions.value = false;
  showWardrobe.value = !showWardrobe.value;
  if (showWardrobe.value) await loadWardrobe();
}

async function loadWardrobe() {
  try {
    wardrobe.value = await fetchWardrobe();
  } catch {
    // 读取失败时保持当前搭配，不打断面板。
  }
}

async function persistWardrobe(patch: WardrobePatch) {
  try {
    wardrobe.value = await saveWardrobe(patch);
    await emit('wardrobe-updated');
  } catch {
    // 写回失败时保持旧搭配，避免面板显示与实际不一致。
  }
}

function pickTheme(name: string) {
  void persistWardrobe({ theme: name });
}

function toggleAutoDress() {
  void persistWardrobe({ autoDress: !(wardrobe.value?.autoDress !== false) });
}

function pickWear(part: WearPart, opt: string) {
  if (!wardrobe.value) return;
  const wear = { ...wardrobe.value.wear };
  if (part.multi) {
    const list = Array.isArray(wear[part.id])
      ? [...(wear[part.id] as string[])]
      : wear[part.id]
        ? [wear[part.id] as string]
        : [];
    const index = list.indexOf(opt);
    if (index >= 0) list.splice(index, 1);
    else {
      list.push(opt);
      while (list.length > part.multi) list.shift();
    }
    wear[part.id] = list;
  } else {
    wear[part.id] = wear[part.id] === opt ? '' : opt;
  }
  void persistWardrobe({ wear });
}

function themeActive(name: string): boolean {
  const current = wardrobe.value?.theme || '原色';
  return current === name;
}

function wearText(part: WearPart): string {
  const raw = wardrobe.value?.wear?.[part.id];
  const list = Array.isArray(raw) ? raw : raw ? [raw] : [];
  return list.length ? list.map(wearLabel).join('、') : '未戴';
}

async function playMotion(id: string) {
  try {
    await invoke('play_pet_motion', { motion: id });
  } catch {
    // 动作不可用时保持面板打开。
  }
}

async function openStudy() {
  if (busy.value) return;
  busy.value = true;
  try {
    await invoke('open_study');
    await invoke('hide_compact_panel');
  } finally {
    busy.value = false;
  }
}

async function openFull() {
  if (busy.value) return;
  busy.value = true;
  try {
    await invoke('show_main_window');
    await invoke('hide_compact_panel');
  } finally {
    busy.value = false;
  }
}

async function hidePanel() {
  await invoke('hide_compact_panel');
}

async function quitApp() {
  await invoke('quit_app');
}

onMounted(() => {
  void loadAll();
  void loadWeather();
  wxTimer = setInterval(() => void loadWeather(), 30 * 60 * 1000);
  invoke('set_panel_on_top', { enabled: pinned.value }).catch(() => {});
  clockTimer = setInterval(() => {
    now.value = new Date();
  }, 1000);
  refreshTimer = setInterval(() => void loadAll(), 15_000);
});

onUnmounted(() => {
  if (clockTimer) clearInterval(clockTimer);
  if (refreshTimer) clearInterval(refreshTimer);
  if (wxTimer) clearInterval(wxTimer);
});
</script>

<template>
  <main class="compact-frame">
    <section class="compact-card">
      <header class="compact-head">
        <div class="compact-brand" data-tauri-drag-region>
          <img src="/icon-whale.png" alt="糯米" draggable="false" />
          <div>
            <strong>{{ timeText }}</strong>
            <span>{{ dateText }}</span>
            <span v-if="wxText()" class="compact-wx">{{ wxText() }}</span>
          </div>
        </div>
        <div class="compact-tools">
          <button type="button" title="消费记录" @click="toggleUsage">¥</button>
          <button type="button" title="动作" @click="toggleActions">▶</button>
          <button type="button" title="换装" @click="toggleWardrobe">✿</button>
          <button type="button" :title="pinned ? '取消置顶' : '窗口置顶'" @click="togglePin">{{ pinned ? '◎' : '○' }}</button>
          <button type="button" title="缩小角色" @click="scalePet(-0.05)">－</button>
          <button type="button" title="放大角色" @click="scalePet(0.05)">＋</button>
          <button type="button" title="完整界面" @click="openFull">⌂</button>
          <button type="button" title="收起" @click="hidePanel">‹</button>
          <button type="button" class="quit" title="退出" @click="quitApp">✕</button>
        </div>
      </header>

      <nav class="compact-tabs">
        <button type="button" :class="{ on: activeTab === 'calendar' }" @click="activeTab = activeTab === 'calendar' ? '' : 'calendar'">日历</button>
        <button type="button" :class="{ on: activeTab === 'checkin' }" @click="activeTab = activeTab === 'checkin' ? '' : 'checkin'">打卡</button>
        <button type="button" :class="{ on: activeTab === 'focus' }" @click="activeTab = activeTab === 'focus' ? '' : 'focus'">专注</button>
        <button type="button" :class="{ on: activeTab === 'todo' }" @click="activeTab = activeTab === 'todo' ? '' : 'todo'">待办</button>
        <button type="button" :class="{ on: activeTab === 'more' }" @click="activeTab = activeTab === 'more' ? '' : 'more'">更多</button>
        <button type="button" :class="{ on: activeTab === 'chat' }" @click="activeTab = activeTab === 'chat' ? '' : 'chat'">聊天</button>
      </nav>

      <section v-if="showWardrobe" class="compact-wardrobe">
        <div class="wd-head">
          <button type="button" class="wd-back" @click="toggleWardrobe">‹ 返回</button>
          <span>换装</span>
        </div>
        <div class="wd-themes">
          <button
            v-for="t in THEME_DOTS"
            :key="t.n"
            type="button"
            class="wd-dot"
            :class="{ on: themeActive(t.n) }"
            :style="{ background: t.c }"
            :title="t.n"
            @click="pickTheme(t.n)"
          ></button>
        </div>
        <button
          type="button"
          class="wd-autodress"
          :class="{ on: wardrobe?.autoDress !== false }"
          @click="toggleAutoDress"
        >
          <s class="wd-auto-dot" aria-hidden="true"></s>
          <span>每天早上自己挑一套搭配</span>
          <em>{{ wardrobe?.autoDress !== false ? '开' : '关' }}</em>
        </button>
        <div class="wd-parts">
          <div v-for="part in WEAR_PARTS" :key="part.id" class="wd-part">
            <button
              type="button"
              class="wd-parthead"
              @click="openPart = openPart === part.id ? '' : part.id"
            >
              <span>{{ part.icon }} {{ part.name }}</span>
              <small>{{ wearText(part) }}</small>
            </button>
            <div v-if="openPart === part.id" class="wd-chips">
              <button
                v-for="opt in part.opts"
                :key="opt"
                type="button"
                class="wd-chip"
                :class="{ on: isWearSelected(wardrobe?.wear || {}, part.id, opt) }"
                @click="pickWear(part, opt)"
              >
                {{ wearLabel(opt) }}
              </button>
            </div>
          </div>
        </div>
      </section>

      <section v-if="!showWardrobe && activeTab === 'checkin'" class="compact-body">
        <CheckinPanel />
      </section>

      <section v-if="!showWardrobe && activeTab === 'calendar'" class="compact-body">
        <CalendarPanel />
      </section>

      <section v-if="!showWardrobe && activeTab === 'todo'" class="compact-body">
        <TodoPanel />
      </section>

      <section v-if="!showWardrobe && activeTab === 'focus'" class="compact-body">
        <FocusPanel />
      </section>

      <section v-if="!showWardrobe && activeTab === 'more'" class="compact-body">
        <MorePanel />
      </section>

      <section v-if="!showWardrobe && activeTab === 'chat'" class="compact-body">
        <CompactChat />
      </section>

      <section v-if="!showWardrobe && activeTab !== 'checkin' && activeTab !== 'calendar' && activeTab !== 'todo' && activeTab !== 'focus' && activeTab !== 'more' && activeTab !== 'chat'" class="compact-body">
        <div class="compact-hero">
          <img src="/icon-whale.png" alt="糯米" />
          <div>
            <strong>{{ moodText }}</strong>
            <small>今天有 {{ todoDue }} 项待办</small>
          </div>
        </div>

        <div class="compact-stats">
          <button type="button" @click="activeTab = 'todo'">
            <span>今日待办</span><b>{{ todoDue }}</b>
          </button>
          <button type="button" @click="openStudy">
            <span>学习计划</span><b>{{ reviewDue }}</b>
          </button>
          <button type="button" @click="activeTab = 'checkin'">
            <span>打卡</span><b>{{ ckTotal ? ckDone + '/' + ckTotal : '—' }}</b>
          </button>
          <button type="button" @click="toggleUsage">
            <span>今日花费</span><b>{{ usage ? costText : '—' }}</b>
          </button>
        </div>

        <p class="compact-note">
          点待办/打卡直接进对应页；学习计划打开完整学习平台；点顶部 ¥/▶/✿ 看消费、选动作、换装。
        </p>
      </section>

      <div v-if="showUsage" class="compact-popover usage-popover">
        <div class="pop-title">消费记录</div>
        <div class="usage-main">
          <b>{{ costText }}</b>
          <span>今日 tokens {{ usage?.total || 0 }}</span>
        </div>
        <div class="usage-row"><span>调用次数</span><b>{{ usage?.calls || 0 }}</b></div>
        <div class="usage-row"><span>缓存命中</span><b>{{ Math.round((usage?.cacheHitRate || 0) * 100) }}%</b></div>
        <div class="usage-row"><span>本周花费</span><b>¥{{ Number(usage?.week?.cost || 0).toFixed(2) }}</b></div>
      </div>

      <div v-if="showActions" class="compact-popover action-popover">
        <div class="pop-title">让它做动作</div>
        <div class="action-list">
          <button
            v-for="action in status?.actions || []"
            :key="action.id"
            type="button"
            @click="playMotion(action.id)"
          >
            {{ action.name }}
          </button>
        </div>
        <p v-if="!status?.actions?.length" class="muted">还没有读到动作。</p>
      </div>

      <div v-if="activeTab !== 'chat'" class="compact-quick">
        <input
          v-model="quickMsg"
          placeholder="和糯米说句话…"
          :disabled="quickBusy"
          @keyup.enter="quickSend"
        />
        <button type="button" :disabled="quickBusy || !quickMsg.trim()" @click="quickSend">
          {{ quickBusy ? '…' : '发送' }}
        </button>
      </div>
      <p v-if="quickReply" class="compact-quick-reply">{{ quickReply }}</p>
    </section>
  </main>
</template>
