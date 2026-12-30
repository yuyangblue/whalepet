export interface ChatFile {
  name: string;
  kb?: number;
  kind?: string;
}

export interface ChatSticker {
  id: string;
  name: string;
  mood?: string;
}

export interface ChatMessage {
  id: string;
  role: string;
  text: string;
  at: string;
  think?: string;
  secs?: number;
  files?: ChatFile[];
  sticker?: ChatSticker;
  hasImage?: boolean;
  imageCaption?: string;
}

export interface ChatPage {
  ok: true;
  rows: ChatMessage[];
  hasMore: boolean;
  oldest: string;
}

export interface ChatCount {
  ok: true;
  n: number;
}

export interface ChatSearchResult {
  ok: true;
  rows: ChatMessage[];
  n: number;
}

export interface ChatSendResult {
  ok: true;
  reply: string;
  model?: string;
  usage?: Record<string, unknown>;
}
