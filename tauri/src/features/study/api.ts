import { getJson, postJson } from '../../shared/api';
import type {
  StudyApplyResult,
  StudyFocusStatus,
  StudyItems,
  StudyOverview,
  StudyTodoList,
} from './types';

export async function fetchStudyOverview(): Promise<StudyOverview> {
  const overview = await getJson<StudyOverview>('/api/study/today');
  if (!overview?.ok || !overview.summary) {
    throw new Error('学习数据格式异常');
  }
  return overview;
}

export async function fetchStudyTodos(): Promise<StudyTodoList> {
  const result = await getJson<StudyTodoList>('/api/study/todos');
  if (!result?.ok || !Array.isArray(result.items)) {
    throw new Error('待办数据格式异常');
  }
  return result;
}

function opId(prefix: string): string {
  return `${prefix}:${Date.now().toString(36)}:${Math.random().toString(36).slice(2, 8)}`;
}

export const SOUND_STORE_KEY = 'whalepet.sound';

export function soundEnabled(): boolean {
  try {
    return localStorage.getItem(SOUND_STORE_KEY) !== '0';
  } catch {
    return true;
  }
}

export function setSoundEnabled(on: boolean): void {
  try {
    localStorage.setItem(SOUND_STORE_KEY, on ? '1' : '0');
  } catch {
    // 存储不可用时只影响本次会话
  }
}

export function playSound(kind: 'focus' | 'break' | 'warn_5min' | 'warn_1min' | 'notice'): void {
  if (!soundEnabled()) return;
  void postJson('/api/settings/sound', { kind }).catch(() => {
    // 提示音失败静默，不干扰专注流程
  });
}

export async function addStudyTodo(text: string, date: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_add',
    op_id: opId('tauri:todo_add'),
    text: text.trim(),
    date,
  });
}

export async function completeStudyTodo(id: string, done = true): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_done',
    op_id: opId('tauri:todo_done'),
    id,
    done,
  });
}

export async function moveStudyTodoToDate(id: string, date: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_update',
    op_id: opId('tauri:todo_update'),
    id,
    date,
    at: '',
    clear_at: true,
  });
}

export async function fetchStudyFocus(): Promise<StudyFocusStatus> {
  return getJson<StudyFocusStatus>('/api/study/focus');
}

export async function startStudyFocus(minutes = 25): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'focus_start',
    op_id: opId('tauri:focus_start'),
    free: true,
    minutes,
  });
}

export async function endStudyFocus(at: number): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'focus_end',
    op_id: opId('tauri:focus_end'),
    at,
  });
}

export async function fetchStudyCheckins(): Promise<StudyItems> {
  return getJson<StudyItems>('/api/study/checkin');
}

export async function fetchStudyGoals(): Promise<StudyItems> {
  return getJson<StudyItems>('/api/study/goal');
}

export async function fetchStudyMistakes(): Promise<StudyItems> {
  return getJson<StudyItems>('/api/study/mistake');
}

export async function fetchStudyReviews(): Promise<StudyItems> {
  return getJson<StudyItems>('/api/study/review');
}

export async function reviewAdd(
  subject: string,
  chapter: string,
  date: string,
  opts?: { at?: string; note?: string; priority?: number; stages?: string[] },
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = {
    kind: 'review_add',
    subject,
    chapter,
    date,
    op_id: opId('tauri:review_add'),
  };
  if (opts?.at) op.at = opts.at;
  if (opts?.note) op.note = opts.note;
  if (opts?.priority !== undefined) op.priority = opts.priority;
  if (opts?.stages && opts.stages.length) op.stages = opts.stages;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function reviewDone(id: string, done: boolean): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_done',
    id,
    done,
    op_id: opId('tauri:review_done'),
  });
}

export async function reviewDelete(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_delete',
    id,
    op_id: opId('tauri:review_delete'),
  });
}

export async function reviewStageAdd(id: string, text: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_stage_add',
    id,
    text,
    op_id: opId('tauri:review_stage_add'),
  });
}

export async function reviewStageToggle(id: string, stageId: string, done: boolean): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_stage_toggle',
    id,
    stage_id: stageId,
    done,
    op_id: opId('tauri:review_stage_toggle'),
  });
}

export async function reviewShift(days = 0, onlyOverdue = true): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_shift',
    days,
    only_overdue: onlyOverdue,
    op_id: opId('tauri:review_shift'),
  });
}

export async function reviewFocus(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'focus_start',
    plan_id: id,
    countup: true,
    op_id: opId('tauri:review_focus'),
  });
}

export async function focusTodo(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'focus_start',
    id,
    countup: true,
    op_id: opId('tauri:todo_focus'),
  });
}

export async function focusPause(at: number): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'focus_pause',
    at,
    op_id: opId('tauri:focus_pause'),
  });
}

export async function focusResume(at: number): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'focus_resume',
    at,
    op_id: opId('tauri:focus_resume'),
  });
}

