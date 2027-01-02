/* 聊天页右栏「今日安排」：下一节课、待办摘要与跳转学习平台。 */
import { computed, ref } from 'vue';
import { invoke } from '@tauri-apps/api/core';
import { fetchStudyState, fetchStudyTodos } from '../study/api';
import type { StudyTodo } from '../study/types';

function hm2min(hm: string): number {
  const p = hm.split(':');
  return (+p[0] || 0) * 60 + (+p[1] || 0);
}
function dayDiffLocal(ds: string): number {
  const t = new Date();
  t.setHours(0, 0, 0, 0);
  const x = new Date(`${ds}T00:00:00`);
  if (isNaN(x.getTime())) return 0;
  return Math.round((x.getTime() - t.getTime()) / 86400000);
}
function todoWhen(t: StudyTodo): string {
  if (t.date) {
    const dd = dayDiffLocal(t.date);
    return dd < 0 ? `逾期 ${-dd} 天` : dd === 0 ? '今天' : dd === 1 ? '明天' : t.date.slice(5);
  }
  if (t.at) {
    const dd = dayDiffLocal(t.at.slice(0, 10));
    const hm = t.at.slice(11, 16);
    const day = dd < 0 ? `逾期 ${-dd} 天 ` : dd === 0 ? '今天 ' : dd === 1 ? '明天 ' : `${t.at.slice(5, 10)} `;
    return day + hm;
  }
  return '';
}

export function useStudyAside() {
  const sideCourses = ref<Array<Record<string, unknown>>>([]);
  const sideWeek = ref<number | null>(null);
  const sideTodos = ref<StudyTodo[]>([]);
  const sideOverdue = ref<string[]>([]);

  function courseActiveWeek(c: Record<string, unknown>): boolean {
    const week = sideWeek.value;
    if (week == null) return true;
    const ws = Array.isArray(c.weeks) ? (c.weeks as unknown[]).map(Number).filter((x) => x >= 1) : [];
    if (!ws.length) return true;
    return ws.indexOf(Number(week)) >= 0;
  }

  const todayLabel = computed(() => {
    const d = new Date();
    return `${d.getMonth() + 1} 月 ${d.getDate()} 日`;
  });

  const nextClass = computed<{ name: string; meta: string } | null>(() => {
    const now = new Date();
    const nowMin = now.getHours() * 60 + now.getMinutes();
    const todayIdx = ((now.getDay() + 6) % 7) + 1;
    const names: Record<number, string> = {
      1: '周一', 2: '周二', 3: '周三', 4: '周四', 5: '周五', 6: '周六', 7: '周日',
    };
    const list = sideCourses.value.filter((c) => !c.tba && c.start && courseActiveWeek(c));
    for (let off = 0; off < 7; off++) {
      const day = ((todayIdx - 1 + off) % 7) + 1;
      const cand = list
        .filter(
          (c) => Number(c.day) === day && courseActiveWeek(c)
            && (off > 0 || hm2min(String(c.start)) > nowMin),
        )
        .sort((a, b) => hm2min(String(a.start)) - hm2min(String(b.start)));
      if (cand.length) {
        const c = cand[0];
        const when = off === 0 ? '今天' : off === 1 ? '明天' : names[day];
        const place = c.place ? ' · ' + String(c.place) : '';
        return { name: String(c.name ?? ''), meta: `${when} ${String(c.start)}${place}` };
      }
    }
    return null;
  });

  const openTodoCount = computed(() => sideTodos.value.filter((t) => !t.done).length);
  const asideTodoTop = computed(() => {
    const overdueSet = new Set(sideOverdue.value);
    return sideTodos.value
      .filter((t) => !t.done)
      .slice()
      .sort((a, b) => {
        const ka = a.at || (a.date ? a.date + 'T23:59' : '9999');
        const kb = b.at || (b.date ? b.date + 'T23:59' : '9999');
        return ka < kb ? -1 : ka > kb ? 1 : 0;
      })
      .slice(0, 4)
      .map((t) => {
        const when = todoWhen(t);
        return {
          id: t.id,
          text: t.text,
          when,
          overdue: overdueSet.has(t.id) || when.startsWith('逾期'),
        };
      });
  });

  async function loadAside() {
    try {
      const [stateRes, todosRes] = await Promise.all([
        fetchStudyState().catch(() => null),
        fetchStudyTodos().catch(() => null),
      ]);
      const st = (stateRes && stateRes.state) || {};
      sideCourses.value = (st.courses as Array<Record<string, unknown>>) || [];
      sideWeek.value = st.currentWeek != null ? Number(st.currentWeek) : null;
      if (todosRes && todosRes.ok) {
        sideTodos.value = todosRes.items || [];
        sideOverdue.value = todosRes.overdue || [];
      }
    } catch {
      // 今日安排读取失败静默
    }
  }

  async function openStudy() {
    try {
      await invoke('open_study');
    } catch {
      // 打开学习平台失败静默
    }
  }
  async function openTimetable() {
    try {
      await invoke('open_study_view', { view: 'plan' });
    } catch {
      await openStudy();
    }
  }

  return { todayLabel, nextClass, openTodoCount, asideTodoTop, loadAside, openStudy, openTimetable };
}
