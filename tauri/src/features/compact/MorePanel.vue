<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue';
import { invoke } from '@tauri-apps/api/core';
import { fetchStudyState } from '../study/api';
import { appVersion } from '../../shared/api';
import CourseMini from './CourseMini.vue';
import DueMini from './DueMini.vue';

interface NextClassInfo {
  name: string;
  time: string;
  place: string;
  hint: string;
  state: 'ongoing' | 'soon' | 'done' | 'none';
}
const nextClass = ref<NextClassInfo | null>(null);
let nextTimer: ReturnType<typeof setInterval> | undefined;

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}
function hmToMin(hm: string): number {
  const parts = String(hm || '').split(':').map(Number);
  return (parts[0] || 0) * 60 + (parts[1] || 0);
}
async function loadNextClass() {
  try {
    const res = await fetchStudyState();
    const state = ((res.state || {}) as Record<string, unknown>);
    const courses = Array.isArray(state.courses)
      ? (state.courses as Array<Record<string, unknown>>)
      : [];
    const week1 = String(state.week1 ?? '');
    const now = new Date();
    const nowMin = now.getHours() * 60 + now.getMinutes();
    const todayDow = ((now.getDay() + 6) % 7) + 1;
    const todayStr = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
    const activeToday = (c: Record<string, unknown>): boolean => {
      if (c.onlyDate) return String(c.onlyDate).slice(0, 10) === todayStr;
      if (Number(c.day) !== todayDow) return false;
      const ws = Array.isArray(c.weeks)
        ? (c.weeks as unknown[]).map(Number).filter((x) => x >= 1)
        : [];
      if (!ws.length) return true;
      if (!week1) return true;
      const a = new Date(`${week1.slice(0, 10)}T00:00:00`);
      if (isNaN(a.getTime())) return true;
      const wk = Math.floor((new Date(`${todayStr}T00:00:00`).getTime() - a.getTime()) / 86400000 / 7) + 1;
      return ws.indexOf(wk) >= 0;
    };
    const todays = courses
      .filter((c) => !c.tba && c.start && activeToday(c))
      .sort((a, b) => String(a.start ?? '').localeCompare(String(b.start ?? '')));
    let pick: { course: Record<string, unknown>; ongoing: boolean } | null = null;
    for (const c of todays) {
      const start = hmToMin(String(c.start));
      const end = c.end ? hmToMin(String(c.end)) : start + 45;
      if (nowMin < end) {
        pick = { course: c, ongoing: nowMin >= start };
        break;
      }
    }
    if (!pick) {
      nextClass.value = {
        name: '',
        time: '',
        place: '',
        hint: todays.length ? '今天的课已经上完啦' : '今天没有课，好好休息',
        state: todays.length ? 'done' : 'none',
      };
      return;
    }
    const c = pick.course;
    const startStr = String(c.start ?? '');
    const endStr = String(c.end ?? '');
    const start = hmToMin(startStr);
    let hint = '';
    if (pick.ongoing) {
      hint = '正在上课';
    } else {
      const diff = Math.max(0, start - nowMin);
      hint = diff >= 60 ? `还有 ${Math.floor(diff / 60)} 小时 ${diff % 60} 分` : `还有 ${diff} 分钟`;
    }
    nextClass.value = {
      name: String(c.name ?? ''),
      time: startStr + (endStr ? '–' + endStr : ''),
      place: String(c.place ?? ''),
      hint,
      state: pick.ongoing ? 'ongoing' : 'soon',
    };
  } catch {
    nextClass.value = null;
  }
}

const sub = ref('');
const tip = ref('');
const restOn = ref(localStorage.getItem('whalepet.rest') === '1');

interface Week {
  focus: number;
  rounds: number;
  todoDone: number;
  todoOpen: number;
  ckDone: number;
  ckTotal: number;
  plans: number;
}
const week = ref<Week>({ focus: 0, rounds: 0, todoDone: 0, todoOpen: 0, ckDone: 0, ckTotal: 0, plans: 0 });

interface Note { text: string; at: string; }
const notes = ref<Note[]>([]);
const noteInput = ref('');

function flash(m: string) {
  tip.value = m;
  window.setTimeout(() => { if (tip.value === m) tip.value = ''; }, 2200);
}

function openSub(s: string) {
  sub.value = s;
  if (s === 'weekly') void loadWeek();
  if (s === 'note') loadNotes();
}
function back() {
  sub.value = '';
}

async function go(cmd: string, args?: Record<string, unknown>) {
  try {
    await invoke(cmd, args);
    await invoke('hide_compact_panel');
  } catch {
    flash('打开失败');
  }
}

