<script setup lang="ts">
import { invoke } from '@tauri-apps/api/core';
import { emit, listen } from '@tauri-apps/api/event';
import { getCurrentWindow } from '@tauri-apps/api/window';
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue';
import { fetchPetStatus, fetchWardrobe, saveWardrobe } from './features/pet/api';
import { sendChatMessage } from './features/chat/api';
import { getJson } from './shared/api';
import type { PetStatus, Wardrobe } from './features/pet/types';
import { EXTRA_OUTFITS, randomOutfit, WEAR_PARTS, THEMES } from './features/pet/wardrobe';

const status = ref<PetStatus | null>(null);
const busy = ref(false);
const petCanvas = ref<HTMLCanvasElement | null>(null);
const liveReady = ref(false);
const liveError = ref('');
const bubbleText = ref('');
const clockText = ref('');
const quickMsg = ref('');
const quickBusy = ref(false);
const petScale = ref(Number(localStorage.getItem('whalepet.petScale') || '1'));
const collapsed = ref(false);
const layoutBusy = ref(false);
const dragState = { down: false, moved: false, holdFired: false, x: 0, y: 0 };
const petLines = ['嗯？怎么啦', '今天也一起加油吧', '我在这儿呢', '要不要先休息一下'];
const petHoldLines = ['……就这样待一会儿吧', '好暖和', '别动，让我靠一下'];
const idleShows = ['aidale', 'selfie', 'selfieQuick', 'ketchup', 'openLid', 'bubble', 'nod', 'shake', 'tilt', 'surprise', 'yawn'];
let pixiApp: any = null;
let liveModel: any = null;
let baseModelWidth = 0;
let baseModelHeight = 0;
let hitMask: {
  w: number;
  h: number;
  bits: number[];
  bbox: { x: number; y: number; w: number; h: number } | null;
  mode: string;
} | null = null;
let bubbleTimer: ReturnType<typeof setTimeout> | undefined;
let holdTimer: ReturnType<typeof setTimeout> | undefined;
let hitTimer: ReturnType<typeof setInterval> | undefined;
let idleTimer: ReturnType<typeof setInterval> | undefined;
let fpsTimer: ReturnType<typeof setInterval> | undefined;
let timer: ReturnType<typeof setInterval> | undefined;
let clockTimer: ReturnType<typeof setInterval> | undefined;
let restTimer: ReturnType<typeof setInterval> | undefined;
let lastDirect = performance.now();
let lastGaze = 0;
let sleeping = false;
let unlistenMotion: (() => void) | undefined;
let unlistenSay: (() => void) | undefined;
let unlistenScale: (() => void) | undefined;

const moodText = computed(() => {
  if (!status.value) return '糯米在线';
  const mood = status.value.state.mood;
  return `${mood.label} · ${status.value.state.affinity.level}`;
});

const bubbleMain = computed(() => bubbleText.value || moodText.value);

const detailText = computed(() => {
  if (!status.value) return '正在读状态';
  const companion = status.value.settings.companion;
  return companion.quietNow ? `安静时段 ${companion.quietStart}–${companion.quietEnd}` : '可以陪你一会儿';
});

const wardrobeState: { wear: Record<string, string | string[]>; theme: string; uiTheme: string } = {
  wear: {},
  theme: '',
  uiTheme: 'light',
};
let wearKeys: string[] = [];
let extraSprites: Array<{ id: string; sprite: any }> = [];
let unlistenWardrobe: (() => void) | undefined;
let autoDressTimer: ReturnType<typeof setInterval> | undefined;

function computeWearKeys() {
  const table = (window as any).EXPRESSIONS || {};
  const keys = new Set<string>();
  for (const part of WEAR_PARTS) {
    for (const opt of part.opts) {
      const entry = table[opt];
      if (entry?.Parameters) for (const param of entry.Parameters) keys.add(param.Id);
    }
  }
  wearKeys = [...keys];
}

function applyThemeFilter() {
  const canvas = petCanvas.value;
  if (canvas) canvas.style.filter = (wardrobeState.theme && THEMES[wardrobeState.theme]) || '';
}

