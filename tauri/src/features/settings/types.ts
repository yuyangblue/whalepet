export interface Msg { text: string; bad: boolean }

export interface UpdateInfo {
  ok?: boolean; version?: string; currentVersion?: string; newer?: boolean; upToDate?: boolean;
  notes?: string; changelog?: string[]; size?: number; url?: string; kind?: string;
  signed?: boolean; src?: string; err?: string;
}
