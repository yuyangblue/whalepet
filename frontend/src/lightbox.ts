// 聊天图片大图查看器：点击聊天里的图片弹出浮层，支持缩放、平移、翻图与放大聊天窗口
const SEL = '.msg-image img, .msg-sticker img'

let inited = false
let root: HTMLDivElement | null = null
let imgEl: HTMLImageElement | null = null
let capEl: HTMLElement | null = null
let countEl: HTMLElement | null = null
let zoomLabel: HTMLButtonElement | null = null
let items: HTMLImageElement[] = []
let index = 0
let scale = 1
let tx = 0
let ty = 0

function applyTransform(animate = false) {
  if (!imgEl) return
  imgEl.style.transition = animate ? 'transform .16s ease-out' : 'none'
  imgEl.style.transform = `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px) scale(${scale.toFixed(3)})`
  if (zoomLabel) zoomLabel.textContent = Math.round(scale * 100) + '%'
}

function resetView(animate = false) {
  scale = 1
  tx = 0
  ty = 0
  applyTransform(animate)
}

function clampScale(v: number) {
  return Math.min(8, Math.max(0.4, v))
}

function zoomAt(factor: number, cx?: number, cy?: number) {
  if (!imgEl || !root) return
  const rect = imgEl.getBoundingClientRect()
  // 以当前变换后的中心为参考点
  const centerX = window.innerWidth / 2
  const centerY = window.innerHeight / 2
  const mx = (cx ?? centerX) - centerX
  const my = (cy ?? centerY) - centerY
  const next = clampScale(scale * factor)
  const ratio = next / scale
  tx = mx - (mx - tx) * ratio
  ty = my - (my - ty) * ratio
  scale = next
  applyTransform(true)
}

function showAt(i: number) {
  if (!imgEl || !items.length) return
  index = (i + items.length) % items.length
  const src = items[index].currentSrc || items[index].src
  capEl && (capEl.textContent = items[index].alt || items[index].title || '图片')
  countEl && (countEl.textContent = items.length > 1 ? `${index + 1} / ${items.length}` : '')
  resetView(false)
  imgEl.src = src
  const prevBtn = root?.querySelector<HTMLButtonElement>('[data-lb="prev"]')
  const nextBtn = root?.querySelector<HTMLButtonElement>('[data-lb="next"]')
  const display = items.length > 1 ? '' : 'none'
  if (prevBtn) prevBtn.style.display = display
  if (nextBtn) nextBtn.style.display = display
}

function close() {
  if (!root) return
  root.hidden = true
  document.body.classList.remove('img-lb-open')
}

function open(srcImg: HTMLImageElement) {
  if (!root) return
  items = Array.from(document.querySelectorAll<HTMLImageElement>(SEL)).filter(el => el.src)
  let pos = items.indexOf(srcImg)
  if (pos < 0) {
    items = [srcImg]
    pos = 0
  }
  root.hidden = false
  document.body.classList.add('img-lb-open')
  showAt(pos)
}

async function enlargeChatWindow() {
  try {
    const api = (window as any).pywebview?.api
    if (api && typeof api.open_big === 'function') {
      await api.open_big('chat')
      setTimeout(() => resetView(true), 650)
      setTimeout(() => resetView(true), 1400)
      return
    }
  } catch {
    /* 忽略桥接异常，仍尝试缩放 */
  }
  scale = clampScale(scale * 1.5)
  applyTransform(true)
}

function saveCurrent() {
  if (!imgEl || !imgEl.src) return
  const a = document.createElement('a')
  a.href = imgEl.src
  const ext = (imgEl.src.match(/^data:image\/(\w+)/)?.[1] || 'png').replace('jpeg', 'jpg')
  a.download = `鲸鱼娘图片_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.${ext}`
  a.target = '_blank'
  document.body.appendChild(a)
  a.click()
  a.remove()
}

