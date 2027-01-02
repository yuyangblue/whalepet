<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue';
import { useChatSession } from './useChatSession';
import { useModelConfig } from './useModelConfig';
import { useStudyAside } from './useStudyAside';

const {
  messages, total, hasMore, loading, loadingMore, error, searchDraft, searchTerm, searchRows, searching,
  logRef, draft, draftEl, sending, sendError, streamingText, pendingImages, toolHint, approvals,
  applyNotice, editingId, editingText, editBusy, searchingNow, visibleMessages, groups,
  isPetRole, roleLabel, messageClass, timeLabel, autoGrow, onDraftKeydown,
  loadInitial, loadEarlier, runSearch, clearSearch, onPickImages, removeImage,
  applyApprove, denyApprove, startEdit, cancelEdit, saveEdit, send,
} = useChatSession();

const {
  modelName, modelOptions, modelKeySet, modelLoaded, needSetup, applyModel, openSettings,
  cfgOpen, cfgBase, cfgKey, cfgModel, cfgBusy, cfgMsg, cfgMsgBad, cfgPop, cfgBtn,
  toggleModelConfig, saveModelConfig, testModelConfig, clearModelKey,
  loadModel, bindModelEvents, unbindModelEvents,
} = useModelConfig();

const { todayLabel, nextClass, openTodoCount, asideTodoTop, loadAside, openStudy, openTimetable } = useStudyAside();

onMounted(() => {
  void loadInitial();
  void loadAside();
  void loadModel();
  bindModelEvents();
});
onUnmounted(() => {
  unbindModelEvents();
});
</script>

