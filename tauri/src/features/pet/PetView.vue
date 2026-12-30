<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { invoke } from '@tauri-apps/api/core';
import { emit } from '@tauri-apps/api/event';
import { fetchPetStatus, fetchWardrobe, saveWardrobe, type WardrobePatch } from './api';
import { WEAR_PARTS, THEME_DOTS, wearLabel, isWearSelected, type WearPart } from './wardrobe';
import type { PetStatus, Wardrobe } from './types';

const data = ref<PetStatus | null>(null);
const loading = ref(true);
const error = ref('');
const view = ref<'overview' | 'wardrobe' | 'actions'>('overview');
const wardrobe = ref<Wardrobe | null>(null);

const partLabels: Record<string, string> = {
  eye: '眼镜',
  head: '头饰',
  hand: '手持',
  scene: '场景',
};

const companionLabels: Record<string, string> = {
  quiet: '安静',
  normal: '普通',
  active: '主动',
};

const moodRows = computed(() => {
  const mood = data.value?.state.mood;
  if (!mood) return [];
  return [
    { key: 'joy', label: '开心', value: mood.joy },
    { key: 'arousal', label: '活跃', value: mood.arousal },
    { key: 'intimacy', label: '亲近', value: mood.intimacy },
    { key: 'trust', label: '信任', value: mood.trust },
  ];
});

function moodPercent(key: string, value: number): string {
  const percent = key === 'joy' || key === 'arousal' ? (value + 100) / 2 : value;
  return `${Math.max(0, Math.min(100, percent))}%`;
}

async function load(showLoader = true) {
  if (showLoader) loading.value = true;
  error.value = '';
  try {
    data.value = await fetchPetStatus();
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '读取桌宠状态失败';
  } finally {
    loading.value = false;
  }
}

async function loadWardrobe() {
  try {
    wardrobe.value = await fetchWardrobe();
  } catch {
    // 换装读取失败保持当前显示
  }
}

async function persistWardrobe(patch: WardrobePatch) {
  try {
    wardrobe.value = await saveWardrobe(patch);
    await emit('wardrobe-updated');
  } catch {
    // 写回失败保持旧搭配
  }
}

function themeActive(name: string): boolean {
  const current = wardrobe.value?.theme || '原色';
  return current === name;
}
function pickTheme(name: string) {
  void persistWardrobe({ theme: name === '原色' ? '' : name });
}
function pickWear(part: WearPart, opt: string) {
  if (!wardrobe.value) return;
  const wear = { ...wardrobe.value.wear };
  if (part.multi) {
    const list = Array.isArray(wear[part.id]) ? [...(wear[part.id] as string[])] : [];
    const index = list.indexOf(opt);
    if (index >= 0) {
      list.splice(index, 1);
    } else {
      list.push(opt);
      if (list.length > part.multi) list.shift();
    }
    wear[part.id] = list;
  } else {
    wear[part.id] = wear[part.id] === opt ? '' : opt;
  }
  void persistWardrobe({ wear });
}

async function playMotion(id: string) {
  try {
    await invoke('play_pet_motion', { motion: id });
  } catch {
    // 动作播放失败静默
  }
}

function openWardrobe() {
  view.value = 'wardrobe';
  void loadWardrobe();
}
function openActions() {
  view.value = 'actions';
}

onMounted(() => load());
</script>