export function initImageLightbox() {
  if (inited) return
  inited = true

  root = document.createElement('div')
  root.className = 'img-lb'
  root.hidden = true
  root.setAttribute('role', 'dialog')
  root.setAttribute('aria-label', '图片查看器')
  root.innerHTML = `
    <div class="img-lb-bar">
      <button type="button" data-lb="out" title="缩小">−</button>
      <button type="button" data-lb="reset" class="img-lb-pct" title="恢复适应窗口">100%</button>
      <button type="button" data-lb="in" title="放大">＋</button>
      <button type="button" data-lb="orig" title="按图片原始像素显示">原尺寸</button>
      <span class="img-lb-sep"></span>
      <button type="button" data-lb="bigwin" class="img-lb-accent" title="把聊天窗口放大到屏幕大小来看">放大窗口看</button>
      <button type="button" data-lb="save" title="保存这张图片">保存</button>
      <button type="button" data-lb="close" class="img-lb-close" title="关闭（Esc）">×</button>
    </div>
    <button type="button" class="img-lb-nav prev" data-lb="prev" title="上一张（←）" aria-label="上一张">‹</button>
    <div class="img-lb-stage">
      <img class="img-lb-img" draggable="false" alt="">
    </div>
    <button type="button" class="img-lb-nav next" data-lb="next" title="下一张（→）" aria-label="下一张">›</button>
    <div class="img-lb-foot">
      <span class="img-lb-cap"></span>
      <span class="img-lb-count"></span>
      <span class="img-lb-tip">滚轮缩放 · 拖动平移 · 双击放大/还原 · ← → 翻图 · Esc 关闭</span>
    </div>
  `
  document.body.appendChild(root)

  imgEl = root.querySelector('.img-lb-img')
  capEl = root.querySelector('.img-lb-cap')
  countEl = root.querySelector('.img-lb-count')
  zoomLabel = root.querySelector('.img-lb-pct')
  const stage = root.querySelector('.img-lb-stage') as HTMLElement

  root.addEventListener('click', ev => {
    const btn = (ev.target as HTMLElement).closest('[data-lb]') as HTMLElement | null
    if (!btn) return
    ev.stopPropagation()
    const act = btn.dataset.lb
    if (act === 'close') close()
    else if (act === 'in') zoomAt(1.25)
    else if (act === 'out') zoomAt(1 / 1.25)
    else if (act === 'reset') resetView(true)
    else if (act === 'prev') showAt(index - 1)
    else if (act === 'next') showAt(index + 1)
    else if (act === 'bigwin') void enlargeChatWindow()
    else if (act === 'save') saveCurrent()
    else if (act === 'orig' && imgEl) {
      // 原尺寸：naturalWidth / 当前未缩放显示宽
      const baseW = imgEl.offsetWidth || 1
      scale = clampScale((imgEl.naturalWidth || baseW) / baseW)
      tx = 0
      ty = 0
      applyTransform(true)
    }
  })

  // 点遮罩空白处关闭
  stage.addEventListener('click', ev => {
    if (ev.target === stage) close()
  })

  root.addEventListener('wheel', ev => {
    ev.preventDefault()
    zoomAt(ev.deltaY < 0 ? 1.12 : 1 / 1.12, ev.clientX, ev.clientY)
  }, { passive: false })

  let dragging = false
  let sx = 0
  let sy = 0
  let stx = 0
  let sty = 0
  stage.addEventListener('pointerdown', ev => {
    if (ev.button !== 0 || ev.target !== imgEl) return
    ev.preventDefault()
    dragging = true
    sx = ev.clientX
    sy = ev.clientY
    stx = tx
    sty = ty
    try { stage.setPointerCapture(ev.pointerId) } catch { /* ignore */ }
    if (imgEl) imgEl.style.cursor = 'grabbing'
  })
  stage.addEventListener('pointermove', ev => {
    if (!dragging) return
    tx = stx + (ev.clientX - sx)
    ty = sty + (ev.clientY - sy)
    applyTransform(false)
  })
  const endDrag = (ev: PointerEvent) => {
    if (!dragging) return
    dragging = false
    try { stage.releasePointerCapture(ev.pointerId) } catch { /* ignore */ }
    if (imgEl) imgEl.style.cursor = scale > 1 ? 'grab' : 'default'
  }
  stage.addEventListener('pointerup', endDrag)
  stage.addEventListener('pointercancel', endDrag)

  stage.addEventListener('dblclick', ev => {
    ev.preventDefault()
    if (scale > 1.05) resetView(true)
    else zoomAt(2.2, ev.clientX, ev.clientY)
  })

  document.addEventListener('click', ev => {
    const target = (ev.target as HTMLElement | null)?.closest?.(SEL) as HTMLImageElement | null
    if (!target) return
    ev.preventDefault()
    ev.stopPropagation()
    open(target)
  }, true)

  document.addEventListener('keydown', ev => {
    if (!root || root.hidden) return
    if (ev.key === 'Escape') { ev.preventDefault(); close() }
    else if (ev.key === 'ArrowLeft') { ev.preventDefault(); showAt(index - 1) }
    else if (ev.key === 'ArrowRight') { ev.preventDefault(); showAt(index + 1) }
  })

  // 悬停提示可点大
  document.addEventListener('mouseover', ev => {
    const t = ev.target as HTMLElement | null
    if (t && t.matches && t.matches('.msg-image img')) t.style.cursor = 'zoom-in'
  })
}
