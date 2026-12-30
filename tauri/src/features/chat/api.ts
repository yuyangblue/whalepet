import { getJson, postJson, streamRequest } from '../../shared/api';
import type { ChatCount, ChatPage, ChatSearchResult, ChatSendResult } from './types';

export async function fetchChatCount(): Promise<number> {
  const result = await getJson<ChatCount>('/api/chat/count');
  return result.n;
}

export async function fetchChatPage(limit = 50, beforeId = ''): Promise<ChatPage> {
  const cursor = beforeId ? `&before_id=${encodeURIComponent(beforeId)}` : '';
  const page = await getJson<ChatPage>(`/api/chat/messages?limit=${limit}${cursor}`);
  if (!page?.ok || !Array.isArray(page.rows)) {
    throw new Error('聊天历史格式异常');
  }
  return page;
}

export async function searchChatMessages(query: string, limit = 40): Promise<ChatSearchResult> {
  const result = await getJson<ChatSearchResult>(
    `/api/chat/search?q=${encodeURIComponent(query)}&limit=${limit}`,
  );
  if (!result?.ok || !Array.isArray(result.rows)) {
    throw new Error('聊天搜索格式异常');
  }
  return result;
}

export async function sendChatMessage(text: string): Promise<ChatSendResult> {
  const result = await postJson<ChatSendResult>('/api/chat/send', { text });
  if (!result?.ok || typeof result.reply !== 'string') {
    throw new Error('聊天发送返回异常');
  }
  return result;
}

interface StreamEvent {
  delta?: string;
  tool?: string;
  approve?: { tool: string; args: unknown; summary: string };
  error?: string;
  done?: boolean;
  reply?: string;
  model?: string;
  usage?: Record<string, unknown>;
}

export async function streamChatMessage(
  text: string,
  onDelta: (chunk: string) => void,
  images: string[] = [],
  onTool?: (name: string) => void,
  onApprove?: (item: { tool: string; args: unknown; summary: string }) => void,
): Promise<ChatSendResult> {
  const response = await streamRequest('/api/agent/chat/stream', { text, images });
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let reply = '';
  let model: string | undefined;
  let usage: Record<string, unknown> | undefined;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let index = buffer.indexOf('\n');
    while (index >= 0) {
      const line = buffer.slice(0, index).trim();
      buffer = buffer.slice(index + 1);
      if (line) {
        let event: StreamEvent | null = null;
        try {
          event = JSON.parse(line) as StreamEvent;
        } catch {
          event = null;
        }
        if (event?.delta) {
          reply += event.delta;
          onDelta(event.delta);
        } else if (event?.tool) {
          onTool?.(event.tool);
        } else if (event?.approve) {
          onApprove?.(event.approve);
        } else if (event?.error) {
          throw new Error(event.error);
        } else if (event?.done) {
          reply = event.reply ?? reply;
          model = event.model;
          usage = event.usage;
        }
      }
      index = buffer.indexOf('\n');
    }
  }
  return { ok: true, reply, model, usage };
}

export interface AgentActionResult {
  ok: boolean;
  summary: string;
  data?: unknown;
  tool?: string;
}

export async function applyAgentAction(tool: string, args: unknown): Promise<AgentActionResult> {
  return postJson<AgentActionResult>('/api/agent/actions/apply', { tool, args });
}

export async function chatHideAfter(mid: string): Promise<void> {
  const result = await postJson<{ ok: boolean; err?: string }>('/api/chat/hide_after', { mid });
  if (!result?.ok) throw new Error(result?.err || '撤回旧分支失败');
}

export async function chatReset(at: string): Promise<void> {
  const result = await postJson<{ ok: boolean; err?: string }>('/api/chat/reset', { at });
  if (!result?.ok) throw new Error(result?.err || '清空对话失败');
}
