import { useCallback, useEffect, useRef, useState } from 'react'

const MOBILE_MAX_WIDTH = 1024
const SLOP_PX = 10
const OPEN_RATIO = 0.3
const CLOSE_RATIO = 0.28
const VELOCITY_PX_MS = 0.3
const MIN_FLICK_PX = 20
const CLOSE_SETTLE_MS = 240
const FALLBACK_WIDTH = 288
const LEFT_EDGE_GUARD_PX = 24
const RIGHT_EDGE_GUARD_PX = 24
const INPUT_SELECTOR =
  'input, textarea, select, [contenteditable="true"], [contenteditable=""], [data-swipe-ignore="true"], iframe, canvas'

interface Options {
  open: boolean
  disabled?: boolean
  onOpen: () => void
  onClose: () => void
}

function isInteractiveInput(el: HTMLElement | null): boolean {
  return Boolean(el?.closest(INPUT_SELECTOR))
}

function shouldIgnoreOpenStart(target: EventTarget | null, startX: number): boolean {
  if (startX < LEFT_EDGE_GUARD_PX || startX > window.innerWidth - RIGHT_EDGE_GUARD_PX) return true
  if (document.querySelector('[role="dialog"], [aria-modal="true"]')) return true
  if (window.getSelection?.()?.toString().trim()) return true
  const el = target instanceof HTMLElement ? target : null
  if (isInteractiveInput(el)) return true
  let cur = el
  while (cur && cur !== document.body && cur !== document.documentElement) {
    if (cur.scrollWidth > cur.clientWidth + 2 && cur.scrollLeft > 2) {
      const ox = window.getComputedStyle(cur).overflowX
      if (ox === 'auto' || ox === 'scroll') return true
    }
    cur = cur.parentElement
  }
  return false
}

/**
 * Mobile left-drawer animation & Doubao-style swipe gesture controller.
 * Syncs panel slide and full-bleed backdrop fade on the exact same frame, and drives
 * GPU-composited transforms directly during touchmove for zero React re-renders.
 */