function buildExtraSprites() {
  const PIXI = (window as any).PIXI;
  extraSprites = [];
  if (!PIXI?.Sprite || !liveModel) return;
  for (const cfg of EXTRA_OUTFITS) {
    try {
      const sprite = new PIXI.Sprite(PIXI.Texture.from(cfg.src));
      sprite.visible = false;
      liveModel.addChild(sprite);
      extraSprites.push({ id: cfg.id, sprite });
    } catch {
      // 单个服装贴片加载失败不影响桌宠
    }
  }
}

function applyExtraOutfits() {
  if (!liveModel) return;
  const iw = liveModel.internalModel?.width || baseModelWidth || 1;
  const ih = liveModel.internalModel?.height || baseModelHeight || 1;
  const sel = wardrobeState.wear?.extra;
  for (const { id, sprite } of extraSprites) {
    const cfg = EXTRA_OUTFITS.find((o) => o.id === id);
    if (!cfg) continue;
    const on = sel === id && sprite.texture?.width;
    sprite.visible = Boolean(on);
    if (!on) continue;
    sprite.anchor.set(cfg.ax ?? 0.5, cfg.ay ?? 0);
    sprite.width = cfg.w * iw;
    sprite.scale.y = sprite.scale.x;
    sprite.x = cfg.x * iw;
    sprite.y = cfg.y * ih;
  }
}

function applyWardrobeFrame() {
  const core = liveModel?.internalModel?.coreModel;
  if (!core) return;
  for (const key of wearKeys) {
    try { core.setParameterValueById(key, 0); } catch { /* 忽略单参数异常 */ }
  }
  for (const part of WEAR_PARTS) {
    const raw = wardrobeState.wear?.[part.id];
    const sels = Array.isArray(raw) ? raw : raw ? [raw] : [];
    for (const sel of sels) {
      const entry = (window as any).EXPRESSIONS?.[sel];
      if (!entry?.Parameters) continue;
      for (const param of entry.Parameters) {
        try { core.setParameterValueById(param.Id, +param.Value || 0); } catch { /* 忽略 */ }
      }
    }
  }
}

async function loadWardrobe() {
  try {
    const data = await fetchWardrobe();
    wardrobeState.wear = data.wear || {};
    wardrobeState.theme = data.theme || '';
    wardrobeState.uiTheme = data.uiTheme || 'light';
    applyThemeFilter();
    void maybeAutoDress(data);
  } catch {
    // 读取失败时保持当前外观。
  }
}