// 「设置」在小蓝单更多里统一跳到学习平台的「设置」页
async function openSettings() {
  try {
    await invoke('open_study_settings');
    await invoke('hide_compact_panel');
  } catch {
    // 旧内核没有该命令时退回打开学习平台首页
    await go('open_study');
  }
}

// 点「今天的下一节课」卡片：打开学习平台的完整课表（课表与目标页）
async function openTimetable() {
  try {
    await invoke('open_study_view', { view: 'plan' });
  } catch {
    try {
      await invoke('open_study');
    } catch {
      flash('打开完整课表失败');
      return;
    }
  }
  try {
    await invoke('hide_compact_panel');
  } catch {
    // 面板已隐藏则忽略
  }
}

async function loadWeek() {
  try {
    const state = ((await fetchStudyState()).state || {}) as Record<string, unknown>;
    const wr = Array.isArray(state.weekRounds) ? (state.weekRounds as Array<Record<string, unknown>>) : [];
    const todos = Array.isArray(state.todos) ? (state.todos as Array<Record<string, unknown>>) : [];
    const cks = Array.isArray(state.checkinTasks) ? (state.checkinTasks as Array<Record<string, unknown>>) : [];
    const rp = state.reviewPlans as Record<string, unknown> | undefined;
    const items = rp && Array.isArray(rp.items) ? (rp.items as unknown[]) : Array.isArray(rp) ? (rp as unknown[]) : [];
    week.value = {
      focus: wr.reduce((s, r) => s + Number(r.min || 0), 0),
      rounds: wr.length,
      todoDone: todos.filter((t) => t.done).length,
      todoOpen: todos.filter((t) => !t.done).length,
      ckDone: cks.filter((c) => c.done).length,
      ckTotal: cks.length,
      plans: items.length,
    };
  } catch {
    flash('读取周报失败');
  }
}

function loadNotes() {
  try {
    const raw = JSON.parse(localStorage.getItem('whalepet.notes') || '[]');
    notes.value = Array.isArray(raw) ? raw : [];
  } catch {
    notes.value = [];
  }
}
function saveNotes() {
  localStorage.setItem('whalepet.notes', JSON.stringify(notes.value.slice(0, 200)));
}
function addNote() {
  const t = noteInput.value.trim();
  if (!t) return;
  const at = new Date();
  const p = (n: number) => String(n).padStart(2, '0');
  notes.value.unshift({ text: t, at: `${at.getMonth() + 1}-${p(at.getDate())} ${p(at.getHours())}:${p(at.getMinutes())}` });
  noteInput.value = '';
  saveNotes();
}
function delNote(i: number) {
  notes.value.splice(i, 1);
  saveNotes();
}

function toggleRest() {
  restOn.value = !restOn.value;
  localStorage.setItem('whalepet.rest', restOn.value ? '1' : '0');
  flash(restOn.value ? '休息提醒：开' : '休息提醒：关');
}
const appVer = ref('0.2.0');
async function openUpdate() {
  try {
    await invoke('open_main_feature', { feature: 'settings', anchor: 'update' });
    await invoke('hide_compact_panel');
  } catch {
    flash('打开设置失败');
  }
}

onMounted(() => {
  void loadNextClass();
  nextTimer = setInterval(() => void loadNextClass(), 30000);
  appVersion().then((v) => { if (v) appVer.value = v; }).catch(() => {});
});
onUnmounted(() => {
  if (nextTimer) clearInterval(nextTimer);
});
</script>

