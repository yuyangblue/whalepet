<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { fetchPluginList, setPluginConfig, setPluginSecret, togglePlugin } from './api';
import type { PluginConfigItem, PluginItem, PluginList } from './types';

const data = ref<PluginList | null>(null);
const loading = ref(true);
const error = ref('');
const filter = ref('all');
const busy = ref<Record<string, boolean>>({});
const drafts = ref<Record<string, Record<string, unknown>>>({});
const notice = ref('');
const noticeError = ref(false);

const kindLabels: Record<string, string> = {
  system: '系统',
  tool: '工具',
  im: '消息',
};

const filters = computed(() => {
  const items = (data.value?.items || []).filter((item) => item.id !== 'qq');
  return [
    { id: 'all', label: '全部', count: items.length },
    { id: 'system', label: '系统', count: items.filter((item) => item.kind === 'system').length },
    { id: 'tool', label: '工具', count: items.filter((item) => item.kind === 'tool').length },
    { id: 'im', label: '消息', count: items.filter((item) => item.kind === 'im').length },
  ];
});

const visibleItems = computed(() => {
  const items = (data.value?.items || []).filter((item) => item.id !== 'qq');
  return filter.value === 'all' ? items : items.filter((item) => item.kind === filter.value);
});

const offCount = computed(() => {
  const total = data.value?.total || 0;
  return Math.max(0, total - (data.value?.onCount || 0));
});

const invalidCount = computed(() =>
  (data.value?.items || []).filter((item) => !item.valid).length,
);

function statusText(item: PluginItem): string {
  if (!item.valid) return '清单异常';
  return item.on ? '已启用' : '已关闭';
}

function statusClass(item: PluginItem): string {
  if (!item.valid) return 'invalid';
  return item.on ? 'on' : 'off';
}

function valueText(entry: PluginConfigItem): string {
  if (entry.secret) return entry.hasValue ? '已设置' : '未设置';
  const value = entry.value;
  if (value === true) return '开';
  if (value === false) return '关';
  if (value === null || value === undefined || value === '') return '未设置';
  const text = String(value);
  return text.length > 42 ? `${text.slice(0, 42)}…` : text;
}

function isBoolType(entry: PluginConfigItem): boolean {
  return entry.type === 'bool' || entry.type === 'boolean';
}

function lastLogOf(item: PluginItem): string {
  const logs = item.recentLogs || [];
  return logs.length ? String(logs[logs.length - 1] || '') : '';
}
function isBadLog(text: string): boolean {
  return /异常|失败|错误|未完成|error|exception|traceback/i.test(text);
}

function editableConfig(item: PluginItem): PluginConfigItem[] {
  return item.config.filter((entry) => !entry.secret);
}

function rebuildDrafts() {
  const next: Record<string, Record<string, unknown>> = {};
  for (const item of data.value?.items || []) {
    const row: Record<string, unknown> = {};
    for (const entry of item.config) {
      if (entry.secret) {
        row[entry.key] = '';
        continue;
      }
      row[entry.key] = entry.value ?? (isBoolType(entry) ? false : '');
    }
    next[item.id] = row;
  }
  drafts.value = next;
}

function flash(message: string, failed = false) {
  notice.value = message;
  noticeError.value = failed;
  window.setTimeout(() => {
    if (notice.value === message) notice.value = '';
  }, 2600);
}

async function load(showLoader = true) {
  if (showLoader) loading.value = true;
  error.value = '';
  try {
    data.value = await fetchPluginList();
    rebuildDrafts();
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '读取插件状态失败';
  } finally {
    loading.value = false;
  }
}

async function toggle(item: PluginItem) {
  if (busy.value[item.id]) return;
  const next = !item.on;
  busy.value = { ...busy.value, [item.id]: true };
  try {
    data.value = await togglePlugin(item.id, next);
    rebuildDrafts();
    flash(`${item.name} 已${next ? '启用' : '关闭'}`);
  } catch (reason) {
    flash(`切换失败：${reason instanceof Error ? reason.message : reason}`, true);
  } finally {
    busy.value = { ...busy.value, [item.id]: false };
  }
}

