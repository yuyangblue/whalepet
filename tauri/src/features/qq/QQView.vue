<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { invoke } from '@tauri-apps/api/core';
import { getJson, postJson } from '../../shared/api';
import { fetchPluginList, setPluginConfig, setPluginSecret, togglePlugin } from '../plugins/api';
import type { PluginConfigItem, PluginItem, PluginList } from '../plugins/types';

const data = ref<PluginList | null>(null);
const loading = ref(true);
const error = ref('');
const notice = ref('');
const busy = ref(false);
const drafts = ref<Record<string, unknown>>({});
const online = ref(false);
const login = ref<{ nickname?: string; uin?: number } | null>(null);
const connMsg = ref('');
const qzoneOk = ref(false);
const qzoneMsg = ref('');
const api = ref('http://127.0.0.1:3000');
const stickerWebui = ref('http://127.0.0.1:3080');
const llbotExe = ref('');
const llbotTarget = ref('');

const GROUP_ORDER: Array<{ name: string; keys: string[] }> = [
  { name: '连接 OneBot', keys: ['port', 'api', 'token', 'allow'] },
  { name: '群免打扰', keys: ['muteAllGroups', 'muteGroups', 'muteAtAllBypass'] },
  { name: '收发策略', keys: ['readOnly', 'hideSend', 'autoReply'] },
  { name: 'QQ 空间', keys: ['qzoneCookie', 'qzoneApi'] },
  { name: '表情包库（LLBot）', keys: ['autoSaveStickers', 'stickerWebui', 'llbotExe', 'stickerToken'] },
];

const qqItem = computed<PluginItem | null>(
  () => (data.value?.items || []).find((item) => item.id === 'qq') || null,
);
const on = computed(() => Boolean(qqItem.value?.on));
const statusText = computed(() =>
  online.value ? `已登录 · ${login.value?.nickname || 'QQ'}` : '未登录 / 未连接',
);

const groups = computed(() => {
  const item = qqItem.value;
  if (!item) return [];
  const buckets: Record<string, PluginConfigItem[]> = {};
  const known = new Set<string>();
  for (const group of GROUP_ORDER) {
    buckets[group.name] = [];
    group.keys.forEach((key) => known.add(key));
  }
  buckets['其它'] = [];
  for (const entry of item.config) {
    let placed = false;
    for (const group of GROUP_ORDER) {
      if (group.keys.includes(entry.key)) {
        buckets[group.name].push(entry);
        placed = true;
        break;
      }
    }
    if (!placed) buckets['其它'].push(entry);
  }
  const order = [...GROUP_ORDER.map((g) => g.name), '其它'];
  return order
    .filter((name) => buckets[name].length)
    .map((name) => ({ name, items: buckets[name] }));
});

function isBool(entry: PluginConfigItem): boolean {
  return entry.type === 'bool' || entry.type === 'boolean';
}
function flash(message: string) {
  notice.value = message;
  window.setTimeout(() => { if (notice.value === message) notice.value = ''; }, 3200);
}

function rebuildDrafts() {
  const row: Record<string, unknown> = {};
  for (const entry of qqItem.value?.config || []) {
    row[entry.key] = entry.secret ? '' : (entry.value ?? (isBool(entry) ? false : ''));
  }
  drafts.value = row;
}

async function loadStatus() {
  try {
    const r = await getJson<{
      ok: boolean; loggedIn: boolean; msg?: string; nickname?: string; uin?: number;
      qzoneOk?: boolean; qzoneMsg?: string;
    }>('/api/qq/status');
    online.value = Boolean(r && r.loggedIn);
    login.value = r && r.loggedIn ? { nickname: r.nickname, uin: r.uin } : null;
    connMsg.value = (r && r.msg) || '';
    qzoneOk.value = Boolean(r && r.qzoneOk);
    qzoneMsg.value = (r && r.qzoneMsg) || '';
  } catch {
    online.value = false;
    connMsg.value = '状态读取失败';
    qzoneOk.value = false;
    qzoneMsg.value = '';
  }
}
async function loadCfg() {
  try {
    const r = await getJson<{
      ok: boolean; api?: string; stickerWebui?: string; llbotExe?: string; llbotTarget?: string;
    }>('/api/qq/cfg');
    if (r && r.ok) {
      api.value = r.api || api.value;
      stickerWebui.value = r.stickerWebui || stickerWebui.value;
      llbotExe.value = r.llbotExe || '';
      llbotTarget.value = r.llbotTarget || '';
    }
  } catch { /* ignore */ }
}