function todayKey(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

// 每天第一次检查到新的一天时，让糯米自己挑一套搭配（可在换装面板关闭）。
async function maybeAutoDress(data: Wardrobe) {
  const today = todayKey();
  if (data.autoDress === false || data.autoDressDate === today) return;
  const outfit = randomOutfit(data.wear);
  try {
    const saved = await saveWardrobe({
      wear: outfit.wear,
      autoDress: true,
      autoDressDate: today,
    });
    wardrobeState.wear = saved.wear || outfit.wear;
    wardrobeState.uiTheme = saved.uiTheme || wardrobeState.uiTheme;
    applyThemeFilter();
    await emit('wardrobe-updated');
    showSay('早上好呀，今天这套搭配是我自己挑的，好看吗？');
  } catch {
    // 保存失败就保持原样，下次检查再试。
  }
}

async function loadStatus() {
  try {
    status.value = await fetchPetStatus();
  } catch {
    status.value = null;
  }
}

function wakeGovernor() {
  lastDirect = performance.now();
  if (!sleeping || !pixiApp) return;
  sleeping = false;
  pixiApp.ticker.start();
  const shared = (window as any).PIXI?.Ticker?.shared;
  if (shared) shared.start();
}

function setFps(fps: number) {
  if (!pixiApp) return;
  pixiApp.ticker.maxFPS = fps;
  const shared = (window as any).PIXI?.Ticker?.shared;
  if (shared) shared.maxFPS = fps;
}

function startFpsGovernor() {
  fpsTimer = setInterval(() => {
    if (!pixiApp) return;
    const now = performance.now();
    const shouldSleep =
      !document.hidden &&
      collapsed.value &&
      now - lastDirect > 60_000 &&
      now - lastGaze > 60_000;
    if (shouldSleep !== sleeping) {
      sleeping = shouldSleep;
      if (sleeping) {
        pixiApp.ticker.stop();
        const shared = (window as any).PIXI?.Ticker?.shared;
        if (shared) shared.stop();
      } else {
        pixiApp.ticker.start();
        const shared = (window as any).PIXI?.Ticker?.shared;
        if (shared) shared.start();
      }
    }
    if (sleeping) return;
    const fps = document.hidden ? 5 : now - lastDirect < 12_000 ? 60 : now - lastGaze < 4_000 ? 30 : 15;
    setFps(fps);
  }, 1500);
}

function idleAction() {
  if (restCfg.idle === false) return;
  if (!liveModel || document.hidden || dragState.down || sleeping) return;
  const name = idleShows[Math.floor(Math.random() * idleShows.length)];
  try {
    liveModel.motion(name);
  } catch {
    // 动作不可用时保持当前姿势。
  }
  wakeGovernor();
}

function petPixelMask(rgba: Uint8ClampedArray, width: number, height: number, gridN = 64) {
  const n = Math.max(16, Math.min(128, Number(gridN) || 64));
  if (!rgba || !width || !height || rgba.length < width * height * 4) return null;
  const corners = [0, width - 1, (height - 1) * width, width * height - 1];
  const bg = [0, 0, 0];
  corners.forEach((index) => {
    const offset = index * 4;
    bg[0] += rgba[offset] / corners.length;
    bg[1] += rgba[offset + 1] / corners.length;
    bg[2] += rgba[offset + 2] / corners.length;
  });
  const activeAt = (x: number, y: number) => {
    const offset = (y * width + x) * 4;
    const r = rgba[offset];
    const g = rgba[offset + 1];
    const b = rgba[offset + 2];
    const a = rgba[offset + 3];
    if (a <= 12) return false;
    const dr = r - bg[0];
    const dg = g - bg[1];
    const db = b - bg[2];
    return dr * dr + dg * dg + db * db > 18 * 18 || Math.max(r, g, b) > 14;
  };
  let minX = width;
  let minY = height;
  let maxX = -1;
  let maxY = -1;
  let active = 0;
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (activeAt(x, y)) {
        active++;
        minX = Math.min(minX, x);
        maxX = Math.max(maxX, x);
        minY = Math.min(minY, y);
        maxY = Math.max(maxY, y);
      }
    }
  }
  if (maxX < minX || maxY < minY) {
    return { mode: 'empty', bbox: null, bits: [], w: n, h: n, coverage: 0 };
  }
  const bw = maxX - minX + 1;
  const bh = maxY - minY + 1;
  const bits = new Array(n * n).fill(0);
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const x0 = Math.floor(minX + (i * bw) / n);
      const x1 = Math.max(x0 + 1, Math.floor(minX + ((i + 1) * bw) / n));
      const y0 = Math.floor(minY + (j * bh) / n);
      const y1 = Math.max(y0 + 1, Math.floor(minY + ((j + 1) * bh) / n));
      let hit = 0;
      let total = 0;
      for (let yy = y0; yy < Math.min(height, y1); yy += 2) {
        for (let xx = x0; xx < Math.min(width, x1); xx += 2) {
          total++;
          if (activeAt(xx, yy)) hit++;
        }
      }
      bits[j * n + i] = total && hit / total >= 0.16 ? 1 : 0;
    }
  }
  return {
    mode: active / (width * height) > 0.96 ? 'opaque-failed' : 'color',
    bbox: { x: minX / width, y: minY / height, w: bw / width, h: bh / height },
    bits,
    w: n,
    h: n,
    coverage: active / (width * height),
  };
}