<template>
  <article class="feature-page chat-page">
    <div class="chat-main">
    <section class="chat-toolbar">
      <div class="chat-search">
        <svg class="chat-search-ico" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <circle cx="11" cy="11" r="6.5" />
          <path d="M20 20l-4.2-4.2" />
        </svg>
        <input
          v-model="searchDraft"
          type="search"
          placeholder="搜索聊天记录"
          aria-label="搜索聊天记录"
          @keyup.enter="runSearch"
        />
        <button type="button" :disabled="searching" @click="runSearch">
          {{ searching ? '搜索中…' : '搜索' }}
        </button>
        <button v-if="searchingNow" type="button" class="quiet" @click="clearSearch">
          退出搜索
        </button>
      </div>
      <span v-if="searchingNow" class="chat-search-note">
        “{{ searchTerm }}”找到 {{ searchRows.length }} 条
      </span>
      <span v-else class="chat-total">共 {{ total }} 条</span>
    </section>

    <p v-if="loading && !messages.length" class="muted">正在读取聊天历史…</p>
    <section v-else-if="error && !visibleMessages.length" class="panel study-error">
      <h2>聊天历史暂时没连上</h2>
      <p>{{ error }}</p>
      <button type="button" @click="loadInitial(true)">重试</button>
    </section>

    <section v-else class="panel chat-panel">
      <div class="nb-rings" aria-hidden="true"></div>
      <div class="nb-tabs" aria-hidden="true"><i></i><i></i><i></i></div>
      <span class="nb-star" aria-hidden="true">✦</span>
      <img class="nb-whale" src="/icon-whale.png" alt="" aria-hidden="true" />
      <div ref="logRef" class="chat-log">
        <button
          v-if="!searchingNow && hasMore"
          type="button"
          class="load-earlier"
          :disabled="loadingMore"
          @click="loadEarlier"
        >
          {{ loadingMore ? '读取中…' : '加载更早消息' }}
        </button>

        <p v-if="!visibleMessages.length" class="empty-state">
          {{ searchingNow ? '没有找到匹配的消息。' : '还没有聊天记录。' }}
        </p>

        <template v-for="group in groups" :key="group.day">
          <div class="chat-day"><span>{{ group.label }}</span></div>
          <article
            v-for="row in group.rows"
            :key="row.id"
            class="chat-msg"
            :class="messageClass(row.role)"
          >
            <img v-if="isPetRole(row.role)" class="chat-avatar" src="/icon-whale.png" alt="糯米" />
            <span v-else-if="row.role === 'user'" class="chat-avatar me" aria-hidden="true">我</span>
            <div class="chat-body">
              <div class="chat-meta">
                <span class="chat-role">{{ roleLabel(row.role) }}</span>
                <time>{{ timeLabel(row.at) }}</time>
                <button
                  v-if="row.role === 'user' && row.id && !row.id.startsWith('temp-') && editingId !== row.id"
                  type="button"
                  class="chat-edit-btn"
                  title="改这条，后面的对话会重来"
                  @click="startEdit(row)"
                >编辑</button>
              </div>
              <div class="chat-bubble">
                <form v-if="editingId === row.id" class="chat-edit-box" @submit.prevent="saveEdit(row)">
                  <textarea v-model="editingText" rows="2" maxlength="4000" aria-label="编辑消息"></textarea>
                  <div class="chat-edit-actions">
                    <button type="submit" :disabled="editBusy || !editingText.trim()">
                      {{ editBusy ? '重发中…' : '保存并重发' }}
                    </button>
                    <button type="button" class="quiet" :disabled="editBusy" @click="cancelEdit">取消</button>
                    <span class="chat-edit-note">将重开这条之后的对话</span>
                  </div>
                </form>
                <p v-else class="chat-text">{{ row.text }}</p>
                <div v-if="row.files?.length" class="chat-files">
                  <span v-for="file in row.files" :key="file.name">附件 · {{ file.name }}</span>
                </div>
                <div v-if="row.sticker" class="chat-extra">表情 · {{ row.sticker.name }}</div>
                <div v-if="row.hasImage" class="chat-extra">
                  图片{{ row.imageCaption ? ` · ${row.imageCaption}` : '' }}
                </div>
              </div>
            </div>
          </article>
        </template>

        <article
          v-if="needSetup && !searchingNow"
          class="chat-msg pet chat-setup-tip"
        >
          <img class="chat-avatar" src="/icon-whale.png" alt="糯米" />
          <div class="chat-body">
            <div class="chat-meta"><span class="chat-role">糯米</span><time>还没配置模型</time></div>
            <div class="chat-bubble">
              <p class="chat-text">
                我还连不上大模型呢～先点
                <button type="button" class="chat-setup-link" @click="openSettings">「去设置里填 API Key」</button>
                配好，我就能陪你聊天、记待办、查学习进度啦。
              </p>
            </div>
          </div>
        </article>

        <p v-if="sending && !streamingText" class="chat-thinking">
          <span class="chat-typing-dots" aria-hidden="true"><i></i><i></i><i></i></span>
          <span>{{ toolHint || '糯米在想…' }}</span>
        </p>
        <article v-if="streamingText" class="chat-msg pet streaming">
          <img class="chat-avatar" src="/icon-whale.png" alt="糯米" />
          <div class="chat-body">
            <div class="chat-meta"><span class="chat-role">糯米</span><time>正在输入…</time></div>
            <div class="chat-bubble">
              <p class="chat-text">{{ streamingText }}<span class="chat-caret" aria-hidden="true"></span></p>
            </div>
          </div>
        </article>
      </div>
      <p v-if="error" class="inline-error chat-inline-error">
        读取失败，先显示已有消息：{{ error }}
      </p>
    </section>

    <section v-if="approvals.length || applyNotice" class="chat-approve">
      <p v-if="applyNotice" class="chat-approve-notice">{{ applyNotice }}</p>
      <div v-for="(item, index) in approvals" :key="index" class="chat-approve-item">
        <span class="chat-approve-text">{{ item.summary || item.tool }}</span>
        <span class="chat-approve-actions">
          <button type="button" @click="applyApprove(item)">允许</button>
          <button type="button" class="deny" @click="denyApprove(index)">拒绝</button>
        </span>
      </div>
    </section>

    <section class="chat-composer">
      <div v-if="pendingImages.length" class="chat-pending-images">
        <span v-for="(src, index) in pendingImages" :key="index" class="chat-pending-thumb">
          <img :src="src" alt="待发送图片" />
          <button type="button" class="chat-pending-del" @click="removeImage(index)">×</button>
        </span>
      </div>
      <form @submit.prevent="send">
        <label class="chat-attach-btn" title="发送图片（可多选，最多 4 张）" aria-label="发送图片">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M4 8.5h3.2L8.8 6h6.4l1.6 2.5H20V19H4z" />
            <circle cx="12" cy="13.4" r="3.2" />
          </svg>
          <input type="file" accept="image/*" multiple hidden @change="onPickImages" />
        </label>
        <textarea
          ref="draftEl"
          v-model="draft"
          class="chat-input"
          rows="1"
          placeholder="和糯米说点什么…"
          title="Enter 发送，Shift+Enter 换行"
          :disabled="sending"
          aria-label="聊天输入"
          @input="autoGrow"
          @keydown="onDraftKeydown"
        ></textarea>
        <select v-model="modelName" class="chat-model" title="切换模型" aria-label="切换模型" @change="applyModel">
          <option v-for="m in modelOptions" :key="m" :value="m">{{ m }}</option>
        </select>
        <button
          ref="cfgBtn"
          type="button"
          class="chat-model-cfg"
          :class="{ on: cfgOpen }"
          title="配置模型（接口地址 / API Key / 模型）"
          aria-label="配置模型"
          aria-haspopup="dialog"
          :aria-expanded="cfgOpen"
          @click="toggleModelConfig"
        >⚙</button>
        <button type="submit" :disabled="sending || (!draft.trim() && !pendingImages.length)">
          <span>{{ sending ? '发送中' : '发送' }}</span>
        </button>
      </form>
      <div
        v-if="cfgOpen"
        ref="cfgPop"
        class="chat-model-pop"
        role="dialog"
        aria-label="模型配置"
        @keydown.enter.prevent="saveModelConfig"
        @keydown.esc.stop="cfgOpen = false"
      >
        <div class="chat-model-pop-head">
          <b>模型配置</b>
          <button type="button" class="chat-model-pop-x" aria-label="关闭模型配置" @click="cfgOpen = false">×</button>
        </div>
        <p v-if="!modelKeySet" class="chat-model-pop-hint">还没配置 API Key，填好保存就能开始聊天。</p>
        <label class="chat-model-field">
          接口地址
          <input v-model="cfgBase" type="text" placeholder="https://api.deepseek.com" autocomplete="off" />
        </label>
        <label class="chat-model-field">
          API Key
          <input
            v-model="cfgKey"
            type="password"
            autocomplete="off"
            :placeholder="modelKeySet ? '已设置，留空不改' : 'sk-…'"
          />
        </label>
        <label class="chat-model-field">
          模型
          <input v-model="cfgModel" type="text" list="chatModelList" placeholder="deepseek-chat" autocomplete="off" />
          <datalist id="chatModelList">
            <option v-for="m in modelOptions" :key="m" :value="m"></option>
          </datalist>
        </label>
        <div class="chat-model-pop-actions">
          <button type="button" class="pri" :disabled="cfgBusy" @click="saveModelConfig">
            {{ cfgBusy ? '处理中…' : '保存配置' }}
          </button>
          <button type="button" :disabled="cfgBusy" @click="testModelConfig">测一下</button>
          <button v-if="modelKeySet" type="button" class="danger" :disabled="cfgBusy" @click="clearModelKey">清除密钥</button>
        </div>
        <p v-if="cfgMsg" class="chat-model-pop-msg" :class="{ bad: cfgMsgBad }" role="status">{{ cfgMsg }}</p>
      </div>
      <p v-if="sendError" class="inline-error chat-send-error">{{ sendError }}</p>
    </section>
    </div>

    <aside class="chat-aside">
      <div class="aside-head">
        <span>今日安排</span>
        <small>{{ todayLabel }}</small>
      </div>

      <button type="button" class="aside-card aside-course" title="打开完整课表" @click="openTimetable">
        <template v-if="nextClass">
          <b>{{ nextClass.name }}</b>
          <span>下一节 · {{ nextClass.meta }}</span>
        </template>
        <template v-else>
          <b>没有课</b>
          <span>接下来 7 天</span>
        </template>
        <em class="aside-course-more">看课表</em>
      </button>

      <div class="aside-label">
        待办 <span v-if="openTodoCount > 0">{{ openTodoCount }}</span>
      </div>
      <div class="aside-todos">
        <button
          v-for="t in asideTodoTop"
          :key="t.id"
          type="button"
          class="aside-task"
          :class="{ due: t.overdue }"
          title="打开学习平台看待办"
          @click="openStudy"
        >
          <strong>{{ t.text }}</strong>
          <span>{{ t.when || (t.overdue ? '已逾期' : '待办') }}</span>
        </button>
        <p v-if="!asideTodoTop.length" class="aside-empty">暂时没有待办</p>
      </div>

      <button type="button" class="aside-all" @click="openStudy">打开学习平台</button>
    </aside>
  </article>