async function saveConfig(item: PluginItem) {
  if (busy.value[item.id]) return;
  const row = drafts.value[item.id] || {};
  const patch: Record<string, unknown> = {};
  for (const entry of item.config) {
    if (entry.secret) continue;
    patch[entry.key] = row[entry.key];
  }
  busy.value = { ...busy.value, [item.id]: true };
  try {
    data.value = await setPluginConfig(item.id, patch);
    rebuildDrafts();
    flash(`${item.name} 配置已保存`);
  } catch (reason) {
    flash(`保存失败：${reason instanceof Error ? reason.message : reason}`, true);
  } finally {
    busy.value = { ...busy.value, [item.id]: false };
  }
}
async function saveSecret(item: PluginItem) {
  if (busy.value[item.id]) return;
  const row = drafts.value[item.id] || {};
  const secrets = item.config.filter((entry) => entry.secret);
  const toSave = secrets.filter((entry) => String(row[entry.key] ?? '').trim());
  if (!toSave.length) {
    flash('密钥留空，未修改');
    return;
  }
  busy.value = { ...busy.value, [item.id]: true };
  try {
    let list = data.value;
    for (const entry of toSave) {
      list = await setPluginSecret(item.id, entry.key, String(row[entry.key]).trim());
    }
    if (list) data.value = list;
    rebuildDrafts();
    flash(`${item.name} 密钥已保存`);
  } catch (reason) {
    flash(`保存密钥失败：${reason instanceof Error ? reason.message : reason}`, true);
  } finally {
    busy.value = { ...busy.value, [item.id]: false };
  }
}

onMounted(() => {
  void load(true);
});
</script>

