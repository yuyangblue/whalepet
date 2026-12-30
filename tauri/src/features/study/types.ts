export type StudyReminderType = 'todo' | 'review' | 'checkin' | 'mistake' | 'due' | 'course' | 'focus';

export interface StudySummary {
  todoDue: number;
  todoOverdue: number;
  reviewDue: number;
  reviewOverdue: number;
  checkinPending: number;
  checkinDone: number;
  checkinTotal: number;
  mistakeDue: number;
  dueSoon: number;
  dueOverdue: number;
  coursesToday: number;
  focusRunning: boolean;
}

export interface StudyReminder {
  type: StudyReminderType;
  id?: string;
  text?: string;
  name?: string;
  overdue?: boolean;
  date?: string;
  at?: string;
  when?: string;
  subject?: string;
  chapter?: string;
  start?: string;
  end?: string;
  daysLeft?: number;
  streak?: number;
  total?: number;
  kindLabel?: string;
  stageDone?: number;
  stageTotal?: number;
}

export interface StudyOverview {
  ok: true;
  date: string;
  hm: string;
  summary: StudySummary;
  reminders: StudyReminder[];
}

export interface StudyTodo {
  id: string;
  text: string;
  done: boolean;
  date?: string;
  at?: string;
  when?: string;
  rev?: number;
  entryTotal?: number;
  entryDone?: number;
  entries?: Array<{ id?: string; text?: string; done?: boolean; at?: string }>;
}

export interface StudyTodoList {
  ok: true;
  items: StudyTodo[];
  today?: string[];
  overdue?: string[];
}

export interface StudyApplyResult {
  ok: boolean;
  code?: string;
  err?: string;
  summary?: string;
  dedup?: boolean;
  already?: boolean;
  id?: string;
  sync?: unknown;
}

export interface StudyFocus {
  at: number;
  todo?: string;
  minutes?: number;
  mode?: string;
  status?: string;
  kind?: string;
  planId?: string;
  left?: number;
}

export interface StudyFocusStatus {
  ok: true;
  focus?: StudyFocus | null;
  ended?: Record<string, unknown> | null;
  focusToday?: { rounds?: number; mins?: number; week?: number };
  focusRounds?: Array<Record<string, unknown>>;
}

export interface StudyItems {
  ok: true;
  items: Array<Record<string, unknown>>;
}