<template>
  <article class="feature-page pet-page">
    <header class="pet-head">
      <div>
        <p class="eyebrow">小桌宠</p>
        <h1>桌宠状态</h1>
        <p>点「衣服」换装、点「动作」让它做个动作；心情与外观在这里查看。</p>
      </div>
      <div class="pet-actions">
        <button type="button" class="pet-tool" @click="openWardrobe">👗 衣服</button>
        <button type="button" class="pet-tool" @click="openActions">▶ 动作</button>
        <button type="button" :disabled="loading" @click="load(true)">
          {{ loading ? '读取中…' : '刷新' }}
        </button>
      </div>
    </header>

    <p v-if="loading && !data" class="muted">正在读取桌宠状态…</p>
    <section v-else-if="error && !data" class="panel study-error">
      <h2>桌宠状态暂时没连上</h2>
      <p>{{ error }}</p>
      <button type="button" @click="load(true)">重试</button>
    </section>

    <template v-else-if="data">
      <template v-if="view === 'overview'">
        <section class="pet-hero">
          <img src="/icon-whale.png" alt="糯米桌宠" />
          <div class="pet-hero-main">
            <span class="pet-model-id">{{ data.character.modelId || '未加载模型' }}</span>
            <h2>{{ data.character.name }}</h2>
            <p>{{ data.character.modelName || '模型清单未找到' }}</p>
            <p class="pet-source">{{ data.character.source || '桌面模型状态展示' }}</p>
            <div class="pet-badges">
              <span class="pet-badge mood">{{ data.state.mood.label }} · {{ data.state.mood.stage }}</span>
              <span class="pet-badge bond">好感 {{ data.state.affinity.level }}</span>
              <span class="pet-badge">
                {{ companionLabels[data.settings.companion.mode] || data.settings.companion.mode }}
              </span>
            </div>
          </div>
          <div class="pet-hero-side">
            <span>缩放 {{ Math.round(data.settings.zoom * 100) }}%</span>
            <span>{{ data.window.pin ? '窗口置顶' : '未置顶' }}</span>
            <span>{{ data.window.collapsed ? '已收起' : '展开中' }}</span>
            <span v-if="data.window.width">{{ data.window.width }} × {{ data.window.height }}</span>
          </div>
        </section>

        <p v-if="data.manifestError" class="inline-error">模型清单读取异常：{{ data.manifestError }}</p>
        <p v-if="data.windowError" class="inline-error">窗口状态读取异常：{{ data.windowError }}</p>

        <section class="pet-grid">
          <article class="pet-panel">
            <div class="panel-title">
              <div><h2>心情</h2><p>四维心情与关系阶段</p></div>
              <span class="pet-affinity">{{ data.state.affinity.value }}/100</span>
            </div>
            <div class="mood-list">
              <div v-for="row in moodRows" :key="row.key" class="mood-row">
                <span>{{ row.label }}</span>
                <div class="mood-track"><i :style="{ width: moodPercent(row.key, row.value) }"></i></div>
                <b>{{ row.value }}</b>
              </div>
            </div>
            <p class="pet-tip">好感「{{ data.state.affinity.level }}」：{{ data.state.affinity.tip }}</p>
          </article>

          <article class="pet-panel">
            <div class="panel-title">
              <div><h2>外观</h2><p>当前搭配与配色</p></div>
              <button type="button" class="pet-link" @click="openWardrobe">换装 ›</button>
            </div>
            <div class="pet-chips">
              <span>主题 · {{ data.appearance.theme }}</span>
              <span>界面 · {{ data.appearance.uiTheme === 'dark' ? '深色' : '浅色' }}</span>
              <span>皮肤 · {{ data.appearance.skin }}</span>
            </div>
            <div v-if="data.appearance.wear.length" class="pet-wear">
              <span v-for="item in data.appearance.wear" :key="item.part">
                <small>{{ partLabels[item.part] || item.part }}</small>{{ item.value }}
              </span>
            </div>
            <p v-else class="pet-tip">当前没有额外搭配。</p>
          </article>

          <article class="pet-panel">
            <div class="panel-title">
              <div><h2>陪伴</h2><p>主动程度与安静时段</p></div>
            </div>
            <div class="pet-chips">
              <span>模式 · {{ companionLabels[data.settings.companion.mode] || data.settings.companion.mode }}</span>
              <span>安静 {{ data.settings.companion.quietStart }}–{{ data.settings.companion.quietEnd }}</span>
              <span>{{ data.settings.companion.quietNow ? '当前在安静时段' : '当前可主动陪伴' }}</span>
            </div>
            <p class="pet-tip">可在学习平台「设置 → 陪伴节奏」调整。</p>
          </article>
        </section>

        <section class="panel pet-actions-panel">
          <div class="panel-title">
            <div>
              <h2>模型动作</h2>
              <p>点下方按钮让糯米动一下，或点「动作」进入动作中心。</p>
            </div>
            <button type="button" class="pet-link" @click="openActions">动作 ›</button>
          </div>
          <p v-if="!data.actions.length" class="empty-state">当前没有读到模型动作。</p>
          <div v-else class="action-grid">
            <button v-for="action in data.actions" :key="action.id" class="action-btn" @click="playMotion(action.id)">
              {{ action.name }}<small>{{ action.loop ? '循环' : '单次' }}</small>
            </button>
          </div>
        </section>
      </template>

      <section v-else-if="view === 'wardrobe'" class="panel pet-sub">
        <div class="panel-title">
          <div><h2>换装</h2><p>选主题配色与各部位，点一下即时生效</p></div>
          <button type="button" class="pet-back" @click="view = 'overview'">‹ 返回</button>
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
        <div v-if="wardrobe" class="wd-body">
          <div v-for="part in WEAR_PARTS" :key="part.id" class="wd-part">
            <h3>{{ part.icon }} {{ part.name }}<small v-if="part.multi">（最多 {{ part.multi }} 个）</small></h3>
            <div class="wd-chips">
              <button
                v-for="opt in part.opts"
                :key="opt"
                type="button"
                class="wd-chip"
                :class="{ on: isWearSelected(wardrobe.wear || {}, part.id, opt) }"
                @click="pickWear(part, opt)"
              >
                {{ wearLabel(opt) }}
              </button>
            </div>
          </div>
        </div>
        <p v-else class="muted">读取换装中…</p>
      </section>

      <section v-else class="panel pet-sub">
        <div class="panel-title">
          <div><h2>动作</h2><p>点一下让糯米做个动作</p></div>
          <button type="button" class="pet-back" @click="view = 'overview'">‹ 返回</button>
        </div>
        <p v-if="!data.actions.length" class="empty-state">当前没有读到模型动作。</p>
        <div v-else class="action-grid">
          <button v-for="action in data.actions" :key="action.id" class="action-btn" @click="playMotion(action.id)">
            {{ action.name }}<small>{{ action.loop ? '循环' : '单次' }}</small>
          </button>
        </div>
      </section>
    </template>
  </article>
