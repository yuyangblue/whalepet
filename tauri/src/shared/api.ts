import { invoke } from '@tauri-apps/api/core';

export interface SidecarStatus {
  ok: boolean;
  port?: number;
  token?: string;
  err?: string;
}

export async function appVersion(): Promise<string> {
  return invoke<string>('app_version');
}

export async function sidecarStatus(): Promise<SidecarStatus> {
  return invoke<SidecarStatus>('sidecar_status');
}

export async function restartSidecar(): Promise<SidecarStatus> {
  return invoke<SidecarStatus>('sidecar_restart');
}

function requireConnection(status: SidecarStatus): Required<Pick<SidecarStatus, 'port' | 'token'>> {
  if (!status.ok || !status.port || !status.token) {
    throw new Error(status.err || 'Python sidecar 尚未连接');
  }
  return { port: status.port, token: status.token };
}

export async function getJson<T>(path: string): Promise<T> {
  const connection = requireConnection(await sidecarStatus());
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 10000);
  try {
    const response = await fetch(`http://127.0.0.1:${connection.port}${path}`, {
      headers: { 'X-Study-Token': connection.token },
      cache: 'no-store',
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw new Error('请求超时（sidecar 无响应）');
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export async function postJson<T>(path: string, payload: unknown, timeoutMs = 20000): Promise<T> {
  const connection = requireConnection(await sidecarStatus());
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`http://127.0.0.1:${connection.port}${path}`, {
      method: 'POST',
      headers: {
        'X-Study-Token': connection.token,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(payload),
      cache: 'no-store',
      signal: controller.signal,
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw new Error('请求超时（sidecar 无响应）');
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export async function streamRequest(path: string, payload: unknown): Promise<Response> {
  const connection = requireConnection(await sidecarStatus());
  const response = await fetch(`http://127.0.0.1:${connection.port}${path}`, {
    method: 'POST',
    headers: {
      'X-Study-Token': connection.token,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
    cache: 'no-store',
  });
  if (!response.ok || !response.body) throw new Error(`HTTP ${response.status}`);
  return response;
}

export interface SideEvent {
  type?: string;
  kind?: string;
  text?: string;
  title?: string;
  message?: string;
  [key: string]: unknown;
}

export async function fetchEvents(): Promise<SideEvent[]> {
  try {
    const result = await getJson<{ ok: boolean; events: SideEvent[] }>('/api/agent/events/poll');
    return Array.isArray(result?.events) ? result.events : [];
  } catch {
    return [];
  }
}