async function load(showLoader = true) {
  if (showLoader) loading.value = true;
  error.value = '';
  try {
    data.value = await fetchPluginList();
    rebuildDrafts();
    await Promise.all([loadStatus(), loadCfg()]);
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '读取 QQ 状态失败';
  } finally {
    loading.value = false;
  }
}

async function checkStatus(showNotice = true) {
  await loadStatus();
  if (showNotice) flash(connMsg.value || (online.value ? '已登录' : '未登录'));
}

interface AutodetectResult {
  ok: boolean;
  llbotExe?: string;
  stickerWebui?: string;
  api?: string;
  port?: string | number;
  tokenFound?: boolean;
  running?: boolean;
  msg?: string;
  saved?: Record<string, unknown>;
}
async function autodetect() {
  if (busy.value) return;
  busy.value = true;
  try {
    const r = await postJson<AutodetectResult>('/api/qq/autodetect', { save: true });
    try {
      data.value = await fetchPluginList();
    } catch {
      // 保留当前配置列表
    }
    rebuildDrafts();
    await Promise.all([loadStatus(), loadCfg()]);
    if (r && r.llbotExe) {
      const savedKeys = Object.keys(r.saved || {});
      flash((r.msg || ('已检测到 LLBot：' + r.llbotExe))
        + (savedKeys.length ? '；已自动填入并保存配置' : ''));
    } else {
      flash((r && r.msg) || '没检测到 LLBot，请手动填写程序路径');
    }
  } catch (reason) {
    flash('自动检测失败：' + (reason instanceof Error ? reason.message : reason));
  } finally {
    busy.value = false;
  }
}
async function openLLBot() {
  if (busy.value) return;
  busy.value = true;
  try {
    const r = await postJson<{ ok: boolean; msg?: string; webui?: string }>('/api/qq/open', {});
    if (r && r.ok && r.webui) {
      try { await invoke('open_url', { url: r.webui }); } catch { /* 打不开则仅提示 */ }
    }
    flash((r && r.msg) || '已尝试打开 LLBot');
    try {
      data.value = await fetchPluginList();
    } catch {
      // 保留当前配置列表
    }
    rebuildDrafts();
    await Promise.all([loadStatus(), loadCfg()]);
  } catch (reason) {
    flash('打开失败：' + (reason instanceof Error ? reason.message : reason));
  } finally {
    busy.value = false;
  }
}
async function openStickers() {
  try {
    await invoke('open_url', { url: stickerWebui.value || 'http://127.0.0.1:3080' });
  } catch {
    flash('打开表情包库失败');
  }
}

async function toggleOn() {
  const item = qqItem.value;
  if (!item || busy.value) return;
  busy.value = true;
  try {
    data.value = await togglePlugin('qq', !item.on);
    rebuildDrafts();
    flash(`QQ 已${!item.on ? '启用' : '关闭'}`);
  } catch (reason) {
    flash('切换失败：' + (reason instanceof Error ? reason.message : reason));
  } finally {
    busy.value = false;
  }
}

async function saveCfg() {
  const item = qqItem.value;
  if (!item || busy.value) return;
  const patch: Record<string, unknown> = {};
  for (const entry of item.config) {
    if (entry.secret) continue;
    patch[entry.key] = drafts.value[entry.key];
  }
  busy.value = true;
  try {
    data.value = await setPluginConfig('qq', patch);
    rebuildDrafts();
    await loadCfg();
    flash('QQ 配置已保存');
  } catch (reason) {
    flash('保存失败：' + (reason instanceof Error ? reason.message : reason));
  } finally {
    busy.value = false;
  }
}
async function saveSec() {
  const item = qqItem.value;
  if (!item || busy.value) return;
  const secrets = item.config.filter((entry) => entry.secret);
  const toSave = secrets.filter((entry) => String(drafts.value[entry.key] ?? '').trim());
  if (!toSave.length) { flash('密钥留空，未修改'); return; }
  busy.value = true;
  try {
    let list = data.value;
    for (const entry of toSave) {
      list = await setPluginSecret('qq', entry.key, String(drafts.value[entry.key]).trim());
    }
    if (list) data.value = list;
    rebuildDrafts();
    flash('QQ 密钥已保存');
  } catch (reason) {
    flash('保存密钥失败：' + (reason instanceof Error ? reason.message : reason));
  } finally {
    busy.value = false;
  }
}

