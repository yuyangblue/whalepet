<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue';
import { fetchStudyOverview } from './api';
import StudyCalendarBlock from './StudyCalendarBlock.vue';
import StudyCheckinBlock from './StudyCheckinBlock.vue';
import StudyCourseBlock from './StudyCourseBlock.vue';
import StudyDueBlock from './StudyDueBlock.vue';
import StudyFocusBlock from './StudyFocusBlock.vue';
import StudyGoalBlock from './StudyGoalBlock.vue';
import StudyHistoryBlock from './StudyHistoryBlock.vue';
import StudyMistakeBlock from './StudyMistakeBlock.vue';
import StudyReviewBlock from './StudyReviewBlock.vue';
import StudySprintBlock from './StudySprintBlock.vue';
import StudyTodoBlock from './StudyTodoBlock.vue';
import type { StudyOverview, StudyReminder, StudyReminderType } from './types';

const overview = ref<StudyOverview | null>(null);
const loading = ref(true);
const refreshing = ref(false);
const error = ref('');
const todoBlock = ref<InstanceType<typeof StudyTodoBlock> | null>(null);
const focusBlock = ref<InstanceType<typeof StudyFocusBlock> | null>(null);
const checkinBlock = ref<InstanceType<typeof StudyCheckinBlock> | null>(null);
const reviewBlock = ref<InstanceType<typeof StudyReviewBlock> | null>(null);
const dueBlock = ref<InstanceType<typeof StudyDueBlock> | null>(null);
const courseBlock = ref<InstanceType<typeof StudyCourseBlock> | null>(null);
const goalBlock = ref<InstanceType<typeof StudyGoalBlock> | null>(null);
const mistakeBlock = ref<InstanceType<typeof StudyMistakeBlock> | null>(null);
const calendarBlock = ref<InstanceType<typeof StudyCalendarBlock> | null>(null);
const historyBlock = ref<InstanceType<typeof StudyHistoryBlock> | null>(null);
const sprintBlock = ref<InstanceType<typeof StudySprintBlock> | null>(null);
let timer: ReturnType<typeof setInterval> | undefined;

const typeLabels: Record<StudyReminderType, string> = {
  todo: '待办',
  review: '复习',
  checkin: '打卡',
  mistake: '错题',
  due: '截止',
  course: '课程',
  focus: '专注',
};

const cards = computed(() => {
  const summary = overview.value?.summary;
  if (!summary) return [];
  return [
    {
      label: '今日待办',
      value: summary.todoDue,
      hint: summary.todoOverdue ? `其中逾期 ${summary.todoOverdue}` : '今天需要处理',
      tone: summary.todoOverdue ? 'warn' : '',
    },
    {
      label: '待复习',
      value: summary.reviewDue,
      hint: summary.reviewOverdue ? `其中逾期 ${summary.reviewOverdue}` : '按计划复习',
      tone: summary.reviewOverdue ? 'warn' : '',
    },
    {
      label: '打卡',
      value: summary.checkinTotal ? `${summary.checkinDone}/${summary.checkinTotal}` : '—',
      hint: summary.checkinPending ? `还差 ${summary.checkinPending} 项` : '今天的已完成',
      tone: '',
    },
    {
      label: '错题到期',
      value: summary.mistakeDue,
      hint: summary.mistakeDue ? '今天该回看' : '暂时没有',
      tone: summary.mistakeDue ? 'warn' : '',
    },
    {
      label: '临近截止',
      value: summary.dueSoon,
      hint: summary.dueOverdue ? `已逾期 ${summary.dueOverdue}` : '未来 7 天',
      tone: summary.dueOverdue ? 'warn' : '',
    },
    {
      label: '今日课程',
      value: summary.coursesToday,
      hint: summary.focusRunning ? '专注进行中' : '按课表上课',
      tone: '',
    },
  ];
});

function reminderText(item: StudyReminder): string {
  return item.text || item.name || '待处理';
}

function reminderMeta(item: StudyReminder): string {
  if (item.overdue) return '已逾期';
  if (item.type === 'course') return [item.start, item.end].filter(Boolean).join('–');
  if (item.type === 'due' && typeof item.daysLeft === 'number') {
    return item.daysLeft === 0 ? '今天截止' : `${item.daysLeft} 天后截止`;
  }
  if (item.type === 'checkin' && item.streak) return `连续 ${item.streak} 天`;
  if (item.type === 'review' && item.stageTotal) {
    return `复习 ${item.stageDone ?? 0}/${item.stageTotal}`;
  }
  return [item.subject, item.chapter, item.date || item.when || item.at]
    .filter(Boolean)
    .join(' · ');
}

