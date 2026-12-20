export type ChatItemKind = 'user' | 'pet' | 'err' | 'act' | 'in' | 'approve' | 'plan' | 'jwgl' | 'none'

export interface JwglCard {
  state: string
  title: string
  body: string
  action: 'open' | 'wait' | 'none' | 'retry' | 'merge' | string
  btn: string
  items?: number
  term?: string
  elapsed?: string
}

export interface ChatThink {
  text: string
  secs: number
}

export interface ChatApprove {
  token: string
  tag: string
  text: string
  done: string
  name?: string
  permKey?: string
  permLabel?: string
  rememberable?: boolean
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

export interface ChatFile {
  name: string
  path: string
  kb: number
  kind: string
  at?: string
}

export interface ChatSticker {
  id?: string
  name: string
  mood?: string
  tags?: string[]
  thumb?: string
}

export interface ChatImage {
  src: string
  caption?: string
}

export interface ChatViewItem {
  key: string
  kind: ChatItemKind
  rawText?: string
  id?: string
  text?: string
  cont?: boolean
  files?: ChatFile[]
  sticker?: ChatSticker | null
  image?: ChatImage | null
  think?: ChatThink | null
  approve?: ChatApprove
  plan?: ChatPlan | null
  jwgl?: JwglCard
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
  send(text: string, files?: ChatFile[], sticker?: ChatSticker): boolean
  stop(): void
  editRequest(text: string, mid?: string): ChatEditRequest
  edit(id: string, request: ChatEditRequest): Promise<{ err?: string; retryWithNewId?: boolean }>
}

export interface ChatViewHandle {
  available: true
  bind(actions: ChatActions): void
  setChips(visible: boolean): void
  setBusy(busy: boolean, canStop?: boolean): void
  setProgress(progress: ChatProgress, text?: string): Promise<void>
  setDraft(text: string): void
  setState(next: ChatViewState): Promise<void>
  state(): ChatViewState
  setUnread(on: boolean): void
  scrollToEnd(): void
  attachFiles(list: FileList | File[] | null): Promise<ChatFile[]>
  pendingFiles(): ChatFile[]
}

export interface TodoFormHandle {
  reset(): void
  edit(todo: unknown): void
  close(): void
  focus(): void
}

export interface TodoOp {
  op_id: string
  kind: 'todo_add' | 'todo_update'
  id?: string
  text: string
  date: string
  at: string
}

export interface TodoFormResult {
  ok?: boolean
  err?: string
  summary?: string
}

export interface TodoFormBridge {
  submit(op: TodoOp, mode: 'main' | 'chat'): Promise<TodoFormResult>
}

export interface TodoFormVueHost {
  available: true
  mount(form: HTMLFormElement | null): TodoFormHandle | undefined
  get(form: Element | null): TodoFormHandle | undefined
  closeAll(except?: Element | null): void
}

export interface FocusRecallState {
  show: boolean
  at: string
  text: string
  label: string
  history: string[]
}

export interface FocusRecallHost {
  render(next: FocusRecallState): void
  setVisible(show: boolean): void
}

declare global {
  interface Window {
    __chatView?: ChatViewHandle
    __todoFormVue?: TodoFormVueHost
    __todoFormBridge?: TodoFormBridge
    __fxRecallVue?: FocusRecallHost
    __cwPages?: { available: boolean; setState(kind: 'today' | 'todo' | 'focus', payload: unknown): boolean }
    __tpLists?: {
      available: true
      todos(items: unknown): void
      cks(items: unknown): void
    }
    __wkpPop?: { available: true; setState(payload: unknown): void }
    __refreshHitRects?: () => void
    pywebview?: {
      api?: Record<string, unknown>
    }
  }
}
