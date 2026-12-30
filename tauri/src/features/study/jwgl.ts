import { invoke } from '@tauri-apps/api/core';
import { getJson, postJson } from '../../shared/api';

export interface JwglScripts {
  ok: boolean;
  home: string;
  kbUrls: string[];
  queryJs: string;
  scrapeJs: string;
}

export interface JwglState {
  ok: boolean;
  state: string;
  msg: string;
  items: number;
  term: string;
  at: string;
}

export interface JwglImportResult {
  ok: boolean;
  imported?: number;
  total?: number;
  term?: string;
  err?: string;
  failures?: Array<Record<string, unknown>>;
}

export function jwglScripts(): Promise<JwglScripts> {
  return getJson<JwglScripts>('/api/study/jwgl/scripts');
}

export function jwglStatus(): Promise<JwglState> {
  return getJson<JwglState>('/api/study/jwgl/status');
}

export function jwglSetState(state: string, msg: string): Promise<JwglState> {
  return postJson<JwglState>('/api/study/jwgl/status', { state, msg });
}

export function jwglImport(payload: unknown, replace = false): Promise<JwglImportResult> {
  return postJson<JwglImportResult>('/api/study/jwgl/import', { payload, replace });
}

export function jwglOpen(url: string): Promise<string> {
  return invoke<string>('open_jwgl_login', { url });
}

export function jwglEval(script: string): Promise<string> {
  return invoke<string>('jwgl_eval', { script });
}

export async function jwglClose(): Promise<void> {
  await invoke('close_jwgl_login');
  await postJson('/api/study/jwgl/close', {}).catch(() => null);
}

/** 把 IIFE 源码包装成：执行并把结果写进窗口标题供 Rust 回传。 */
export function jwglResultScript(iife: string): string {
  return `window.__jwglRes = ${iife}; document.title = '__JWGL__' + JSON.stringify(window.__jwglRes);`;
}