export async function reviewUpdate(id: string, chapter: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_update',
    id,
    chapter,
    op_id: opId('tauri:review_update'),
  });
}

export async function focusResultSave(
  at: number,
  text: string,
  images: Array<{ file?: string; name?: string; mime?: string }>,
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'focus_result_save',
    at,
    text,
    images,
    op_id: opId('tauri:focus_result_save'),
  });
}

export async function focusDecide(
  action: 'done' | 'again' | 'later',
  at?: number,
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = {
    kind: 'focus_decide',
    action,
    op_id: opId('tauri:focus_decide'),
  };
  if (at !== undefined) op.at = at;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function uploadFocusImage(
  name: string,
  data: string,
): Promise<{ ok: boolean; image?: { file?: string; name?: string; mime?: string }; err?: string }> {
  return postJson<{ ok: boolean; image?: { file?: string; name?: string; mime?: string }; err?: string }>(
    '/api/study/upload_image',
    { name, data },
  );
}

export async function reviewUpdateFull(
  id: string,
  patch: { subject?: string; chapter?: string; date?: string; at?: string; note?: string; priority?: number; done?: boolean },
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_update',
    id,
    ...patch,
    op_id: opId('tauri:review_update'),
  });
}

export async function reviewStageDelete(id: string, stageId: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'review_stage_delete',
    id,
    stage_id: stageId,
    op_id: opId('tauri:review_stage_delete'),
  });
}

export async function fetchStudyDues(): Promise<StudyItems> {
  return getJson<StudyItems>('/api/study/dues');
}

export async function dueAdd(name: string, date: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'due_add',
    name,
    date,
    op_id: opId('tauri:due_add'),
  });
}

export async function dueDelete(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'due_delete',
    id,
    op_id: opId('tauri:due_delete'),
  });
}

export async function fetchStudyCourses(): Promise<StudyItems> {
  return getJson<StudyItems>('/api/study/courses');
}

export async function courseAdd(
  name: string,
  day: number,
  start: string,
  place = '',
  opts?: { end?: string; weeks?: number[]; rawWeek?: string },
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = {
    kind: 'course_add',
    name,
    day,
    start,
    place,
    op_id: opId('tauri:course_add'),
  };
  if (opts?.end) op.end = opts.end;
  if (opts?.weeks && opts.weeks.length) op.weeks = opts.weeks;
  if (opts?.rawWeek) op.rawWeek = opts.rawWeek;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function fetchStudyState(): Promise<{ ok: boolean; state?: Record<string, unknown> }> {
  return getJson<{ ok: boolean; state?: Record<string, unknown> }>('/api/study/state');
}

export async function daylogAdd(
  day: string,
  patch: { study_min?: number; play_min?: number; topics?: string[]; note?: string; mode?: string },
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'daylog_add',
    day,
    ...patch,
    op_id: opId('tauri:daylog_add'),
  });
}

export interface SprintDayLog {
  day?: string;
  plan?: string;
  note?: string;
  done?: number;
  at?: string;
}

export interface SprintReport {
  id?: string;
  title?: string;
  start?: string;
  end?: string;
  daily?: string;
  why?: string;
  status?: string;
  totalDays?: number;
  dayIndex?: number;
  doneDays?: number;
  missedDays?: number;
  blankDays?: number;
  streak?: number;
  remainingDays?: number;
  todayDone?: number;
  logs?: SprintDayLog[];
}

export async function sprintReport(
  sid?: string,
): Promise<{ ok: boolean; data?: SprintReport | null; summary?: string; err?: string }> {
  const op: Record<string, unknown> = { kind: 'sprint_report', op_id: opId('tauri:sprint_report') };
  if (sid) op.sid = sid;
  return postJson('/api/study/apply', op);
}

export async function sprintStart(
  title: string,
  start: string,
  end: string,
  daily = '',
  why = '',
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'sprint_start',
    title,
    start,
    end,
    daily,
    why,
    op_id: opId('tauri:sprint_start'),
  });
}

export async function sprintCheck(sid?: string): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = { kind: 'sprint_check', op_id: opId('tauri:sprint_check') };
  if (sid) op.sid = sid;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function sprintDay(
  sid: string | undefined,
  patch: { day?: string; done?: number; plan?: string; note?: string },
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = { kind: 'sprint_day', ...patch, op_id: opId('tauri:sprint_day') };
  if (sid) op.sid = sid;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function courseDelete(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'course_delete',
    id,
    op_id: opId('tauri:course_delete'),
  });
}

export async function checkinMark(
  id?: string,
  keyword?: string,
  extra?: { date?: string; note?: string; done?: boolean },
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = {
    kind: 'checkin_mark',
    op_id: opId('tauri:checkin_mark'),
  };
  if (id) op.id = id;
  if (keyword) op.keyword = keyword;
  if (extra?.date) op.date = extra.date;
  if (extra?.note !== undefined) op.note = extra.note;
  if (extra?.done !== undefined) op.done = extra.done;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function checkinAdd(
  name: string,
  detail = '',
  remindAt = '',
  plan?: string[],
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = {
    kind: 'checkin_add',
    name,
    detail,
    remindAt,
    op_id: opId('tauri:checkin_add'),
  };
  if (plan && plan.length) op.plan = plan;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function checkinPlan(
  id: string,
  plan: Array<{ id?: string; text: string }>,
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'checkin_plan',
    id,
    plan,
    op_id: opId('tauri:checkin_plan'),
  });
}

