<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, reactive, ref } from 'vue';
import { invoke } from '@tauri-apps/api/core';
import { appVersion, getJson, postJson } from '../../shared/api';
import { takeFeatureAnchor } from '../../shared/nav';
import { setSoundEnabled, soundEnabled } from '../study/api';

interface Msg { text: string; bad: boolean }

/* ---------- 模型与连接 ---------- */
const model = reactive({ base: '', model: '', keySet: false, defaultBase: '', defaultModel: '' });
const modelKeyInput = ref('');
const modelBusy = ref(false);
const modelMsg = ref<Msg>({ text: '', bad: false });
const modelLoaded = ref(false);

async function loadModel() {
  try {
    const d = await getJson<{
      ok: boolean; base?: string; model?: string; keySet?: boolean;
      defaultBase?: string; defaultModel?: string;
    }>('/api/settings/model');
    if (!d || !d.ok) return;
    model.base = d.base || '';
    model.model = d.model || '';
    model.keySet = !!d.keySet;
    model.defaultBase = d.defaultBase || '';
    model.defaultModel = d.defaultModel || '';
    modelLoaded.value = true;
  } catch {
    // 读取失败静默，页面仍可填写并保存
  }
}
async function saveModel() {
  if (modelBusy.value) return;
  modelBusy.value = true;
  const payload: Record<string, string> = { base: model.base.trim(), model: model.model.trim() };
  const key = modelKeyInput.value.trim();
  if (key) payload.key = key;
  try {
    const d = await postJson<{ ok: boolean; err?: string }>('/api/settings/model', payload);
    if (d && d.ok) {
      modelKeyInput.value = '';
      modelMsg.value = { text: key ? '已保存，API Key 已加密保存在本机' : '已保存', bad: false };
      await loadModel();
      window.dispatchEvent(new CustomEvent('whalepet:model-changed'));
    } else {
      modelMsg.value = { text: '保存失败：' + ((d && d.err) || '未知错误'), bad: true };
    }
  } catch (reason) {
    modelMsg.value = { text: '保存失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
  } finally {
    modelBusy.value = false;
  }
}
async function testModel() {
  if (modelBusy.value) return;
  modelBusy.value = true;
  modelMsg.value = { text: '正在连接模型服务…', bad: false };
  const payload: Record<string, string> = { base: model.base.trim() };
  const key = modelKeyInput.value.trim();
  if (key) payload.key = key;
  try {
    const d = await postJson<{ ok: boolean; err?: string }>('/api/settings/model/test', payload);
    modelMsg.value = d && d.ok
      ? { text: '连接正常，可以聊天了', bad: false }
      : { text: '连接失败：' + ((d && d.err) || '检查 Key / 地址'), bad: true };
  } catch (reason) {
    modelMsg.value = { text: '连接失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
  } finally {
    modelBusy.value = false;
  }
}
async function clearKey() {
  if (modelBusy.value) return;
  modelBusy.value = true;
  try {
    const d = await postJson<{ ok: boolean }>('/api/settings/model/clear', {});
    if (d && d.ok) {
      modelMsg.value = { text: '已清除密钥', bad: false };
      await loadModel();
      window.dispatchEvent(new CustomEvent('whalepet:model-changed'));
    }
  } catch {
    modelMsg.value = { text: '清除失败', bad: true };
  } finally {
    modelBusy.value = false;
  }
}

/* ---------- 陪伴节奏 ---------- */
const comp = reactive({ enabled: true, mode: 'normal', quietStart: '23:00', quietEnd: '07:00', greetMorning: true, greetNight: true });
const companionModes = [
  { id: 'quiet', label: '安静' },
  { id: 'normal', label: '普通' },
  { id: 'active', label: '主动' },
];
async function loadCompanion() {
  try {
    const d = await getJson<{
      ok: boolean; enabled?: boolean; mode?: string; quietStart?: string; quietEnd?: string;
      greetMorning?: boolean; greetNight?: boolean;
    }>('/api/settings/companion');
    if (!d || !d.ok) return;
    comp.enabled = d.enabled !== false;
    comp.mode = ['quiet', 'normal', 'active'].includes(String(d.mode)) ? String(d.mode) : 'normal';
    comp.quietStart = d.quietStart || '23:00';
    comp.quietEnd = d.quietEnd || '07:00';
    comp.greetMorning = d.greetMorning !== false;
    comp.greetNight = d.greetNight !== false;
  } catch {
    // 静默
  }
}
async function saveCompanion(patch: Record<string, unknown>) {
  try {
    await postJson('/api/settings/companion', patch);
    await loadCompanion();
  } catch {
    // 静默
  }
}
function setCompanionMode(mode: string) {
  comp.mode = mode;
  void saveCompanion({ mode });
}
function saveCompanionForm() {
  void saveCompanion({
    enabled: comp.enabled,
    quietStart: comp.quietStart,
    quietEnd: comp.quietEnd,
    greetMorning: comp.greetMorning,
    greetNight: comp.greetNight,
  });
}

/* ---------- 对话设置 ---------- */
const chatOpts = reactive({ think: false, autoCompress: true });
async function loadChatOpts() {
  try {
    const d = await getJson<{ ok: boolean; think?: boolean; autoCompress?: boolean }>('/api/settings/chatopts');
    if (!d || !d.ok) return;
    chatOpts.think = !!d.think;
    chatOpts.autoCompress = d.autoCompress !== false;
  } catch {
    // 静默
  }
}
async function saveChatOpts() {
  try {
    await postJson('/api/settings/chatopts', { think: chatOpts.think, autoCompress: chatOpts.autoCompress });
  } catch {
    // 静默
  }
}

/* ---------- 休息提醒 ---------- */
const rest = reactive({ sit: true, night: true, idle: true, weather: true });
const restMaster = ref(false);
function loadRestMaster() {
  restMaster.value = localStorage.getItem('whalepet.rest') === '1';
}
function saveRestMaster() {
  localStorage.setItem('whalepet.rest', restMaster.value ? '1' : '0');
}
async function loadRest() {
  try {
    const d = await getJson<{ ok: boolean; sit?: boolean; night?: boolean; idle?: boolean; weather?: boolean }>('/api/settings/rest');
    if (!d || !d.ok) return;
    rest.sit = d.sit !== false;
    rest.night = d.night !== false;
    rest.idle = d.idle !== false;
    rest.weather = d.weather !== false;
  } catch {
    // 静默
  }
}
async function saveRest() {
  try {
    await postJson('/api/settings/rest', {
      sit: rest.sit, night: rest.night, idle: rest.idle, weather: rest.weather,
    });
  } catch {
    // 静默
  }
}

/* ---------- 权限设置 ---------- */
const approval = reactive<{ mode: string; warning: string; catalog: Array<{ key: string; label: string; on: boolean }> }>({
  mode: 'safe', warning: '', catalog: [],
});
async function loadApproval() {
  try {
    const d = await getJson<{
      ok: boolean; mode?: string; warning?: string;
      catalog?: Array<{ key: string; label: string; on: boolean }>;
    }>('/api/settings/approval');
    if (!d || !d.ok) return;
    approval.mode = d.mode || 'safe';
    approval.warning = d.warning || '';
    approval.catalog = Array.isArray(d.catalog) ? d.catalog : [];
  } catch {
    // 静默
  }
}
async function setApprovalMode(mode: 'safe' | 'all') {
  if (mode === 'all') {
    if (!window.confirm('开启全部放行后，命令、文件写入/删除、对外发送等都不会再弹确认。确定？')) return;
    try {
      await postJson('/api/settings/approval', { action: 'mode', mode: 'all', confirm: true });
      await loadApproval();
    } catch {
      // 静默
    }
  } else {
    try {
      await postJson('/api/settings/approval', { action: 'mode', mode: 'safe' });
      await loadApproval();
    } catch {
      // 静默
    }
  }
}
async function toggleCatalog(item: { key: string; on: boolean }) {
  try {
    await postJson('/api/settings/approval', { action: item.on ? 'revoke' : 'grant', key: item.key });
    await loadApproval();
  } catch {
    // 静默
  }
}

/* ---------- 定时任务 ---------- */
const schedules = ref<Array<{ id?: string; title?: string; when?: string; enabled?: boolean }>>([]);
const schedLoaded = ref(false);
async function loadSchedules() {
  try {
    const d = await getJson<{ ok: boolean; items?: Array<{ id?: string; title?: string; when?: string; enabled?: boolean }> }>('/api/settings/schedules');
    schedules.value = (d && d.items) || [];
  } catch {
    schedules.value = [];
  } finally {
    schedLoaded.value = true;
  }
}

/* ---------- 文件与搜索 ---------- */
const files = reactive({ rootsText: '', searx: '', vault: '', autoApprove: false, deepseekSearch: true });
const filesMsg = ref<Msg>({ text: '', bad: false });
const filesBusy = ref(false);
async function loadFiles() {
  try {
    const d = await getJson<{
      ok: boolean;
      cfg?: { roots?: string[]; searx?: string; vault?: string; autoApprove?: boolean; deepseekSearch?: boolean };
    }>('/api/settings/files');
    const c = d && d.cfg;
    if (!c) return;
    files.rootsText = (c.roots || []).join('\n');
    files.searx = c.searx || '';
    files.vault = c.vault || '';
    files.autoApprove = !!c.autoApprove;
    files.deepseekSearch = c.deepseekSearch !== false;
  } catch {
    // 静默
  }
}
async function saveFiles() {
  if (filesBusy.value) return;
  filesBusy.value = true;
  const patch = {
    roots: files.rootsText.split('\n').map((s) => s.trim()).filter(Boolean),
    searx: files.searx.trim(),
    vault: files.vault.trim(),
    autoApprove: files.autoApprove,
    deepseekSearch: files.deepseekSearch,
  };
  try {
    const d = await postJson<{ ok: boolean; err?: string }>('/api/settings/files', { patch });
    filesMsg.value = d && d.ok
      ? { text: '已保存', bad: false }
      : { text: '保存失败：' + ((d && d.err) || '未知错误'), bad: true };
    await loadFiles();
  } catch (reason) {
    filesMsg.value = { text: '保存失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
  } finally {
    filesBusy.value = false;
  }
}
const fileQuery = ref('');
const fileResults = ref<Array<{ name?: string; path?: string; size?: number }>>([]);
const fileSearched = ref(false);
const fileSearching = ref(false);
async function searchFiles() {
  const q = fileQuery.value.trim();
  if (!q) {
    fileResults.value = [];
    fileSearched.value = false;
    return;
  }
  fileSearching.value = true;
  try {
    const d = await getJson<{ ok: boolean; items?: Array<{ name?: string; path?: string; size?: number }> }>(
      '/api/settings/files/search?q=' + encodeURIComponent(q),
    );
    fileResults.value = (d && d.items) || [];
  } catch {
    fileResults.value = [];
  } finally {
    fileSearching.value = false;
    fileSearched.value = true;
  }
}
function kb(n: unknown): string {
  const v = Number(n) || 0;
  return v > 1024 * 1024 ? (v / 1048576).toFixed(1) + ' MB' : Math.max(1, Math.round(v / 1024)) + ' KB';
}

/* ---------- 备份与诊断 ---------- */
const exportMsg = ref<Msg>({ text: '', bad: false });
const exportPath = ref('');
const exportBusy = ref('');
async function runExport(kind: 'export' | 'diagnostics') {
  if (exportBusy.value) return;
  exportBusy.value = kind;
  exportPath.value = '';
  exportMsg.value = {
    text: kind === 'export' ? '正在打包学习记录与对话手账…' : '正在生成脱敏诊断包…',
    bad: false,
  };
  try {
    const d = await postJson<{ ok: boolean; path?: string; err?: string }>('/api/settings/' + kind, {}, 120000);
    if (!d || !d.ok) {
      exportMsg.value = { text: '生成失败：' + ((d && d.err) || '未知错误'), bad: true };
      return;
    }
    exportPath.value = d.path || '';
    const name = String(d.path || '').split(/[\\/]/).pop();
    exportMsg.value = {
      text: (kind === 'export' ? '已导出：' : '已生成诊断包：') + name,
      bad: false,
    };
  } catch (reason) {
    exportMsg.value = { text: '生成失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
  } finally {
    exportBusy.value = '';
  }
}
async function revealExport() {
  if (!exportPath.value) return;
  try {
    await postJson('/api/settings/export/reveal', { path: exportPath.value });
  } catch {
    // 静默
  }
}

/* ---------- 应用更新 ---------- */
interface UpdateInfo {
  ok?: boolean; version?: string; currentVersion?: string; newer?: boolean; upToDate?: boolean;
  notes?: string; changelog?: string[]; size?: number; url?: string; kind?: string;
  signed?: boolean; src?: string; err?: string;
}
const version = ref('');
const manifestUrl = ref('');
const updateMsg = ref<Msg>({ text: '', bad: false });
const updateInfo = ref<UpdateInfo | null>(null);
const checking = ref(false);
const updating = ref(false);
function mb(n: unknown): string {
  return ((Number(n) || 0) / 1048576).toFixed(1);
}
async function loadUpdate() {
  try {
    const d = await getJson<{ ok: boolean; version?: string; manifest?: string }>('/api/settings/update');
    if (d && d.ok) {
      version.value = d.version || version.value;
      if (!manifestUrl.value) {
        manifestUrl.value = localStorage.getItem('whalepet.updateUrl') || d.manifest || '';
      }
    }
  } catch {
    // 静默
  }
  if (!version.value) {
    try {
      version.value = await appVersion();
    } catch {
      // 浏览器预览无 tauri
    }
  }
}
async function checkUpdate() {
  if (checking.value || updating.value) return;
  checking.value = true;
  updateInfo.value = null;
  updateMsg.value = { text: '正在读取更新清单…', bad: false };
  const url = manifestUrl.value.trim();
  if (url) localStorage.setItem('whalepet.updateUrl', url);
  try {
    const d = await postJson<UpdateInfo>('/api/settings/update/check', { url });
    if (!d || !d.ok) {
      updateMsg.value = { text: '检查失败：' + ((d && d.err) || '未知错误'), bad: true };
      return;
    }
    updateInfo.value = { ...d, changelog: Array.isArray(d.changelog) ? d.changelog : [] };
    if (d.newer) {
      updateMsg.value = {
        text: '发现新版本 v' + (d.version || '') + (d.size ? '（约 ' + mb(d.size) + ' MB）' : '')
          + (d.signed ? ' · 清单签名有效' : ''),
        bad: false,
      };
    } else {
      updateMsg.value = { text: '已是最新版本 v' + (d.version || version.value), bad: false };
    }
  } catch (reason) {
    updateMsg.value = { text: '检查失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
  } finally {
    checking.value = false;
  }
}
async function applyUpdate() {
  if (updating.value) return;
  const info = updateInfo.value;
  if (!info || !info.newer) {
    updateMsg.value = { text: '先点「检查更新」确认有新版本再升级', bad: false };
    return;
  }
  const url = manifestUrl.value.trim();
  if (url) localStorage.setItem('whalepet.updateUrl', url);
  if (!window.confirm(`下载 v${info.version} 并自动替换重启？课表、聊天与记忆不会丢。`)) return;
  updating.value = true;
  updateMsg.value = { text: '正在下载并校验更新包，完成后会自动退出并重启…', bad: false };
  try {
    const d = await invoke<{ ok: boolean; err?: string; version?: string }>('update_app', { url });
    if (!d || !d.ok) {
      updateMsg.value = { text: '更新失败：' + ((d && d.err) || '未知错误'), bad: true };
      updating.value = false;
    } else {
      updateMsg.value = { text: '校验通过，正在替换并重启…', bad: false };
    }
  } catch (reason) {
    updateMsg.value = { text: '更新失败：' + (reason instanceof Error ? reason.message : reason), bad: true };
    updating.value = false;
  }
}

/* ---------- 其他：提示音 / 开机自启 ---------- */
const soundOn = ref(true);
function loadSound() {
  soundOn.value = soundEnabled();
}
function saveSound() {
  setSoundEnabled(soundOn.value);
}
const autoStart = ref(false);
async function loadAutoStart() {
  try {
    autoStart.value = !!(await invoke<boolean>('get_autostart'));
  } catch {
    // 浏览器预览无 tauri
  }
}
async function saveAutoStart() {
  try {
    await invoke('set_autostart', { enabled: autoStart.value });
  } catch {
    autoStart.value = !autoStart.value;
  }
}

/* ---------- 刷新与定位 ---------- */
const loadingAll = ref(false);
async function reloadAll() {
  loadingAll.value = true;
  loadSound();
  try {
    await Promise.all([
      loadModel(), loadCompanion(), loadChatOpts(), loadRest(), loadApproval(),
      loadSchedules(), loadFiles(), loadUpdate(), loadAutoStart(),
    ]);
  } finally {
    loadingAll.value = false;
  }
}
async function focusAnchor(anchor: string) {
  if (!anchor) return;
  await nextTick();
  const target = document.querySelector(anchor === 'model' ? '.panel-model' : '.panel-update');
  if (target && typeof (target as HTMLElement).scrollIntoView === 'function') {
    (target as HTMLElement).scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}
function onNavEvent(event: Event) {
  const detail = (event as CustomEvent<{ id?: string; anchor?: string }>).detail;
  if (detail && detail.id === 'settings' && detail.anchor) void focusAnchor(detail.anchor);
}
function onModelChanged() {
  void loadModel();
}

onMounted(() => {
  loadRestMaster();
  void reloadAll();
  const anchor = takeFeatureAnchor('settings');
  if (anchor) void focusAnchor(anchor);
  window.addEventListener('whalepet:open-feature', onNavEvent);
  window.addEventListener('whalepet:model-changed', onModelChanged);
});
onUnmounted(() => {
  window.removeEventListener('whalepet:open-feature', onNavEvent);
  window.removeEventListener('whalepet:model-changed', onModelChanged);
});
</script>

<template>
  <article class="feature-page settings-page">
    <header class="study-head">
      <div>
        <p class="eyebrow">糯米设置</p>
        <h1>糯米的设置柜</h1>
        <p>模型与连接、陪伴节奏、权限、定时任务、文件搜索、备份与更新都在这里；学习平台只留手账自己的设置。</p>
      </div>
      <div class="study-actions">
        <button type="button" :disabled="loadingAll" @click="reloadAll">
          {{ loadingAll ? '读取中…' : '全部刷新' }}
        </button>
      </div>
    </header>

    <div class="settings-grid">
      <section class="panel is-wide panel-model" :class="{ 'st-need-key': modelLoaded && !model.keySet }">
        <div class="panel-title">
          <div>
            <h2>模型与连接</h2>
            <p>填好 API Key 后，聊天、主动陪伴和工具调用才会启动；Key 只加密保存在本机。</p>
          </div>
          <span v-if="modelLoaded && !model.keySet" class="st-need-badge">还没配 Key</span>
        </div>
        <div class="st-grid2">
          <div class="st-field">
            <label for="setBase">接口地址 <em>兼容 OpenAI 的服务</em></label>
            <input id="setBase" v-model="model.base" type="text" placeholder="https://api.deepseek.com" autocomplete="off" />
          </div>
          <div class="st-field">
            <label for="setModelName">模型</label>
            <input id="setModelName" v-model="model.model" type="text" placeholder="deepseek-chat" list="setModelList" autocomplete="off" />
            <datalist id="setModelList">
              <option value="deepseek-chat"></option>
              <option value="deepseek-reasoner"></option>
              <option value="deepseek-flash"></option>
            </datalist>
          </div>
        </div>
        <div class="st-field">
          <label for="setKey">API Key <em>{{ model.keySet ? '（已设置，留空不改）' : '（未设置）' }}</em></label>
          <input
            id="setKey"
            v-model="modelKeyInput"
            type="password"
            autocomplete="off"
            placeholder="sk-…"
          />
        </div>
        <div class="st-actions">
          <button type="button" class="st-btn pri" :disabled="modelBusy" @click="saveModel">
            {{ modelBusy ? '处理中…' : '保存' }}
          </button>
          <button type="button" class="st-btn" :disabled="modelBusy" @click="testModel">测一下</button>
          <button type="button" class="st-btn danger" :disabled="modelBusy || !model.keySet" @click="clearKey">清除密钥</button>
          <span class="st-foot-note" style="margin-left: auto">
            默认：{{ model.defaultModel || 'deepseek-chat' }} · {{ model.defaultBase || 'https://api.deepseek.com' }}
          </span>
        </div>
        <p class="st-msg" :class="{ bad: modelMsg.bad }" role="status">{{ modelMsg.text }}</p>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <h2>陪伴节奏</h2>
            <p>她多主动，以及什么时候安静下来。</p>
          </div>
        </div>
        <div class="st-checks" style="grid-template-columns: 1fr; margin-bottom: 10px">
          <label class="st-check">
            <input v-model="comp.enabled" type="checkbox" @change="saveCompanionForm" />
            <span>主动找我<em>关掉后不再主动发早安/晚安、关心和陪聊，只回你的话</em></span>
          </label>
        </div>
        <div class="st-seg" role="group" aria-label="陪伴模式">
          <button
            v-for="m in companionModes"
            :key="m.id"
            type="button"
            :class="{ on: comp.mode === m.id }"
            :aria-pressed="comp.mode === m.id"
            @click="setCompanionMode(m.id)"
          >{{ m.label }}</button>
        </div>
        <div class="st-field">
          <span class="st-label">免打扰时段</span>
          <div class="st-times">
            <input v-model="comp.quietStart" type="time" aria-label="免打扰开始" @change="saveCompanionForm" />
            <span>—</span>
            <input v-model="comp.quietEnd" type="time" aria-label="免打扰结束" @change="saveCompanionForm" />
          </div>
        </div>
        <div class="st-checks">
          <label class="st-check">
            <input v-model="comp.greetMorning" type="checkbox" @change="saveCompanionForm" />
            <span>上线发早安</span>
          </label>
          <label class="st-check">
            <input v-model="comp.greetNight" type="checkbox" @change="saveCompanionForm" />
            <span>睡前发晚安</span>
          </label>
        </div>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <h2>对话设置</h2>
            <p>聊天时的思考与上下文压缩。</p>
          </div>
        </div>
        <div class="st-checks" style="grid-template-columns: 1fr">
          <label class="st-check">
            <input v-model="chatOpts.think" type="checkbox" @change="saveChatOpts" />
            <span>思考模式<em>让模型先想再答（部分模型支持）</em></span>
          </label>
          <label class="st-check">
            <input v-model="chatOpts.autoCompress" type="checkbox" @change="saveChatOpts" />
            <span>自动压缩<em>把旧对话压成摘要后再答，省 token 也更稳</em></span>
          </label>
        </div>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <h2>休息提醒</h2>
            <p>久坐、熬夜和待机时的小提醒。</p>
          </div>
        </div>
        <div class="st-checks" style="grid-template-columns: 1fr">
          <label class="st-check">
            <input v-model="restMaster" type="checkbox" @change="saveRestMaster" />
            <span>休息提醒总开关<em>关掉后下面几项都不再提醒</em></span>
          </label>
          <label class="st-check">
            <input v-model="rest.sit" type="checkbox" @change="saveRest" />
            <span>久坐提醒<em>久坐一段时间提醒起来走走</em></span>
          </label>
          <label class="st-check">
            <input v-model="rest.night" type="checkbox" @change="saveRest" />
            <span>深夜催睡<em>23:00 之后提醒休息</em></span>
          </label>
          <label class="st-check">
            <input v-model="rest.idle" type="checkbox" @change="saveRest" />
            <span>待机表演<em>闲着时轮播小动作</em></span>
          </label>
          <label class="st-check">
            <input v-model="rest.weather" type="checkbox" @change="saveRest" />
            <span>显示天气<em>小蓝单时钟下方显示天气</em></span>
          </label>
        </div>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <h2>权限设置</h2>
            <p>哪些动作要请示、哪些记住后免确认。</p>
          </div>
        </div>
        <div class="st-seg" role="group" aria-label="审批模式">
          <button type="button" :class="{ on: approval.mode === 'safe' }" :aria-pressed="approval.mode === 'safe'" @click="setApprovalMode('safe')">安全确认</button>
          <button type="button" :class="{ on: approval.mode === 'all' }" :aria-pressed="approval.mode === 'all'" @click="setApprovalMode('all')">全部放行</button>
        </div>
        <p v-if="approval.mode === 'all' && approval.warning" class="st-warn">{{ approval.warning }}</p>
        <div class="st-catalog">
          <label v-for="item in approval.catalog" :key="item.key" class="st-cat-item">
            <span>{{ item.label }}</span>
            <input type="checkbox" :checked="item.on" :aria-label="item.label" @change="toggleCatalog(item)" />
          </label>
          <p v-if="!approval.catalog.length" class="st-empty">还没有可记住的审批项；聊天里点「允许」并记住后会出现在这里。</p>
        </div>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <h2>定时任务</h2>
            <p>每天/每周固定时间的提醒与自动动作。</p>
          </div>
        </div>
        <div class="st-list">
          <div v-for="(row, i) in schedules" :key="row.id || i" class="st-li">
            <span>
              <b>{{ row.title || '定时任务' }}</b>
              <small>{{ row.when || '' }}</small>
            </span>
            <small>{{ row.enabled ? '启用' : '停用' }}</small>
          </div>
        </div>
        <p v-if="schedLoaded && !schedules.length" class="st-empty">
          还没有定时任务。可以直接跟糯米说「每天晚上九点提醒我复盘」。
        </p>
      </section>

      <section class="panel is-wide">
        <div class="panel-title">
          <div>
            <h2>文件与搜索</h2>
            <p>允许糯米翻哪些目录、用哪个搜索服务，以及写笔记往哪儿放。</p>
          </div>
        </div>
        <div class="st-grid2">
          <div class="st-field">
            <label for="setRoots">允许搜索的目录 <em>每行一个</em></label>
            <textarea id="setRoots" v-model="files.rootsText" rows="3" placeholder="C:\Users\你\Documents"></textarea>
          </div>
          <div>
            <div class="st-field">
              <label for="setSearx">SearXNG 地址</label>
              <input id="setSearx" v-model="files.searx" type="text" placeholder="http://127.0.0.1:8080" autocomplete="off" />
            </div>
            <div class="st-field">
              <label for="setVault">笔记库路径 <em>写收件箱时用</em></label>
              <input id="setVault" v-model="files.vault" type="text" placeholder="写笔记时往这里放" autocomplete="off" />
            </div>
          </div>
        </div>
        <div class="st-checks">
          <label class="st-check">
            <input v-model="files.autoApprove" type="checkbox" />
            <span>写文件不用问<em>默认每次写入都会确认</em></span>
          </label>
          <label class="st-check">
            <input v-model="files.deepseekSearch" type="checkbox" />
            <span>优先 DeepSeek 搜索<em>失败时回退 SearXNG / Bing / DDG</em></span>
          </label>
        </div>
        <div class="st-actions">
          <button type="button" class="st-btn pri" :disabled="filesBusy" @click="saveFiles">{{ filesBusy ? '保存中…' : '保存' }}</button>
          <span class="st-msg" :class="{ bad: filesMsg.bad }" style="margin: 0" role="status">{{ filesMsg.text }}</span>
        </div>
        <div class="st-search">
          <input
            v-model="fileQuery"
            type="search"
            placeholder="搜文件名…"
            aria-label="搜文件名"
            @keyup.enter="searchFiles"
          />
          <button type="button" class="st-btn" :disabled="fileSearching" @click="searchFiles">{{ fileSearching ? '搜索中…' : '搜索' }}</button>
        </div>
        <div v-if="fileResults.length" class="st-list">
          <div v-for="(f, i) in fileResults" :key="f.path || i" class="st-li">
            <span>
              <b>{{ f.name || '文件' }}</b>
              <small>{{ f.path || '' }}</small>
            </span>
            <small>{{ kb(f.size) }}</small>
          </div>
        </div>
        <p v-else-if="fileSearched && !fileSearching" class="st-empty">没找到匹配的文件。</p>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <h2>备份与诊断</h2>
            <p>打包保存或反馈问题时生成脱敏诊断包。</p>
          </div>
        </div>
        <div class="st-actions">
          <button type="button" class="st-btn pri" :disabled="!!exportBusy" @click="runExport('export')">
            {{ exportBusy === 'export' ? '打包中…' : '全量导出' }}
          </button>
          <button type="button" class="st-btn" :disabled="!!exportBusy" @click="runExport('diagnostics')">
            {{ exportBusy === 'diagnostics' ? '生成中…' : '生成诊断包' }}
          </button>
          <button v-if="exportPath" type="button" class="st-btn ghost" @click="revealExport">打开所在文件夹</button>
        </div>
        <p class="st-msg" :class="{ bad: exportMsg.bad }" role="status">{{ exportMsg.text }}</p>
        <div class="st-tags">
          <span class="st-tag">学习计划</span>
          <span class="st-tag">待办</span>
          <span class="st-tag">打卡与习惯</span>
          <span class="st-tag">错题与疑惑</span>
          <span class="st-tag">课表</span>
          <span class="st-tag">对话手账</span>
        </div>
        <p class="st-foot-note" style="margin-top: 9px">导出包生成在本机，不会上传；含敏感字段已脱敏。</p>
      </section>

      <section class="panel">
        <div class="panel-title">
          <div>
            <h2>其他</h2>
            <p>开机自启和提示音。</p>
          </div>
        </div>
        <div class="st-checks" style="grid-template-columns: 1fr">
          <label class="st-check">
            <input v-model="autoStart" type="checkbox" @change="saveAutoStart" />
            <span>开机自启<em>登录 Windows 后自动在桌面叫出糯米</em></span>
          </label>
          <label class="st-check">
            <input v-model="soundOn" type="checkbox" @change="saveSound" />
            <span>提示音<em>专注开始/结束和提醒时播放提示音</em></span>
          </label>
        </div>
      </section>

      <section class="panel is-wide panel-update">
        <div class="panel-title">
          <div>
            <h2>应用更新</h2>
            <p>不重装、不丢数据；清单带发布签名，安装包校验 SHA-256 后静默升级并重启。</p>
          </div>
        </div>
        <div class="st-grid2">
          <div class="st-kv"><span>当前版本</span><b>v{{ version || '—' }}</b></div>
          <div class="st-kv">
            <span>{{ updateInfo ? (updateInfo.newer ? '可升级到' : '已是最新') : '最新版本' }}</span>
            <b>{{ updateInfo ? 'v' + (updateInfo.version || '—') : '—' }}</b>
          </div>
        </div>
        <div class="st-field">
          <label for="setUpdUrl">更新清单地址 <em>远程清单需带发布私钥签名；本地文件用于离线测试</em></label>
          <input id="setUpdUrl" v-model="manifestUrl" type="text" placeholder="tauri-latest.json 地址" autocomplete="off" />
        </div>
        <div class="st-actions">
          <button type="button" class="st-btn" :disabled="checking || updating" @click="checkUpdate">{{ checking ? '检查中…' : '检查更新' }}</button>
          <button type="button" class="st-btn pri" :disabled="updating || !updateInfo?.newer" @click="applyUpdate">
            {{ updating ? '更新中…' : '一键更新' }}
          </button>
          <span v-if="updateInfo?.signed" class="st-tag">清单签名有效</span>
        </div>
        <p class="st-msg" :class="{ bad: updateMsg.bad }" role="status">{{ updateMsg.text }}</p>
        <div v-if="updateInfo && updateInfo.newer" class="st-notes">
          <b>v{{ updateInfo.version }} 更新内容</b>
          <div v-if="updateInfo.notes">{{ updateInfo.notes }}</div>
          <ul v-if="(updateInfo.changelog || []).length">
            <li v-for="(line, i) in updateInfo.changelog" :key="i">{{ line }}</li>
          </ul>
          <p v-if="updateInfo.size" class="st-foot-note">
            安装包约 {{ mb(updateInfo.size) }} MB，下载完成后会自动校验并重启；课表、聊天与记忆不会丢。
          </p>
        </div>
      </section>
    </div>
  </article>
</template>