export function useMobileDrawerGesture({ open, disabled = false, onOpen, onClose }: Options) {
  const [visible, setVisible] = useState(open)
  const [visualOpen, setVisualOpen] = useState(open)

  const rootRef = useRef<HTMLDivElement>(null)
  const backdropRef = useRef<HTMLDivElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  const openRef = useRef(open)
  const disabledRef = useRef(disabled)
  const onOpenRef = useRef(onOpen)
  const onCloseRef = useRef(onClose)
  const gestureHandledRef = useRef<'open' | 'close' | null>(null)
  const closeTimerRef = useRef<number | null>(null)
  const raf1Ref = useRef<number | null>(null)
  const raf2Ref = useRef<number | null>(null)

  openRef.current = open
  disabledRef.current = disabled
  onOpenRef.current = onOpen
  onCloseRef.current = onClose

  const clearTimers = useCallback(() => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current)
      closeTimerRef.current = null
    }
    if (raf1Ref.current !== null) {
      window.cancelAnimationFrame(raf1Ref.current)
      raf1Ref.current = null
    }
    if (raf2Ref.current !== null) {
      window.cancelAnimationFrame(raf2Ref.current)
      raf2Ref.current = null
    }
  }, [])

  const scheduleHide = useCallback(() => {
    clearTimers()
    const reduced = Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
    closeTimerRef.current = window.setTimeout(
      () => {
        closeTimerRef.current = null
        setVisible(false)
      },
      reduced ? 0 : CLOSE_SETTLE_MS,
    )
  }, [clearTimers])

  // Controlled open/close -> double-rAF synchronized reveal on open, smooth retract on close
  useEffect(() => {
    if ((open && gestureHandledRef.current === 'open') || (!open && gestureHandledRef.current === 'close')) {
      gestureHandledRef.current = null
      return
    }
    gestureHandledRef.current = null
    clearTimers()

    if (open) {
      setVisible(true)
      raf1Ref.current = window.requestAnimationFrame(() => {
        raf1Ref.current = null
        raf2Ref.current = window.requestAnimationFrame(() => {
          raf2Ref.current = null
          setVisualOpen(true)
        })
      })
      return clearTimers
    }

    setVisualOpen(false)
    scheduleHide()
    return clearTimers
  }, [open, clearTimers, scheduleHide])

  // Global mobile touch gesture: swipe right anywhere to open, swipe left to close
  useEffect(() => {
    let active = false
    let mode: 'open' | 'close' = 'open'
    let axis: 'none' | 'horizontal' | 'vertical' = 'none'
    let startX = 0
    let startY = 0
    let dragOriginX = 0
    let lastX = 0
    let lastTime = 0
    let vx = 0
    let drawerWidth = FALLBACK_WIDTH
    let deltaX = 0
    let progress = 0

    const detach = () => {
      document.removeEventListener('touchmove', onTouchMove)
      document.removeEventListener('touchend', onTouchEnd)
      document.removeEventListener('touchcancel', onTouchCancel)
    }

    const finishDrag = (cancelled: boolean) => {
      detach()
      if (!active) return
      active = false
      if (axis !== 'horizontal') return

      const root = rootRef.current
      const panel = panelRef.current
      const backdrop = backdropRef.current
      if (!root || !panel || !backdrop) return

      const targetOpen =
        mode === 'open'
          ? !cancelled && (progress >= OPEN_RATIO || (vx >= VELOCITY_PX_MS && deltaX > MIN_FLICK_PX))
          : cancelled || !(1 - progress >= CLOSE_RATIO || (vx <= -VELOCITY_PX_MS && deltaX < -MIN_FLICK_PX))

      root.dataset.visible = 'true'
      delete root.dataset.dragging
      delete panel.dataset.dragging
      delete backdrop.dataset.dragging
      // Commit active transition rules before releasing inline transform/opacity
      void panel.offsetWidth

      const openFlag = targetOpen ? 'true' : 'false'
      root.dataset.open = openFlag
      panel.dataset.open = openFlag
      backdrop.dataset.open = openFlag
      panel.style.transform = ''
      backdrop.style.opacity = ''

      setVisible(true)
      setVisualOpen(targetOpen)

      if (targetOpen) {
        clearTimers()
        if (!openRef.current) {
          gestureHandledRef.current = 'open'
          onOpenRef.current()
        }
      } else {
        scheduleHide()
        if (openRef.current) {
          gestureHandledRef.current = 'close'
          onCloseRef.current()
        }
      }
    }

    const onTouchMove = (e: TouchEvent) => {
      if (!active || e.touches.length !== 1) return
      const touch = e.touches[0]
      const dx = touch.clientX - startX
      const dy = touch.clientY - startY

      if (axis === 'none') {
        if (Math.hypot(dx, dy) < SLOP_PX) return
        const lockHorizontal =
          mode === 'open'
            ? dx > 0 && dx > Math.abs(dy) * 1.35
            : dx < 0 && Math.abs(dx) > Math.abs(dy) * 1.25
        if (!lockHorizontal) {
          axis = 'vertical'
          active = false
          detach()
          return
        }

        const root = rootRef.current
        const panel = panelRef.current
        const backdrop = backdropRef.current
        if (!root || !panel || !backdrop) {
          active = false
          detach()
          return
        }

        axis = 'horizontal'
        clearTimers()
        dragOriginX = touch.clientX
        lastX = touch.clientX
        lastTime = performance.now()
        vx = 0

        if (mode === 'open' && document.activeElement instanceof HTMLElement) {
          if (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'TEXTAREA') {
            document.activeElement.blur()
          }
        }

        drawerWidth = panel.offsetWidth || FALLBACK_WIDTH
        root.dataset.dragging = 'true'
        panel.dataset.dragging = 'true'
        backdrop.dataset.dragging = 'true'
      }

      if (e.cancelable) e.preventDefault()

      const now = performance.now()
      const dt = now - lastTime
      if (dt > 0) {
        vx = vx * 0.45 + ((touch.clientX - lastX) / dt) * 0.55
        lastX = touch.clientX
        lastTime = now
      }

      deltaX = touch.clientX - dragOriginX
      let translateX = 0
      if (mode === 'open') {
        const revealed = Math.max(0, Math.min(drawerWidth, deltaX))
        translateX = revealed - drawerWidth
        progress = revealed / drawerWidth
      } else {
        const shifted = Math.max(-drawerWidth, Math.min(0, deltaX))
        translateX = shifted
        progress = 1 + shifted / drawerWidth
      }

      if (panelRef.current) panelRef.current.style.transform = `translate3d(${translateX}px, 0, 0)`
      if (backdropRef.current) backdropRef.current.style.opacity = String(progress)
    }

    const onTouchEnd = () => finishDrag(false)
    const onTouchCancel = () => finishDrag(true)

    const onTouchStart = (e: TouchEvent) => {
      if (disabledRef.current || window.innerWidth >= MOBILE_MAX_WIDTH || e.touches.length !== 1) return
      const touch = e.touches[0]
      const isOpen = openRef.current
      if (isOpen) {
        if (isInteractiveInput(e.target instanceof HTMLElement ? e.target : null)) return
        mode = 'close'
      } else {
        if (shouldIgnoreOpenStart(e.target, touch.clientX)) return
        mode = 'open'
      }

      active = true
      axis = 'none'
      startX = touch.clientX
      startY = touch.clientY
      dragOriginX = touch.clientX
      lastX = touch.clientX
      lastTime = performance.now()
      vx = 0
      deltaX = 0
      progress = isOpen ? 1 : 0

      document.addEventListener('touchmove', onTouchMove, { passive: false })
      document.addEventListener('touchend', onTouchEnd, { passive: true })
      document.addEventListener('touchcancel', onTouchCancel, { passive: true })
    }

    document.addEventListener('touchstart', onTouchStart, { passive: true })
    return () => {
      document.removeEventListener('touchstart', onTouchStart)
      detach()
      clearTimers()
    }
  }, [clearTimers, scheduleHide])

  return { rootRef, backdropRef, panelRef, visible, visualOpen }
}