<template>
  <div class="morepage">
    <template v-if="!sub">
      <button type="button" v-if="nextClass" class="next-class" :class="nextClass.state" title="打开完整课表" @click="openTimetable">
        <div class="nc-top">
          <span class="nc-label">今天的下一节课</span>
          <span v-if="nextClass.name" class="nc-hint" :class="{ live: nextClass.state === 'ongoing' }">{{ nextClass.hint }}</span>
        </div>
        <template v-if="nextClass.name">
          <b class="nc-name">{{ nextClass.name }}</b>
          <div class="nc-meta">
            <span>🕒 {{ nextClass.time }}</span>
            <span v-if="nextClass.place">📍 {{ nextClass.place }}</span>
            <span v-else class="nc-noplace">地点未填</span>
            <span class="nc-more">完整课表 ›</span>
          </div>
        </template>
        <p v-else class="nc-empty"><span>{{ nextClass.hint }}</span><span class="nc-more">完整课表 ›</span></p>
      </button>
      <div class="more-cards">
        <button type="button" class="more-card c-course" @click="openSub('course')">
          <b>课表</b><small>按周查看</small>
        </button>
        <button type="button" class="more-card c-due" @click="openSub('due')">
          <b>倒数日</b><small>Days</small>
        </button>
        <button type="button" class="more-card c-week" @click="openSub('weekly')">
          <b>周报</b><small>本周概览</small>
        </button>
      </div>
      <div class="more-list">
        <button type="button" @click="openSettings"><s class="dot d1"></s><span>设置</span><em>学习平台 ›</em></button>
        <button type="button" @click="openSub('note')"><s class="dot d2"></s><span>随手记</span><em>写一条</em></button>
        <button type="button" @click="go('open_study')"><s class="dot d1"></s><span>记忆与目标</span><em>学习平台 ›</em></button>
        <button type="button" @click="go('open_study')"><s class="dot d1"></s><span>学习平台</span><em>打开</em></button>
        <button type="button" @click="toggleRest"><s class="dot d2"></s><span>休息提醒</span><em>{{ restOn ? '开' : '关' }}</em></button>
        <button type="button" @click="openUpdate"><s class="dot d1"></s><span>更新</span><em>{{ appVer }}</em></button>
      </div>
    </template>

    <template v-else>
      <div class="more-head">
        <button type="button" class="more-back" @click="back">‹ 返回</button>
        <b>{{ sub === 'course' ? '课表' : sub === 'due' ? '倒数日' : sub === 'weekly' ? '本周周报' : '随手记' }}</b>
      </div>
      <div class="more-body">
        <CourseMini v-if="sub === 'course'" />
        <DueMini v-else-if="sub === 'due'" />
        <div v-else-if="sub === 'weekly'" class="week-panel">
          <div class="week-grid">
            <div><b>{{ week.focus }}</b><span>本周专注(分)</span></div>
            <div><b>{{ week.rounds }}</b><span>专注轮次</span></div>
            <div><b>{{ week.todoDone }}/{{ week.todoDone + week.todoOpen }}</b><span>待办完成</span></div>
            <div><b>{{ week.ckTotal ? week.ckDone + '/' + week.ckTotal : '—' }}</b><span>今日打卡</span></div>
            <div><b>{{ week.plans }}</b><span>学习计划</span></div>
          </div>
          <p class="week-tip">数据来自学习平台本周记录；更详细的周报、导出与备份在学习平台「小计划/周报」。</p>
          <button type="button" class="week-open" @click="go('open_study')">打开学习平台</button>
        </div>
        <div v-else-if="sub === 'note'" class="note-panel">
          <div class="note-editor">
            <input v-model="noteInput" maxlength="140" placeholder="今天有什么想记的…" @keyup.enter="addNote" />
            <button type="button" @click="addNote">＋</button>
          </div>
          <ul v-if="notes.length" class="note-list">
            <li v-for="(n, i) in notes" :key="i">
              <span>{{ n.text }}<small>{{ n.at }}</small></span>
              <button type="button" @click="delNote(i)">×</button>
            </li>
          </ul>
          <p v-else class="empty">还没有随手记，记一条吧。</p>
        </div>
      </div>
    </template>
    <p v-if="tip" class="more-tip">{{ tip }}</p>
  </div>
</template>