<template>
  <article class="feature-page plugins-page">
    <header class="plugins-head">
      <div>
        <p class="eyebrow">插件系统</p>
        <h1>插件管理</h1>
        <p>开关、参数和密钥都在这一页改，写进本机 plugins.json 后即时生效；卡片上会显示运行状态与最近动态/出错原因。</p>
      </div>
      <div class="plugins-actions">
        <span v-if="data" class="plugins-stamp">已启用 {{ data.onCount }} / {{ data.total }}</span>
        <button type="button" :disabled="loading" @click="load(true)">
          {{ loading ? '读取中…' : '刷新' }}
        </button>
      </div>
    </header>

    <p class="readonly-note">本页可切换开关、编辑配置与密钥（密钥不回显明文、不外传）；本页不会执行插件代码，插件加载由运行时负责。</p>

    <p v-if="notice" class="plugin-notice" :class="{ failed: noticeError }">{{ notice }}</p>

    <p v-if="loading && !data" class="muted">正在读取插件状态…</p>
    <section v-else-if="error && !data" class="panel study-error">
      <h2>插件状态暂时没连上</h2>
      <p>{{ error }}</p>
      <button type="button" @click="load(true)">重试</button>
    </section>

    <template v-else-if="data">
      <section class="plugin-summary" aria-label="插件概况">
        <article class="plugin-stat">
          <span>插件总数</span><strong>{{ data.total }}</strong><small>已发现清单</small>
        </article>
        <article class="plugin-stat good">
          <span>已启用</span><strong>{{ data.onCount }}</strong><small>当前生效</small>
        </article>
        <article class="plugin-stat">
          <span>已关闭</span><strong>{{ offCount }}</strong><small>可以按需启用</small>
        </article>
        <article class="plugin-stat">
          <span>清单异常</span><strong>{{ invalidCount }}</strong><small>需要检查 manifest</small>
        </article>
      </section>

      <p v-if="data.settingsError" class="inline-error">
        插件配置读取异常：{{ data.settingsError }}
      </p>

      <section class="plugin-toolbar">
        <div class="plugin-filters">
          <button
            v-for="entry in filters"
            :key="entry.id"
            type="button"
            class="filter-chip"
            :class="{ active: filter === entry.id }"
            @click="filter = entry.id"
          >
            {{ entry.label }} {{ entry.count }}
          </button>
        </div>
        <span v-if="error" class="inline-error">刷新失败，先显示上次数据：{{ error }}</span>
      </section>

      <p v-if="!visibleItems.length" class="empty-state">这个分类下还没有插件。</p>
      <section v-else class="plugin-grid">
        <article v-for="item in visibleItems" :key="item.id" class="plugin-card">
          <header>
            <div>
              <h2>{{ item.name }}</h2>
              <span class="plugin-kind">{{ kindLabels[item.kind] || item.kind }} · v{{ item.version }}</span>
            </div>
            <div class="plugin-head-right">
              <span class="plugin-badge" :class="statusClass(item)">{{ statusText(item) }}</span>
              <button
                type="button"
                class="plugin-switch"
                :class="{ on: item.on }"
                :disabled="!item.valid || busy[item.id]"
                @click="toggle(item)"
              >
                {{ item.on ? '关闭' : '启用' }}
              </button>
            </div>
          </header>

          <p class="plugin-desc">{{ item.desc || '没有填写描述。' }}</p>
          <p v-if="!item.valid && item.error" class="plugin-error">{{ item.error }}</p>

          <div class="plugin-meta">
            <span v-for="permission in item.permissions" :key="permission" class="permission-tag">
              {{ permission }}
            </span>
            <span v-if="!item.permissions.length" class="permission-tag">无额外权限</span>
            <span v-if="item.on" class="permission-tag">
              {{ item.loaded ? '运行中' : '已启用·待加载' }}
            </span>
            <span v-for="port in item.ports || []" :key="port" class="permission-tag">端口 {{ port }}</span>
          </div>

          <p v-if="lastLogOf(item)" class="plugin-log" :class="{ bad: isBadLog(lastLogOf(item)) }">
            <span class="plugin-log-tag">{{ isBadLog(lastLogOf(item)) ? '最近出错' : '最近动态' }}</span>
            <span>{{ lastLogOf(item) }}</span>
          </p>

          <details v-if="item.config.length" class="plugin-config">
            <summary>
              配置 {{ item.config.length }} 项
              <template v-if="item.secretCount">· 密钥已设置 {{ item.secretSetCount }}/{{ item.secretCount }}</template>
            </summary>
            <dl>
              <template v-for="entry in item.config" :key="entry.key">
                <dt>{{ entry.label }}</dt>
                <dd v-if="entry.secret" class="secret">
                  <input
                    type="password"
                    class="plugin-input"
                    v-model="drafts[item.id][entry.key]"
                    :placeholder="entry.hasValue ? '已设置，留空不改' : '未设置，输入后保存密钥'"
                    autocomplete="off"
                  />
                  <span class="secret-mark">{{ entry.hasValue ? '已设置' : '未设置' }}</span>
                </dd>
                <dd v-else class="editable">
                  <input
                    v-if="isBoolType(entry)"
                    type="checkbox"
                    v-model="drafts[item.id][entry.key]"
                  />
                  <input
                    v-else
                    :type="entry.type === 'number' ? 'number' : 'text'"
                    class="plugin-input"
                    v-model="drafts[item.id][entry.key]"
                  />
                </dd>
              </template>
            </dl>
            <div v-if="editableConfig(item).length || item.secretCount" class="plugin-config-actions">
              <button
                v-if="editableConfig(item).length"
                type="button"
                class="plugin-save"
                :disabled="busy[item.id]"
                @click="saveConfig(item)"
              >
                {{ busy[item.id] ? '保存中…' : '保存配置' }}
              </button>
              <button
                v-if="item.secretCount"
                type="button"
                class="plugin-save"
                :disabled="busy[item.id]"
                @click="saveSecret(item)"
              >
                {{ busy[item.id] ? '保存中…' : '保存密钥' }}
              </button>
            </div>
          </details>
        </article>
      </section>
    </template>
  </article>
</template>