function fitLive2D() {
  if (!pixiApp || !liveModel || !petCanvas.value) return;
  const host = petCanvas.value.parentElement;
  const width = host?.clientWidth || 0;
  const height = host?.clientHeight || 0;
  if (width <= 0 || height <= 0) return;
  pixiApp.renderer.resize(width, height);
  const scale = Math.min(width / baseModelWidth, height / baseModelHeight) * 0.98;
  liveModel.scale.set(scale);
  let x = (width - baseModelWidth * scale) / 2;
  let y = height - baseModelHeight * scale;
  // 用实际不透明像素的包围盒对齐：脚底停在输入栏上方约 2px，避免透明留白或遮挡角色。
  const bbox = hitMask?.bbox;
  if (bbox && bbox.w > 0 && bbox.h > 0) {
    const unit = Math.max(baseModelWidth, baseModelHeight);
    const footY = (bbox.y + bbox.h) * unit;
    const centerX = (bbox.x + bbox.w / 2) * unit;
    x = width / 2 - centerX * scale;
    y = height - 3 - footY * scale;
  }
  liveModel.position.set(x, y);
}

function measureHitMask() {
  if (!pixiApp || !liveModel) return;
  const PIXI = (window as any).PIXI;
  try {
    const size = 256;
    const texture = PIXI.RenderTexture.create({ width: size, height: size });
    const oldScale = liveModel.scale.x;
    const oldX = liveModel.x;
    const oldY = liveModel.y;
    const scale = size / Math.max(baseModelWidth, baseModelHeight);
    liveModel.scale.set(scale);
    liveModel.position.set(0, 0);
    pixiApp.renderer.render(liveModel, { renderTexture: texture });
    const pixels = pixiApp.renderer.extract.pixels(texture);
    texture.destroy(true);
    liveModel.scale.set(oldScale);
    liveModel.position.set(oldX, oldY);
    const detected = petPixelMask(pixels, size, size, 64);
    if (!detected?.bbox) {
      hitMask = null;
      return;
    }
    let bits = detected.bits;
    let mode = detected.mode;
    if (mode === 'opaque-failed') {
      bits = [];
      for (let j = 0; j < detected.h; j++) {
        for (let i = 0; i < detected.w; i++) {
          const u = (i + 0.5) / detected.w;
          const v = (j + 0.5) / detected.h;
          const head = ((u - 0.5) / 0.3) ** 2 + ((v - 0.5) / 0.27) ** 2 <= 1;
          const body = v >= 0.6 && Math.abs(u - 0.5) <= 0.23 + (v - 0.6) * 0.22;
          bits.push(head || body ? 1 : 0);
        }
      }
    }
    hitMask = { ...detected, bits, mode };
  } catch {
    hitMask = null;
  }
}

function whaleHitRects(): number[][] {
  const canvas = petCanvas.value;
  if (!canvas || !liveModel) return [];
  const canvasRect = canvas.getBoundingClientRect();
  let bounds: any;
  try {
    bounds = liveModel.getBounds();
  } catch {
    return [[canvasRect.left, canvasRect.top, canvasRect.width, canvasRect.height]];
  }
  if (!hitMask?.bbox) {
    return [[canvasRect.left + bounds.x, canvasRect.top + bounds.y, bounds.width, bounds.height]];
  }
  const bbox = hitMask.bbox;
  const baseX = canvasRect.left + bounds.x + bbox.x * bounds.width;
  const baseY = canvasRect.top + bounds.y + bbox.y * bounds.height;
  const width = bbox.w * bounds.width;
  const height = bbox.h * bounds.height;
  const n = hitMask.w;
  const rects: number[][] = [];
  for (let j = 0; j < n; j++) {
    let x = 0;
    while (x < n) {
      if (!hitMask.bits[j * n + x]) {
        x++;
        continue;
      }
      const start = x;
      while (x < n && hitMask.bits[j * n + x]) x++;
      const gx0 = Math.max(0, start - 1);
      const gx1 = Math.min(n, x + 1);
      const gy0 = Math.max(0, j - 1);
      const gy1 = Math.min(n, j + 2);
      rects.push([
        baseX + (gx0 * width) / n,
        baseY + (gy0 * height) / n,
        ((gx1 - gx0) * width) / n,
        ((gy1 - gy0) * height) / n,
      ]);
    }
  }
  return rects.length ? rects : [[canvasRect.left, canvasRect.top, canvasRect.width, canvasRect.height]];
}