export async function checkinStep(
  id: string,
  extra: { stepId?: string; stepIndex?: number; date?: string; done?: boolean },
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = {
    kind: 'checkin_step',
    id,
    op_id: opId('tauri:checkin_step'),
  };
  if (extra.stepId) op.step_id = extra.stepId;
  if (extra.stepIndex !== undefined) op.step_index = extra.stepIndex;
  if (extra.date) op.date = extra.date;
  if (extra.done !== undefined) op.done = extra.done;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function checkinUpdate(
  id: string,
  patch: { name?: string; detail?: string; remindAt?: string; date?: string; note?: string },
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'checkin_update',
    id,
    ...patch,
    op_id: opId('tauri:checkin_update'),
  });
}

export async function checkinFocus(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/checkin/focus', {
    id,
    op_id: opId('tauri:checkin_focus'),
  });
}

export async function checkinDelete(id?: string, keyword?: string): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = { kind: 'checkin_delete', op_id: opId('tauri:checkin_delete') };
  if (id) op.id = id;
  if (keyword) op.keyword = keyword;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function goalAdd(title: string, why = '', steps?: string[]): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = { kind: 'goal_add', title, op_id: opId('tauri:goal_add') };
  if (why) op.why = why;
  if (steps && steps.length) op.steps = steps;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function goalUpdate(keyword: string, status: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'goal_update',
    keyword,
    status,
    op_id: opId('tauri:goal_update'),
  });
}

export async function goalPatch(
  id: string,
  patch: { add_step?: string; done_step?: string; status?: string; why?: string },
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'goal_update',
    id,
    ...patch,
    op_id: opId('tauri:goal_update'),
  });
}

export async function goalDone(id: string, done = true): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'goal_done',
    id,
    done,
    op_id: opId('tauri:goal_done'),
  });
}

export async function goalDelete(id?: string, keyword?: string): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = { kind: 'goal_delete', op_id: opId('tauri:goal_delete') };
  if (id) op.id = id;
  if (keyword) op.keyword = keyword;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function mistakeAdd(
  text: string,
  extra?: { subject?: string; why?: string; kind?: string; category?: string; tags?: string[] },
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = { kind: 'mistake_add', text, op_id: opId('tauri:mistake_add') };
  if (extra?.subject) op.subject = extra.subject;
  if (extra?.why) op.why = extra.why;
  if (extra?.kind) op.item_kind = extra.kind;
  if (extra?.category) op.category = extra.category;
  if (extra?.tags && extra.tags.length) op.tags = extra.tags;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function mistakeUpdate(
  id: string,
  patch: { kind?: string; subject?: string; category?: string; tags?: string[]; text?: string; why?: string },
): Promise<StudyApplyResult> {
  const op: Record<string, unknown> = {
    kind: 'mistake_update',
    id,
    op_id: opId('tauri:mistake_update'),
  };
  if (patch.kind !== undefined) op.item_kind = patch.kind;
  if (patch.subject !== undefined) op.subject = patch.subject;
  if (patch.category !== undefined) op.category = patch.category;
  if (patch.tags !== undefined) op.tags = patch.tags;
  if (patch.text !== undefined) op.text = patch.text;
  if (patch.why !== undefined) op.why = patch.why;
  return postJson<StudyApplyResult>('/api/study/apply', op);
}

export async function mistakeDelete(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'mistake_delete',
    id,
    op_id: opId('tauri:mistake_delete'),
  });
}

export async function mistakeReview(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'mistake_review',
    id,
    op_id: opId('tauri:mistake_review'),
  });
}

export async function deleteStudyTodo(id: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_delete',
    id,
    op_id: opId('tauri:todo_delete'),
  });
}

export async function updateStudyTodo(
  id: string,
  text: string,
  date = '',
  at = '',
): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_update',
    id,
    text,
    date,
    at,
    clear_at: !at,
    op_id: opId('tauri:todo_update'),
  });
}

export async function todoEntryAdd(id: string, text: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_entry_add',
    id,
    text: text.trim(),
    op_id: opId('tauri:todo_entry_add'),
  });
}

export async function todoEntryToggle(id: string, entryId: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_entry_toggle',
    id,
    entry_id: entryId,
    op_id: opId('tauri:todo_entry_toggle'),
  });
}

export async function todoEntryDelete(id: string, entryId: string): Promise<StudyApplyResult> {
  return postJson<StudyApplyResult>('/api/study/apply', {
    kind: 'todo_entry_delete',
    id,
    entry_id: entryId,
    op_id: opId('tauri:todo_entry_delete'),
  });
}
