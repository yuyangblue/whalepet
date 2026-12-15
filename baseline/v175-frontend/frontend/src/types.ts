export type ChatItemKind = 'user' | 'pet' | 'err' | 'act' | 'in' | 'approve' | 'plan' | 'none'

export interface ChatThink {
  text: string
  secs: number
}

export interface ChatApprove {
  token: string
  tag: string
  text: string
  done: string
}

export interface ChatPlanRow {
  start?: string
  end?: string
  text?: string
  todo_id?: string
  existing?: boolean
  mistake_ids?: string[]
  source?: string
}

export interface ChatPlanConflict {
  start?: string
  end?: string
  name?: string
}

export interface ChatPlan {
  id: string
  date?: string
  blocks?: ChatPlanRow[]
  conflicts?: ChatPlanConflict[]
  status?: string
  editing?: boolean
  busy?: boolean
  err?: string
  summary?: string
  applied?: number
  skipped?: string[]
  emptyText?: string
}

export interface ChatViewItem {
  key: string
  kind: ChatItemKind
  rawText?: string
  id?: string
  text?: string
  cont?: boolean
  think?: ChatThink | null
  approve?: ChatApprove
  plan?: ChatPlan | null
}

export interface ChatViewState {
  empty: boolean
  items: ChatViewItem[]
}

export type ChatProgress = '' | 'typing' | 'streaming'

export interface ChatSurfaceState extends ChatViewState {
  showChips: boolean
  busy: boolean
  canStop: boolean
  progress: ChatProgress
  streamText: string
}

export interface ChatEditRequest {
  id: string
  role: 'user'
  text: string
  at: string
}

export interface ChatActions {
  send(text: string): boolean
  stop(): void
  editRequest(text: string): ChatEditRequest
  edit(id: string, request: ChatEditRequest): Promise<{ err?: string; retryWithNewId?: boolean }>
}

export interface ChatViewHandle {
  available: true
  bind(actions: ChatActions): void
  setChips(visible: boolean): void
  setBusy(busy: boolean, canStop?: boolean): void
  setProgress(progress: ChatProgress, text?: string): Promise<void>
  setState(next: ChatViewState): Promise<void>
  state(): ChatViewState
}

declare global {
  interface Window {
    __chatView?: ChatViewHandle
    pywebview?: {
      api?: Record<string, unknown>
    }
  }
}