async function initLive2D() {
  const PIXI = (window as any).PIXI;
  if (!PIXI?.Application || !PIXI?.live2d || !petCanvas.value) {
    liveError.value = 'Live2D 运行时未加载';
    return;
  }
  try {
    const host = petCanvas.value.parentElement;
    const width = host?.clientWidth || 220;
    const height = host?.clientHeight || 240;
    pixiApp = new PIXI.Application({
      view: petCanvas.value,
      width,
      height,
      backgroundAlpha: 0,
      antialias: true,
      resolution: Math.min(window.devicePixelRatio || 1, 2),
      autoDensity: true,
    });
    const model = await PIXI.live2d.Live2DModel.from(
      '/live2d/model/c_0120.model3.json',
      { autoInteract: false },
    );
    liveModel = model;
    pixiApp.stage.addChild(model);
    // 调试钩子：供 CDP/测试读取模型与调校新衣服挂点
    (window as any).__PET_MODEL__ = model;
    (window as any).__EXTRA_OUTFITS__ = EXTRA_OUTFITS;
    (window as any).__WARDROBE__ = wardrobeState;
    baseModelWidth = model.width || model.internalModel?.width || 1;
    baseModelHeight = model.height || model.internalModel?.height || 1;
    fitLive2D();
    measureHitMask();
    fitLive2D();
    try {
      model.motion('idle');
    } catch {
      // 模型没有 idle 动作时保持默认姿势。
    }
    computeWearKeys();
    buildExtraSprites();
    applyThemeFilter();
    pixiApp.ticker.add(() => {
      applyWardrobeFrame();
      applyExtraOutfits();
    });
    liveReady.value = true;
    await nextTick();
    publishHitRects();
  } catch (error) {
    liveError.value = error instanceof Error ? error.message : 'Live2D 加载失败';
  }
}

function elementRect(element: Element | null, pad = 0): number[] | null {
  if (!element) return null;
  const rect = element.getBoundingClientRect();
  if (rect.width < 2 || rect.height < 2) return null;
  return [rect.left - pad, rect.top - pad, rect.width + pad * 2, rect.height + pad * 2];
}

function publishHitRects() {
  const rects = whaleHitRects();
  if (!collapsed.value) {
    const bubble = elementRect(document.querySelector('.pet-bubble'), 3);
    if (bubble) rects.push(bubble);
  }
  const tools = elementRect(
    document.querySelector(collapsed.value ? '.pet-collapsed-bar' : '.pet-tools'),
    3,
  );
  if (tools) rects.push(tools);
  const feet = elementRect(document.querySelector('.pet-feet'), 3);
  if (feet) rects.push(feet);
  if (!rects.length) {
    const stage = elementRect(document.querySelector('.pet-stage'));
    if (stage) rects.push(stage);
  }
  void invoke('set_pet_hit_rects', { rects }).catch(() => {});
}

function showPetLine(lines: string[]) {
  bubbleText.value = lines[Math.floor(Math.random() * lines.length)];
  if (bubbleTimer) clearTimeout(bubbleTimer);
  bubbleTimer = setTimeout(() => {
    bubbleText.value = '';
  }, 2400);
}

function showSay(text: string) {
  const t = String(text || '').trim();
  if (!t) return;
  bubbleText.value = t;
  if (bubbleTimer) clearTimeout(bubbleTimer);
  bubbleTimer = setTimeout(() => {
    bubbleText.value = '';
  }, 9000);
}

function tickClock() {
  const d = new Date();
  clockText.value = d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
}

async function quickSay() {
  const text = quickMsg.value.trim();
  if (!text || quickBusy.value) return;
  quickBusy.value = true;
  quickMsg.value = '';
  try {
    const result = await sendChatMessage(text);
    showSay(result.reply);
  } catch (reason) {
    showSay(reason instanceof Error ? reason.message : '发送失败');
  } finally {
    quickBusy.value = false;
  }
}

interface RestCfg { sit?: boolean; night?: boolean; idle?: boolean; weather?: boolean }
let restCfg: RestCfg = {};
let sitSince = Date.now();
let nightSaidKey = '';