onMounted(() => load(true));
</script>

<template>
  <article class="feature-page qq-page">
    <header class="qq-head">
      <div>
        <p class="eyebrow">QQ 助手</p>
        <h1>QQ</h1>
        <p>连接本机 LLBot / NapCat 的 OneBot：收发消息、QQ 表情包库、空间动态，都在这里管。</p>
      </div>
      <div class="qq-head-actions">
        <span class="qq-status" :class="{ on: online }">{{ statusText }}</span>
        <button type="button" :disabled="loading" @click="load(true)">{{ loading ? '读取中…' : '刷新' }}</button>
      </div>
    </header>

    <p v-if="notice" class="qq-notice">{{ notice }}</p>

    <p v-if="loading && !data" class="muted">正在读取 QQ 配置…</p>
    <section v-else-if="error && !data" class="panel study-error">
      <h2>QQ 状态暂时没连上</h2>
      <p>{{ error }}</p>
      <button type="button" @click="load(true)">重试</button>
    </section>

    <template v-else>
      <section class="qq-hero">
        <div class="qq-conn">
          <b>{{ login?.nickname || '未登录' }}</b>
          <span v-if="login?.uin">UIN {{ login.uin }}</span>
          <span class="qq-api">OneBot · {{ api }}</span>
          <span class="qq-msg">{{ connMsg }}</span>
          <span v-if="qzoneMsg" class="qq-qzone" :class="{ on: qzoneOk }">{{ qzoneMsg }}</span>
          <span v-if="llbotExe" class="qq-llbot">
            打开 LLBot 时使用：{{ llbotExe }}<template v-if="llbotTarget && llbotTarget !== llbotExe"> → {{ llbotTarget }}</template>
          </span>
        </div>
        <div class="qq-btnrow">
          <button type="button" class="qq-primary" :disabled="busy" @click="openLLBot">打开 LLBot / 登录 QQ</button>
          <button type="button" :disabled="busy" @click="autodetect" title="自动查找本机 LLBot 路径、端口与表情包 WebUI 并保存">
            自动检测 LLBot 配置
          </button>
          <button type="button" :disabled="busy" @click="checkStatus()">检查登录状态</button>
          <button type="button" @click="openStickers">打开表情包库</button>
          <button type="button" class="qq-toggle" :class="{ on }" :disabled="busy || !qqItem" @click="toggleOn">
            {{ on ? 'QQ 插件已启用' : 'QQ 插件已关闭' }}
          </button>
        </div>
      </section>

      <section v-if="qqItem" class="qq-config">
        <div v-for="group in groups" :key="group.name" class="qq-group">
          <h2>{{ group.name }}</h2>
          <div class="qq-fields">
            <div
              v-for="entry in group.items"
              :key="entry.key"
              class="qq-field"
              :class="{ 'qq-field-check': isBool(entry) }"
            >
              <label>{{ entry.label }}</label>
              <input
                v-if="entry.secret"
                type="password"
                :value="drafts[entry.key]"
                :placeholder="entry.hasValue ? '已设置，留空不改' : '未设置，输入后保存密钥'"
                autocomplete="off"
                @input="drafts[entry.key] = ($event.target as HTMLInputElement).value"
              />
              <input
                v-else-if="isBool(entry)"
                type="checkbox"
                :checked="Boolean(drafts[entry.key])"
                @change="drafts[entry.key] = ($event.target as HTMLInputElement).checked"
              />
              <input
                v-else
                :type="entry.type === 'number' ? 'number' : 'text'"
                :value="drafts[entry.key]"
                @input="drafts[entry.key] = ($event.target as HTMLInputElement).value"
              />
              <small v-if="entry.hint">{{ entry.hint }}</small>
            </div>
          </div>
        </div>
        <div class="qq-save">
          <button type="button" class="qq-primary" :disabled="busy" @click="saveCfg">保存配置</button>
          <button type="button" :disabled="busy" @click="saveSec">保存密钥</button>
        </div>
      </section>
      <p v-else class="muted">没找到 QQ 插件清单（plugins 里没有 qq）。</p>
    </template>
  </article>