<style scoped>
.morepage { display: flex; flex-direction: column; height: 100%; min-height: 0; position: relative; }
.next-class {
  display: flex; flex-direction: column; gap: 3px; flex: none; width: 100%;
  margin-bottom: 8px; padding: 9px 11px; border-radius: 13px;
  border: 1.5px solid rgba(110, 138, 212, .22);
  background: linear-gradient(135deg, #eaf3ff 0%, #f7fbff 55%, #fffdf7 100%);
  box-shadow: 0 5px 14px -10px rgba(59, 94, 168, .45);
  font: inherit; text-align: left; color: inherit; cursor: pointer;
  transition: border-color .15s ease, box-shadow .15s ease, transform .1s ease;
}
.next-class:hover { border-color: rgba(110, 138, 212, .5); box-shadow: 0 8px 18px -10px rgba(59, 94, 168, .55); }
.next-class:active { transform: scale(.992); }
.next-class:focus-visible { outline: 2px solid rgba(110, 138, 212, .6); outline-offset: 1px; }
.next-class.ongoing { border-color: rgba(229, 138, 156, .42); background: linear-gradient(135deg, #fff0f3 0%, #fdf7ff 60%, #fff); }
.next-class.done, .next-class.none { background: linear-gradient(135deg, #f3f6fa, #fbfcfe); border-color: rgba(40, 106, 132, .12); }
.nc-top { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.nc-label { font-size: 10px; letter-spacing: .5px; color: #7a88a6; }
.nc-hint { font-size: 10px; color: #3b5ea8; white-space: nowrap; }
.nc-hint.live { color: #c9503e; font-weight: 600; }
.next-class.done .nc-hint, .next-class.none .nc-hint { color: #8491b1; }
.nc-name { font-size: 14px; color: #2c498b; line-height: 1.35; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.nc-meta { display: flex; flex-wrap: wrap; gap: 4px 10px; font-size: 11px; color: #507184; }
.nc-meta span { white-space: nowrap; }
.nc-meta .nc-noplace { color: #9aa3b8; }
.nc-meta .nc-more { margin-left: auto; color: #5b78c7; font-size: 10px; white-space: nowrap; }
.nc-empty { display: flex; align-items: center; justify-content: space-between; gap: 6px; margin: 2px 0 0; font-size: 12px; color: #7a88a6; }
.nc-empty .nc-more { color: #5b78c7; font-size: 10px; white-space: nowrap; }
.more-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 8px; }
.more-card {
  display: flex; flex-direction: column; gap: 2px; align-items: flex-start; padding: 10px 10px;
  border-radius: 12px; cursor: pointer; font: inherit; color: #2f5e70; border: 1.5px solid rgba(40,106,132,.14);
  box-shadow: 0 4px 10px rgba(59,94,168,.08); text-align: left;
}
.more-card b { font-size: 14px; color: #2c498b; }
.more-card small { font-size: 10.5px; color: #7a88a6; }
.c-course { background: linear-gradient(135deg,#e7f5fc,#fff); }
.c-due { background: linear-gradient(135deg,#f0eaff,#fff); }
.c-week { background: linear-gradient(135deg,#fff3d2,#fff); }
.more-list { flex: 1; overflow-y: auto; min-height: 0; display: flex; flex-direction: column; gap: 5px; }
.more-list button {
  display: flex; align-items: center; gap: 8px; padding: 8px 10px; border-radius: 9px;
  background: rgba(255,255,255,.7); border: 1px solid rgba(40,106,132,.12); cursor: pointer; font: inherit; color: #3c4e75;
}
.more-list button:hover { background: #eaf3f7; }
.more-list .dot { width: 7px; height: 7px; border-radius: 50%; flex: none; }
.more-list .dot.d1 { background: #a8d8f0; } .more-list .dot.d2 { background: #cdbdf2; } .more-list .dot.d3 { background: #a8e0d0; }
.more-list span { flex: 1; text-align: left; font-size: 12.5px; }
.more-list em { font-style: normal; font-size: 10.5px; color: #8491b1; }
.more-head { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.more-head b { font-size: 13px; color: #2c498b; }
.more-back { border: 1px solid rgba(40,106,132,.16); border-radius: 8px; background: rgba(255,255,255,.7); color: #507184; cursor: pointer; font: inherit; font-size: 11px; padding: 4px 10px; }
.more-body { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.week-panel { display: flex; flex-direction: column; gap: 10px; }
.week-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
.week-grid > div { background: #fff; border: 1px solid rgba(59,94,168,.12); border-radius: 10px; padding: 10px; text-align: center; }
.week-grid b { display: block; font-size: 20px; color: #2c498b; }
.week-grid span { font-size: 11px; color: #7a88a6; }
.week-tip { font-size: 11px; color: #8491b1; line-height: 1.5; }
.week-open { border: 0; border-radius: 999px; padding: 8px; background: linear-gradient(135deg,#6e8ad4,#3b5ea8); color: #fff; font: inherit; font-weight: 600; cursor: pointer; }
.note-panel { display: flex; flex-direction: column; gap: 8px; min-height: 0; }
.note-editor { display: flex; gap: 6px; }
.note-editor input { flex: 1; min-width: 0; border: 1px solid rgba(40,106,132,.2); border-radius: 999px; padding: 8px 12px; font: inherit; font-size: 12px; color: #2f5e70; background: #fff; outline: none; }
.note-editor button { border: 0; width: 34px; border-radius: 999px; background: linear-gradient(135deg,#6e8ad4,#3b5ea8); color: #fff; font-size: 16px; cursor: pointer; }
.note-list { list-style: none; display: flex; flex-direction: column; gap: 6px; overflow-y: auto; min-height: 0; }
.note-list li { display: flex; align-items: flex-start; gap: 6px; background: #fffdf0; border: 1px solid rgba(59,94,168,.12); border-radius: 9px; padding: 7px 9px; font-size: 12px; color: #3c4e75; }
.note-list li span { flex: 1; }
.note-list li small { display: block; font-size: 9.5px; color: #aab3c8; margin-top: 2px; }
.note-list li button { border: 0; background: transparent; color: #d3d3db; font-size: 13px; cursor: pointer; }
.more-list .empty, .note-panel .empty { font-size: 11px; color: #8491b1; text-align: center; padding: 16px 0; }
.more-tip { position: absolute; left: 12px; right: 12px; bottom: 4px; font-size: 11px; color: #3b5e8c; background: rgba(110,138,212,.12); border-radius: 8px; padding: 5px 9px; text-align: center; }
</style>
