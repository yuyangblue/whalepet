import { createApp, reactive, shallowReactive } from 'vue'
import ChatSurface from './ChatSurface.vue'
import ChatPages from './ChatPages.vue'
import TodoForm from './TodoForm.vue'
import FocusReview from './FocusReview.vue'
import TodayList from './TodayList.vue'
import WeekPop from './WeekPop.vue'
import { initImageLightbox } from './lightbox'
import { waitForBridge } from './bridge'

initImageLightbox()
import type { ChatActions, ChatFile, ChatSurfaceState } from './types'

const host = document.getElementById('chatMount')

if (host) {
  const state = reactive<ChatSurfaceState>({
    empty: true, items: [], showChips: true, busy: false, canStop: false, progress: '', streamText: ''
  })
  const actions = shallowReactive<ChatActions>({
    send: () => false,
    stop: () => {},
    editRequest: text => ({ id: '', role: 'user', text, at: '' }),
    edit: async () => ({ err: '聊天还在初始化，请稍后再试。' })
  })
  const surface = createApp(ChatSurface, { state, actions }).mount(host) as unknown as {
    updateScroll(update: () => void, announcesMessage?: boolean): Promise<void>
    setUnread(on: boolean): void
    scrollToEnd(): void
    setDraft(text: string): void
    addFiles(list: FileList | File[] | null): Promise<ChatFile[]>
    pendingFiles(): ChatFile[]
  }

  window.__chatView = {
    available: true,
    bind(next) {
      Object.assign(actions, next)
    },
    setState(next) {
      const last = state.items[state.items.length - 1]?.key
      return surface.updateScroll(() => {
        state.empty = next.empty
        state.items = next.items
      }, !!next.items.length && last !== next.items[next.items.length - 1]?.key)
    },
    setChips(visible) {
      state.showChips = visible
    },
    setBusy(busy, canStop = false) {
      state.busy = busy
      state.canStop = canStop
    },
    setProgress(progress, streamText = '') {
      return surface.updateScroll(() => {
        state.progress = progress
        state.streamText = streamText
      }, !!progress)
    },
    setDraft(text) {
      surface.setDraft(text)
    },
    setUnread(on: boolean) {
      surface.setUnread(!!on)
    },
    scrollToEnd() {
      surface.scrollToEnd()
    },
    attachFiles(list: FileList | File[] | null) {
      return surface.addFiles(list)
    },
    pendingFiles() {
      return surface.pendingFiles()
    },
    state() {
      return { empty: state.empty, items: state.items.slice() }
    }
  }

  waitForBridge().then(status => {
    document.documentElement.dataset.whaleBridge = status
  })
}

/* v177：待办表单由 Vue 接管；旧 app.js 只保留数据与列表适配。
   挂载在原有 <form> 上，保留 data-todo-* 钩子和 v168 验收用的 DOM 约定。 */
const todoCtrls = new Map<Element, {
  reset(): void
  edit(t: unknown): void
  close(): void
  focus(): void
}>()

window.__todoFormVue = {
  available: true,
  mount(form: HTMLFormElement | null) {
    if (!form || todoCtrls.has(form)) return form ? todoCtrls.get(form) : undefined
    const mode = form.id === 'cwTodoForm' ? 'chat' : 'main'
    const inst = createApp(TodoForm, { mode }).mount(form) as unknown as {
      reset(): void
      edit(t: unknown): void
      close(): void
      focus(): void
    }
    todoCtrls.set(form, inst)
    return inst
  },
  get(form: Element | null) {
    return form ? todoCtrls.get(form) : undefined
  },
  closeAll(except?: Element | null) {
    todoCtrls.forEach((ctrl, form) => {
      if (form !== except) ctrl.close()
    })
  }
}

const picker = document.getElementById('todoDatePicker')
if (picker) picker.replaceChildren()
document.querySelectorAll<HTMLFormElement>('form.todo-form').forEach(form => {
  window.__todoFormVue?.mount(form)
})

/* v182：独立窗的今天 / 待办 / 专注列表搬进 Vue；业务分发和数据仍由 app.js 给。 */
type PageInst = { setState(payload: unknown): void }
const pageInsts: Record<string, PageInst> = {}
function mountPage(kind: 'today' | 'todo' | 'focus', host: HTMLElement | null) {
  if (!host) return
  const inst = createApp(ChatPages, { kind }).mount(host) as unknown as PageInst
  pageInsts[kind] = inst
}
mountPage('today', document.getElementById('cwTodayVue'))
mountPage('todo', document.getElementById('cwTodoVue'))
mountPage('focus', document.getElementById('cwFxStatsVue'))
if (Object.keys(pageInsts).length) {
  window.__cwPages = {
    available: true,
    setState(kind: 'today' | 'todo' | 'focus', payload: unknown) {
      const inst = pageInsts[kind]
      if (!inst) return false
      inst.setState(payload)
      return true
    }
  }
}

/* v177：专注回顾卡片也由 Vue 渲染；计时器仍由 app.js 驱动，组件只接收快照。 */
const fxHost = document.getElementById('fxRecall')
if (fxHost) {
  const inst = createApp(FocusReview).mount(fxHost) as unknown as {
    render(next: { show: boolean; at: string; text: string; label: string; history: string[] }): void
    setVisible(show: boolean): void
  }
  window.__fxRecallVue = {
    render: inst.render,
    setVisible: inst.setVisible
  }
}

/* v194：主窗紧凑「今天」弹层的待办 / 打卡两行列表。
   宿主 #tpTodos / #tpCks 本身保留，#todayPop 上的点击委托不受影响。 */
type TpListInst = { setItems(items: unknown): void }
const tpInsts: Record<string, TpListInst> = {}
function mountTpList(kind: 'todo' | 'ck', hostId: string) {
  const host = document.getElementById(hostId)
  if (!host) return
  const inst = createApp(TodayList, { kind }).mount(host) as unknown as TpListInst
  tpInsts[kind] = inst
}
mountTpList('todo', 'tpTodos')
mountTpList('ck', 'tpCks')
if (Object.keys(tpInsts).length) {
  window.__tpLists = {
    available: true,
    todos(items: unknown) {
      tpInsts.todo?.setItems(items)
    },
    cks(items: unknown) {
      tpInsts.ck?.setItems(items)
    }
  }
}

/* v194：紧凑「本周」弹层七天分组。 */
const wkpHost = document.getElementById('wkpBody')
if (wkpHost) {
  const wkp = createApp(WeekPop).mount(wkpHost) as unknown as { setState(payload: unknown): void }
  window.__wkpPop = { available: true, setState: (p: unknown) => wkp.setState(p) }
}