</template>

<style scoped>
.pet-tool {
  cursor: pointer;
}
.pet-link {
  border: 1px solid rgba(40, 106, 132, 0.25);
  background: rgba(255, 255, 255, 0.8);
  color: #2f5e70;
  border-radius: 8px;
  padding: 3px 10px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.pet-sub {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 18px;
}
.pet-back {
  border: 1px solid rgba(40, 106, 132, 0.2);
  background: rgba(255, 255, 255, 0.8);
  color: #507184;
  border-radius: 8px;
  padding: 4px 12px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.wd-themes {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.wd-dot {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  border: 2px solid transparent;
  cursor: pointer;
  box-shadow: inset 0 0 0 2px rgba(255, 255, 255, 0.7);
}
.wd-dot.on {
  border-color: #2c498b;
  transform: scale(1.12);
}
.wd-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.wd-part h3 {
  margin: 0 0 6px;
  font-size: 13px;
  color: #2c498b;
}
.wd-part h3 small {
  color: #9a8667;
  font-weight: normal;
}
.wd-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.wd-chip {
  border: 1px solid rgba(59, 94, 168, 0.22);
  background: #fff;
  color: #4a5a7a;
  border-radius: 999px;
  padding: 5px 12px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.wd-chip.on {
  background: linear-gradient(135deg, #6e8ad4, #3b5ea8);
  color: #fff;
  border-color: transparent;
}
.action-btn {
  border: 1px solid rgba(59, 94, 168, 0.18);
  background: #fffdf7;
  border-radius: 10px;
  padding: 8px 10px;
  font: inherit;
  font-size: 12.5px;
  color: #3c4e75;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 2px;
  text-align: left;
}
.action-btn:hover {
  background: #eaf3f7;
}
.action-btn small {
  color: #9a8667;
  font-size: 10px;
}
.action-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(110px, 1fr));
  gap: 8px;
}
</style>
