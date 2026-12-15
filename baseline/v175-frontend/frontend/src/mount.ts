import { createApp, reactive, shallowReactive } from 'vue'
import ChatSurface from './ChatSurface.vue'
import { waitForBridge } from './bridge'
import type { ChatActions, ChatSurfaceState } from './types'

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
    state() {
      return { empty: state.empty, items: state.items.slice() }
    }
  }

  waitForBridge().then(status => {
    document.documentElement.dataset.whaleBridge = status
  })
}
