export type BridgeStatus = 'ready' | 'timeout'

/** pywebview 的桥可能在页面脚本之后才注入；先等就绪，再交给界面使用。 */
export function waitForBridge(timeoutMs = 8000): Promise<BridgeStatus> {
  const ready = () => !!(window.pywebview && window.pywebview.api)
  if (ready()) return Promise.resolve('ready')
  return new Promise(resolve => {
    let done = false
    const finish = (status: BridgeStatus) => {
      if (done) return
      done = true
      window.removeEventListener('pywebviewready', onReady)
      resolve(status)
    }
    const onReady = () => finish(ready() ? 'ready' : 'timeout')
    window.addEventListener('pywebviewready', onReady)
    window.setTimeout(() => finish(ready() ? 'ready' : 'timeout'), timeoutMs)
  })
}