async function refresh(showLoader = false) {
  if (showLoader) loading.value = true;
  else refreshing.value = true;
  try {
    overview.value = await fetchStudyOverview();
    error.value = '';
    await Promise.all([
      todoBlock.value?.reload(),
      focusBlock.value?.reload(),
      checkinBlock.value?.reload(),
      reviewBlock.value?.reload(),
      dueBlock.value?.reload(),
      courseBlock.value?.reload(),
      goalBlock.value?.reload(),
      mistakeBlock.value?.reload(),
      calendarBlock.value?.reload(),
      historyBlock.value?.reload(),
      sprintBlock.value?.reload(),
    ]);
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : '读取学习数据失败';
  } finally {
    loading.value = false;
    refreshing.value = false;
  }
}

onMounted(async () => {
  await refresh(true);
  timer = setInterval(() => void refresh(), 60_000);
});

onUnmounted(() => {
  if (timer) clearInterval(timer);
});
</script>

<template>
  <article class="feature-page">
    <header class="study-head">
      <div>
        <p class="eyebrow">学习平台</p>
        <h1>学习总览</h1>
        <p>计划、打卡、错题和课表共用同一份数据；这里先读今天真正需要处理的事。</p>
      </div>
      <div class="study-actions">
        <span v-if="overview" class="study-stamp">{{ overview.date }} · {{ overview.hm }}</span>
        <button type="button" :disabled="loading || refreshing" @click="refresh(true)">
          {{ refreshing ? '更新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <p v-if="loading && !overview" class="muted">正在读取学习数据…</p>
    <section v-else-if="error && !overview" class="panel study-error">
      <h2>学习数据暂时没连上</h2>
      <p>{{ error }}</p>
      <button type="button" @click="refresh(true)">重试</button>
    </section>

    <template v-else-if="overview">
      <section class="study-summary" aria-label="学习概况">
        <article
          v-for="card in cards"
          :key="card.label"
          class="study-stat"
          :class="card.tone"
        >
          <span>{{ card.label }}</span>
          <strong>{{ card.value }}</strong>
          <small>{{ card.hint }}</small>
        </article>
      </section>

      <StudyTodoBlock ref="todoBlock" @refresh="refresh" />
      <StudyFocusBlock ref="focusBlock" @refresh="refresh" />

      <section class="panel reminder-panel">
        <div class="panel-title">
          <div>
            <h2>今日要处理</h2>
            <p>只列今天到期、逾期和正在进行的项目。</p>
          </div>
          <span class="reminder-count">{{ overview.reminders.length }} 项</span>
        </div>

        <p v-if="!overview.reminders.length" class="empty-state">
          今天暂时没有要追赶的事，可以按自己的节奏安排。
        </p>
        <ul v-else class="reminder-list">
          <li v-for="(item, index) in overview.reminders" :key="`${item.type}-${item.id || index}`">
            <span class="reminder-type" :class="item.type">{{ typeLabels[item.type] }}</span>
            <span class="reminder-text">{{ reminderText(item) }}</span>
            <small>{{ reminderMeta(item) }}</small>
          </li>
        </ul>
        <p v-if="error" class="inline-error">刷新失败，先显示上次数据：{{ error }}</p>
      </section>

      <StudyCheckinBlock ref="checkinBlock" @refresh="refresh" />
      <StudyReviewBlock ref="reviewBlock" @refresh="refresh" />
      <StudyDueBlock ref="dueBlock" />
      <StudyCourseBlock ref="courseBlock" />
      <StudyGoalBlock ref="goalBlock" @refresh="refresh" />
      <StudyMistakeBlock ref="mistakeBlock" @refresh="refresh" />
      <StudyCalendarBlock ref="calendarBlock" @refresh="refresh" />
      <StudySprintBlock ref="sprintBlock" @refresh="refresh" />
      <StudyHistoryBlock ref="historyBlock" @refresh="refresh" />
    </template>
  </article>
</template>
