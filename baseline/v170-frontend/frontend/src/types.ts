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
  key?: string
  html: string
  kind?: ChatItemKind
  role?: 'me' | 'pet'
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

export interface ChatViewHandle {
  available: true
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
