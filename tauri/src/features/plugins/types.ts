export interface PluginConfigItem {
  key: string;
  label: string;
  type: string;
  secret: boolean;
  hint?: string;
  value?: unknown;
  hasValue?: boolean;
}

export interface PluginItem {
  id: string;
  name: string;
  desc: string;
  version: string;
  kind: string;
  defaultOn: boolean;
  on: boolean;
  valid: boolean;
  error: string;
  permissions: string[];
  config: PluginConfigItem[];
  secretCount: number;
  secretSetCount: number;
  loaded?: boolean;
  tools?: string[];
  ports?: number[];
  recentLogs?: string[];
  lastLogAt?: number;
}

export interface PluginList {
  ok: true;
  readOnly: true;
  version: number;
  total: number;
  onCount: number;
  items: PluginItem[];
  settingsError?: string;
}
