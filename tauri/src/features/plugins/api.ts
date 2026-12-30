import { getJson, postJson } from '../../shared/api';
import type { PluginList } from './types';

export async function fetchPluginList(): Promise<PluginList> {
  const result = await getJson<PluginList>('/api/plugins/list');
  if (!result?.ok || !Array.isArray(result.items)) {
    throw new Error('插件状态格式异常');
  }
  return result;
}

export async function togglePlugin(pid: string, on: boolean): Promise<PluginList> {
  return postJson<PluginList>('/api/plugins/toggle', { pid, on });
}

export async function setPluginConfig(
  pid: string,
  patch: Record<string, unknown>,
): Promise<PluginList> {
  return postJson<PluginList>('/api/plugins/config', { pid, patch });
}

export async function setPluginSecret(pid: string, key: string, value: string): Promise<PluginList> {
  return postJson<PluginList>('/api/plugins/secret', { pid, key, value });
}