async function loadRest() {
  try {
    const r = await getJson<RestCfg & { ok: boolean }>('/api/settings/rest');
    if (r && r.ok) restCfg = r;
  } catch {
    // 休息配置读取失败静默
  }
}
function checkRest() {
  const now = new Date();
  const dayKey = `${now.getFullYear()}-${now.getMonth() + 1}-${now.getDate()}`;
  if (restCfg.night !== false && now.getHours() >= 23 && nightSaidKey !== dayKey) {
    nightSaidKey = dayKey;
    showSay('已经很晚了，早点休息哦，明天再战。');
  }
  if (restCfg.sit !== false && Date.now() - sitSince >= 50 * 60 * 1000) {
    sitSince = Date.now();
    showSay('坐久啦，起来走走、喝口水吧。');
  }
}

function petTap() {
  wakeGovernor();
  showPetLine(petLines);
  if (liveModel) {
    const acts = ['nod', 'tilt', 'selfieQuick'];
    try {
      liveModel.motion(acts[Math.floor(Math.random() * acts.length)]);
    } catch {
      // 动作失败不影响陪伴气泡。
    }
  }
}

function petHold() {
  wakeGovernor();
  showPetLine(petHoldLines);
  if (liveModel) {
    try {
      liveModel.motion('bubble');
    } catch {
      // 长按动作不可用时只保留气泡。
    }
  }
}

function onStagePointerDown(event: PointerEvent) {
  if (event.button !== 0) return;
  wakeGovernor();
  dragState.down = true;
  dragState.moved = false;
  dragState.holdFired = false;
  dragState.x = event.clientX;
  dragState.y = event.clientY;
  if (holdTimer) clearTimeout(holdTimer);
  holdTimer = setTimeout(() => {
    if (!dragState.down || dragState.moved) return;
    dragState.holdFired = true;
    petHold();
  }, 700);
  (event.currentTarget as HTMLElement | null)?.setPointerCapture?.(event.pointerId);
}

function onStagePointerMove(event: PointerEvent) {
  if (liveModel && petCanvas.value) {
    const rect = petCanvas.value.getBoundingClientRect();
    const nx = Math.max(-1, Math.min(1, (event.clientX - rect.left - rect.width / 2) / Math.max(1, rect.width / 2)));
    const ny = Math.max(-1, Math.min(1, (event.clientY - rect.top - rect.height / 2) / Math.max(1, rect.height / 2)));
    liveModel.focus(nx * rect.width * 0.45, ny * rect.height * 0.35);
    lastGaze = performance.now();
    if (sleeping) wakeGovernor();
  }
  if (!dragState.down || dragState.moved) return;
  if (Math.abs(event.clientX - dragState.x) + Math.abs(event.clientY - dragState.y) >= 6) {
    if (holdTimer) clearTimeout(holdTimer);
    dragState.down = false;
    dragState.moved = true;
    wakeGovernor();
    void getCurrentWindow().startDragging();
  }
}

function onStagePointerUp() {
  if (holdTimer) clearTimeout(holdTimer);
  const wasHold = dragState.holdFired;
  dragState.holdFired = false;
  if (!dragState.down) return;
  dragState.down = false;
  if (!dragState.moved && !wasHold) petTap();
}

function onStagePointerLeave() {
  if (liveModel) liveModel.focus(0, 0);
}

async function applyLayout() {
  if (layoutBusy.value) return;
  layoutBusy.value = true;
  try {
    await invoke('set_pet_layout', {
      scale: petScale.value,
      collapsed: collapsed.value,
    });
    localStorage.setItem('whalepet.petScale', String(petScale.value));
    localStorage.setItem('whalepet.petCollapsed', collapsed.value ? '1' : '0');
    await nextTick();
    fitLive2D();
    measureHitMask();
    fitLive2D();
    publishHitRects();
  } finally {
    layoutBusy.value = false;
  }
}

async function adjustScale(delta: number) {
  if (busy.value || layoutBusy.value) return;
  const next = Math.round((petScale.value + delta) * 100) / 100;
  petScale.value = Math.max(0.75, Math.min(1.5, next));
  await applyLayout();
}

