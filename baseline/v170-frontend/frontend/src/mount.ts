import { createApp, nextTick, reactive } from 'vue'
import ChatLog from './ChatLog.vue'
import { waitForBridge } from './bridge'
import type { ChatViewState } from './types'

const state = reactive<ChatViewState>({ empty: true, items: [] })
const host = document.getElementById('chatLog')

if (host) {
  createApp(ChatLog, { state }).mount(host)
  window.__chatView = {
    available: true,
    setState(next) {
      state.empty = !!next.empty
      state.items = Array.isArray(next.items) ? next.items.slice() : []
      return nextTick()
    },
    state() {
      return { empty: state.empty, items: state.items.slice() }
    }
  }
  waitForBridge().then(status => {
    document.documentElement.dataset.whaleBridge = status
  })
}