</template>

<style scoped>
.qq-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
}
.qq-head > div:first-child {
  flex: 1 1 auto;
  min-width: 0;
}
.qq-head-actions {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 10px;
  padding-top: 2px;
}
.qq-head-actions button {
  white-space: nowrap;
  padding: 8px 13px;
  border: 1px solid #d9c7a8;
  border-radius: 9px;
  background: #fff7e9;
  color: #8b6345;
  cursor: pointer;
  font-size: 12.5px;
}
.qq-head-actions button:disabled {
  opacity: .55;
  cursor: default;
}
.qq-status {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  background: rgba(180, 90, 90, 0.12);
  color: #a85a5a;
  white-space: nowrap;
}
.qq-status.on {
  background: rgba(80, 170, 120, 0.15);
  color: #2f8a5e;
}
.qq-notice {
  margin: 8px 0;
  padding: 7px 12px;
  border-radius: 10px;
  background: rgba(110, 138, 212, 0.14);
  color: #3b5e8c;
  font-size: 12.5px;
}
.qq-hero {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px 18px;
  border-radius: 16px;
  background: var(--paper-2, #fffaf0);
  border: 2px solid var(--paper, #f3e6cf);
  margin: 12px 0;
}
.qq-conn {
  display: flex;
  align-items: baseline;
  gap: 12px;
  flex-wrap: wrap;
}
.qq-conn b {
  font-size: 20px;
  color: var(--deep-2, #2c498b);
}
.qq-conn span {
  font-size: 12px;
  color: #7a88a6;
}
.qq-conn .qq-qzone {
  padding: 2px 9px;
  border-radius: 999px;
  background: rgba(180, 90, 90, 0.12);
  color: #a85a5a;
}
.qq-conn .qq-qzone.on {
  background: rgba(80, 170, 120, 0.15);
  color: #2f8a5e;
}
.qq-conn .qq-llbot {
  flex: 1 1 100%;
  color: #9a8667;
  word-break: break-all;
}
.qq-btnrow {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.qq-btnrow button,
.qq-save button {
  border: 1px solid rgba(59, 94, 168, 0.25);
  background: #fff;
  color: #3c4e75;
  border-radius: 999px;
  padding: 7px 16px;
  font: inherit;
  font-size: 12.5px;
  cursor: pointer;
}
.qq-btnrow button.qq-primary,
.qq-save button.qq-primary {
  background: linear-gradient(135deg, #6e8ad4, #3b5ea8);
  color: #fff;
  border-color: transparent;
}
.qq-btnrow button:disabled,
.qq-save button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.qq-toggle.on {
  background: rgba(80, 170, 120, 0.16);
  color: #2f8a5e;
  border-color: rgba(80, 170, 120, 0.4);
}
.qq-config {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.qq-group {
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.66);
  border: 1.5px solid rgba(210, 190, 160, 0.55);
}
.qq-group h2 {
  margin: 0 0 10px;
  font-size: 14px;
  color: var(--deep-2, #2c498b);
}
.qq-fields {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 12px 18px;
}
.qq-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.qq-field label {
  font-size: 12px;
  color: #4a5a7a;
}
.qq-field input[type='text'],
.qq-field input[type='number'],
.qq-field input[type='password'] {
  border: 1px solid rgba(40, 106, 132, 0.22);
  border-radius: 8px;
  padding: 6px 10px;
  font: inherit;
  font-size: 12px;
  width: 100%;
  box-sizing: border-box;
}
.qq-field small {
  font-size: 10.5px;
  color: #9a8667;
  line-height: 1.4;
}
.qq-field-check {
  display: grid;
  grid-template-columns: 18px minmax(0, 1fr);
  align-items: center;
  gap: 4px 8px;
}
.qq-field-check label {
  order: 2;
}
.qq-field-check input[type='checkbox'] {
  order: 1;
  width: 16px;
  height: 16px;
  margin: 0;
  accent-color: #3b5ea8;
}
.qq-field-check small {
  order: 3;
  grid-column: 1 / -1;
}
.qq-save {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
}
</style>