async function onWheel(event: WheelEvent) {
  if (busy.value || layoutBusy.value) return;
  await adjustScale(event.deltaY < 0 ? 0.05 : -0.05);
}

async function toggleCollapsed() {
  if (busy.value || layoutBusy.value) return;
  collapsed.value = !collapsed.value;
  await applyLayout();
}

async function openPanel() {
  if (busy.value) return;
  busy.value = true;
  try {
    await invoke('toggle_compact_panel');
  } finally {
    busy.value = false;
  }
}

async function quitApp() {
  await invoke('quit_app');
}

onMounted(async () => {
  void applyLayout();
  void loadStatus();
  void initLive2D();
  tickClock();
  clockTimer = setInterval(tickClock, 20_000);
  void loadRest();
  restTimer = setInterval(() => {
    void loadRest();
    checkRest();
  }, 60_000);
  timer = setInterval(() => void loadStatus(), 10_000);
  hitTimer = setInterval(() => publishHitRects(), 1200);
  idleTimer = setInterval(idleAction, 16_000);
  startFpsGovernor();
  unlistenMotion = await listen<string>('play-motion', (event) => {
    if (!liveModel) return;
    wakeGovernor();
    try {
      liveModel.motion(event.payload);
    } catch {
      // 动作不可用时保持当前姿势。
    }
  });
  void loadWardrobe();
  unlistenWardrobe = await listen('wardrobe-updated', () => {
    void loadWardrobe();
  });
  autoDressTimer = setInterval(() => void loadWardrobe(), 10 * 60_000);
  unlistenSay = await listen<string>('pet-say', (event) => showSay(event.payload));
  unlistenScale = await listen<number>('pet-scale-step', (event) => {
    const delta = Number(event.payload) || 0;
    if (delta) void adjustScale(delta);
  });
});

onUnmounted(() => {
  if (unlistenMotion) unlistenMotion();
  if (unlistenWardrobe) unlistenWardrobe();
  if (autoDressTimer) clearInterval(autoDressTimer);
  if (unlistenSay) unlistenSay();
  if (unlistenScale) unlistenScale();
  if (timer) clearInterval(timer);
  if (clockTimer) clearInterval(clockTimer);
  if (restTimer) clearInterval(restTimer);
  if (hitTimer) clearInterval(hitTimer);
  if (idleTimer) clearInterval(idleTimer);
  if (fpsTimer) clearInterval(fpsTimer);
  if (bubbleTimer) clearTimeout(bubbleTimer);
  if (holdTimer) clearTimeout(holdTimer);
  if (pixiApp) {
    pixiApp.destroy(true);
    pixiApp = null;
  }
});
</script>

<template>
  <main class="pet-window" :class="{ collapsed }">
    <div
      class="pet-stage"
      @pointerdown="onStagePointerDown"
      @pointermove="onStagePointerMove"
      @pointerup="onStagePointerUp"
      @pointercancel="onStagePointerUp"
      @pointerleave="onStagePointerLeave"
      @wheel.prevent="onWheel"
      @dblclick="openPanel"
      @contextmenu.prevent="openPanel"
    >
      <div v-if="bubbleText" class="pet-bubble">
        <strong>{{ bubbleText }}</strong>
      </div>
      <div class="pet-model">
        <img
          v-if="!liveReady"
          class="pet-whale"
          src="/icon-whale.png"
          alt="糯米"
          draggable="false"
        />
        <canvas
          ref="petCanvas"
          class="pet-live2d"
          :class="{ ready: liveReady }"
          aria-label="糯米 Live2D 桌宠"
        ></canvas>
        <small v-if="liveError" class="pet-live-error">{{ liveError }}</small>
      </div>
    </div>

    <div v-if="!collapsed" class="pet-feet">
      <div class="pet-clock">{{ clockText }}</div>
      <form class="pet-say" @submit.prevent="quickSay">
        <input
          v-model="quickMsg"
          type="text"
          placeholder="和糯米说句话…"
          :disabled="quickBusy"
          aria-label="和小桌宠说话"
        />
      </form>
    </div>
  </main>
</template>
