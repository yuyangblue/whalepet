<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, ref } from 'vue';
import { takeFeatureAnchor } from '../../shared/nav';
import { useModelSettings } from './useModelSettings';
import { useCompanionSettings } from './useCompanionSettings';
import { useAccessSettings } from './useAccessSettings';
import { useUpdateSettings } from './useUpdateSettings';

const {
  model, modelKeyInput, modelBusy, modelMsg, modelLoaded,
  loadModel, saveModel, testModel, clearKey,
} = useModelSettings();
const {
  comp, companionModes, loadCompanion, setCompanionMode, saveCompanionForm,
  chatOpts, loadChatOpts, saveChatOpts,
  rest, restMaster, loadRestMaster, saveRestMaster, loadRest, saveRest,
} = useCompanionSettings();
const {
  approval, loadApproval, setApprovalMode, toggleCatalog,
  schedules, schedLoaded, loadSchedules,
  files, filesMsg, filesBusy, loadFiles, saveFiles,
  fileQuery, fileResults, fileSearched, fileSearching, searchFiles, kb,
  exportMsg, exportPath, exportBusy, runExport, revealExport,
} = useAccessSettings();
const {
  version, manifestUrl, updateMsg, updateInfo, checking, updating,
  loadUpdate, checkUpdate, applyUpdate, mb,
  soundOn, loadSound, saveSound, autoStart, loadAutoStart, saveAutoStart,
} = useUpdateSettings();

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