</template>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: row;
  gap: 16px;
  align-items: stretch;
}
.chat-main {
  flex: 1 1 auto;
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.chat-model {
  max-width: 150px;
  padding: 4px 10px;
  border: 1px solid var(--line, rgba(40, 106, 132, 0.22));
  border-radius: 999px;
  background: var(--paper-2, #fff);
  color: var(--ink-2, #2f5e70);
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease;
}
.chat-model:hover,
.chat-model:focus {
  outline: none;
  border-color: var(--deep, #6e8ad4);
  box-shadow: 0 0 0 3px rgba(110, 138, 212, .12);
}
.chat-aside {
  flex: 0 0 264px;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  border-radius: 18px;
  background: var(--paper-2, #fffaf0);
  border: 2px solid var(--paper, #f3e6cf);
  box-shadow: var(--shadow-paper, 0 8px 20px rgba(60, 40, 20, 0.12));
  color: var(--ink, #4a3f2f);
  font-size: 12.5px;
}
.aside-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  font-family: var(--font-display, inherit);
  font-size: 15px;
  color: var(--deep-2, #2c498b);
}
.aside-head small {
  font-size: 11px;
  font-weight: normal;
  color: var(--ink-3, #9a8667);
}
.aside-card {
  border-radius: 14px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: linear-gradient(135deg, var(--sky-soft, #eaf1ff), var(--paper-2, #fff));
  border: 1.5px solid var(--line-2, #dbe6f5);
  font: inherit;
  text-align: left;
  color: inherit;
}
button.aside-card {
  cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease;
}
button.aside-card:hover {
  border-color: var(--deep, #6e8ad4);
  box-shadow: 0 6px 14px -10px rgba(59, 94, 168, .5);
}
button.aside-card:focus-visible {
  outline: 2px solid rgba(110, 138, 212, .55);
  outline-offset: 1px;
}
.aside-course-more {
  align-self: flex-end;
  margin-top: 2px;
  font-style: normal;
  font-size: 10px;
  color: var(--deep, #5b78c7);
  white-space: nowrap;
}
.aside-card b {
  font-size: 14px;
  color: var(--deep-2, #2c498b);
}
.aside-card span {
  font-size: 11.5px;
  color: var(--ink-3, #8491b1);
}
.aside-label {
  font-size: 11px;
  letter-spacing: 1px;
  color: var(--ink-3, #9a8667);
}
.aside-todos {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.aside-task {
  text-align: left;
  border: 0;
  border-radius: 10px;
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 1px;
  cursor: pointer;
  background: var(--cream-soft, #fbf3e2);
  transition: background .15s ease, transform .15s ease, box-shadow .15s ease;
}
.aside-task:hover {
  background: var(--cream, #f6d98b);
  transform: translateY(-1px);
  box-shadow: 0 5px 12px -8px rgba(59, 94, 168, .45);
}
.aside-task strong {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink, #4a3f2f);
}
.aside-task span {
  font-size: 10.5px;
  color: var(--ink-3, #9a8667);
}
.aside-task.due {
  background: var(--coral-soft, #fde8ec);
}
.aside-task.due strong {
  color: #b65468;
}
.aside-empty {
  margin: 0;
  padding: 6px 2px;
  font-size: 11.5px;
  color: var(--ink-3, #9a8667);
}
.aside-all {
  margin-top: auto;
  border: 0;
  border-radius: 999px;
  padding: 8px;
  font-weight: 600;
  color: #fff;
  cursor: pointer;
  background: linear-gradient(135deg, #7a95d6, #3b5ea8);
  box-shadow: 0 7px 14px -9px rgba(59, 94, 168, .7);
  transition: transform .15s ease, filter .15s ease;
}
.aside-all:hover {
  filter: brightness(1.07);
  transform: translateY(-1px);
}
.chat-edit-btn {
  border: 0;
  background: transparent;
  color: var(--ink-3, #8491b1);
  font-size: 11px;
  cursor: pointer;
  padding: 0 4px;
}
.chat-edit-btn:hover {
  color: var(--deep-2, #2c498b);
  text-decoration: underline;
}
.chat-edit-box {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 4px;
}
.chat-edit-box textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 8px;
  padding: 7px 9px;
  font: inherit;
  resize: vertical;
  background: var(--paper-2, #fff);
  color: var(--ink, #4a3f2f);
}
.chat-edit-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.chat-edit-actions button {
  border: 1px solid var(--line-2, #dbe6f5);
  border-radius: 999px;
  padding: 4px 12px;
  font-size: 11.5px;
  cursor: pointer;
  background: linear-gradient(135deg, #6e8ad4, #3b5ea8);
  color: #fff;
}
.chat-edit-actions button.quiet {
  background: transparent;
  color: var(--ink-3, #8491b1);
}
.chat-edit-note {
  font-size: 11px;
  color: var(--ink-3, #9a8667);
}
@media (max-width: 820px) {
  .chat-page {
    flex-direction: column;
  }
  .chat-aside {
    order: -1;
    flex: none;
    max-height: 42vh;
  }
}
</style>
