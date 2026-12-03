import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertTriangle,
  ArrowRight,
  Bell,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  MessageSquareText,
  X,
} from 'lucide-react'
import type { PortalNotificationItem } from '../api/client'

interface Props {
  items: PortalNotificationItem[]
  onDismiss: (id: string) => void
  onDismissAll: () => void
  onAction: (item: PortalNotificationItem) => void
}

const COLLAPSED_VISIBLE = 2
const EXIT_ANIM_MS = 235
const SWIPE_DISMISS_PX = 68

function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && Boolean(window.matchMedia?.('(prefers-reduced-motion: reduce)').matches)
}

function formatNotifyTime(ts: number): string {
  const now = new Date()
  const d = new Date(ts)
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000))
  if (diffSec < 60) return '刚刚'
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  const sameDay =
    now.getFullYear() === d.getFullYear() &&
    now.getMonth() === d.getMonth() &&
    now.getDate() === d.getDate()
  if (sameDay) return `${hh}:${mm}`
  return `${d.getMonth() + 1}/${d.getDate()} ${hh}:${mm}`
}

function LevelIcon({ item }: { item: PortalNotificationItem }) {
  if (item.level === 'warning') {
    return <AlertTriangle size={15} style={{ color: 'var(--danger)' }} />
  }
  if (item.level === 'success') {
    return <CheckCircle2 size={15} style={{ color: 'var(--success)' }} />
  }
  if (item.action_route === '#chat') {
    return <MessageSquareText size={15} style={{ color: 'var(--text-primary)' }} />
  }
  return <Bell size={15} style={{ color: 'var(--text-primary)' }} />
}

export function NotificationStack({ items, onDismiss, onDismissAll, onAction }: Props) {
  const [expanded, setExpanded] = useState(false)
  const [renderedItems, setRenderedItems] = useState<PortalNotificationItem[]>(items)
  const [exitingDelays, setExitingDelays] = useState<Record<string, number>>({})
  const [dragState, setDragState] = useState<{ id: string; dx: number } | null>(null)
  const dragStartRef = useRef<{ id: string; x: number; y: number; locked: 'x' | 'y' | null } | null>(null)
  const exitTimersRef = useRef<Map<string, number>>(new Map())

  const scheduleRemoval = useCallback((id: string, delayMs: number) => {
    if (exitTimersRef.current.has(id)) return
    const totalMs = prefersReducedMotion() ? 0 : EXIT_ANIM_MS + delayMs
    if (totalMs <= 0) {
      setRenderedItems((prev) => prev.filter((item) => item.id !== id))
      setExitingDelays((prev) => {
        if (!(id in prev)) return prev
        const next = { ...prev }
        delete next[id]
        return next
      })
      return
    }
    setExitingDelays((prev) => (id in prev ? prev : { ...prev, [id]: delayMs }))
    const timerId = window.setTimeout(() => {
      exitTimersRef.current.delete(id)
      setRenderedItems((prev) => prev.filter((item) => item.id !== id))
      setExitingDelays((prev) => {
        if (!(id in prev)) return prev
        const next = { ...prev }
        delete next[id]
        return next
      })
    }, totalMs)
    exitTimersRef.current.set(id, timerId)
  }, [])

  // Sync incoming items while letting removed cards smoothly slide out to the right
  useEffect(() => {
    const incomingMap = new Map(items.map((item) => [item.id, item]))
    // Cancel exit timers for any re-added items
    for (const item of items) {
      const existingTimer = exitTimersRef.current.get(item.id)
      if (existingTimer !== undefined) {
        window.clearTimeout(existingTimer)
        exitTimersRef.current.delete(item.id)
        setExitingDelays((prev) => {
          if (!(item.id in prev)) return prev
          const next = { ...prev }
          delete next[item.id]
          return next
        })
      }
    }

    setRenderedItems((prev) => {
      const prevIds = new Set(prev.map((item) => item.id))
      const fresh = items.filter((item) => !prevIds.has(item.id))
      const removedIds: string[] = []
      const updated = prev
        .map((item) => {
          const incoming = incomingMap.get(item.id)
          if (incoming) return incoming
          if (!exitTimersRef.current.has(item.id)) removedIds.push(item.id)
          return item
        })
        .filter((item) => incomingMap.has(item.id) || !prefersReducedMotion())

      if (removedIds.length > 0 && !prefersReducedMotion()) {
        const stagger = removedIds.length > 1
        removedIds.forEach((id, idx) => {
          scheduleRemoval(id, stagger ? Math.min(idx * 35, 140) : 0)
        })
      }

      return [...fresh, ...updated]
    })
  }, [items, scheduleRemoval])

  useEffect(() => {
    if (items.length <= COLLAPSED_VISIBLE) {
      setExpanded(false)
    }
  }, [items.length])

  useEffect(() => {
    const timers = exitTimersRef.current
    return () => {
      timers.forEach((t) => window.clearTimeout(t))
      timers.clear()
    }
  }, [])

  const triggerDismissOne = useCallback(
    (id: string) => {
      if (exitTimersRef.current.has(id)) return
      scheduleRemoval(id, 0)
      onDismiss(id)
    },
    [onDismiss, scheduleRemoval],
  )

  const triggerDismissAll = useCallback(() => {
    const visibleNow = expanded ? renderedItems : renderedItems.slice(0, COLLAPSED_VISIBLE)
    visibleNow.forEach((item, idx) => {
      scheduleRemoval(item.id, Math.min(idx * 35, 140))
    })
    renderedItems.forEach((item) => {
      if (!visibleNow.some((v) => v.id === item.id)) {
        scheduleRemoval(item.id, 0)
      }
    })
    onDismissAll()
  }, [expanded, onDismissAll, renderedItems, scheduleRemoval])

  if (renderedItems.length === 0) return null

  const activeCount = renderedItems.filter((item) => !(item.id in exitingDelays)).length
  const allExiting = activeCount === 0
  const hasOverflow = renderedItems.length > COLLAPSED_VISIBLE
  const visible = expanded ? renderedItems : renderedItems.slice(0, COLLAPSED_VISIBLE)
  const overflowCount = Math.max(0, renderedItems.length - COLLAPSED_VISIBLE)
  const hiddenCount = Math.max(0, activeCount - COLLAPSED_VISIBLE)

  return (
    <div
      data-testid="notification-stack"
      aria-live="polite"
      className="fixed z-50 safe-pt top-3 right-3 left-3 sm:left-auto sm:top-4 sm:right-4 sm:w-[360px] flex flex-col gap-2 pointer-events-none"
    >
      {renderedItems.length >= 2 && (
        <div
          className={`flex items-center justify-end gap-1.5 ${
            allExiting ? 'animate-notify-slide-out-right pointer-events-none' : 'pointer-events-auto'
          }`}
        >
          {hasOverflow && (
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              data-testid="notification-toggle-expand"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium pressable cursor-pointer backdrop-blur-xl"
              style={{
                background: 'color-mix(in srgb, var(--bg-surface) 88%, transparent)',
                border: '1px solid var(--border-strong)',
                color: 'var(--text-secondary)',
                boxShadow: 'var(--shadow-sm)',
              }}
            >
              {expanded ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
              <span>{expanded ? '收起叠层' : `展开全部（${Math.max(activeCount, items.length)}）`}</span>
            </button>
          )}
          <button
            type="button"
            onClick={triggerDismissAll}
            data-testid="notification-dismiss-all"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium pressable cursor-pointer backdrop-blur-xl"
            style={{
              background: 'color-mix(in srgb, var(--bg-surface) 88%, transparent)',
              border: '1px solid var(--border-strong)',
              color: 'var(--text-secondary)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <span>全部清除</span>
          </button>
        </div>
      )}

      <div
        className={`flex flex-col gap-2.5 ${
          expanded ? 'max-h-[72dvh] overflow-y-auto overflow-x-hidden chat-scroll pr-0.5 pointer-events-auto' : ''
        }`}
      >
        {visible.map((item) => {
          const hasAction = Boolean(item.action_route)
          const isExiting = item.id in exitingDelays
          const exitDelay = exitingDelays[item.id] ?? 0
          const dragDx = dragState?.id === item.id ? dragState.dx : 0

          return (
            <div
              key={item.id}
              data-testid={`notification-banner-${item.id}`}
              data-exiting={isExiting ? 'true' : 'false'}
              role="status"
              onTouchStart={(e) => {
                if (isExiting || e.touches.length !== 1) return
                dragStartRef.current = {
                  id: item.id,
                  x: e.touches[0].clientX,
                  y: e.touches[0].clientY,
                  locked: null,
                }
              }}
              onTouchMove={(e) => {
                const start = dragStartRef.current
                if (!start || start.id !== item.id || isExiting || e.touches.length !== 1) return
                const dx = e.touches[0].clientX - start.x
                const dy = e.touches[0].clientY - start.y
                if (!start.locked) {
                  if (Math.abs(dx) < 8 && Math.abs(dy) < 8) return
                  start.locked = Math.abs(dx) > Math.abs(dy) ? 'x' : 'y'
                }
                if (start.locked === 'x' && dx > 0) {
                  setDragState({ id: item.id, dx })
                }
              }}
              onTouchEnd={() => {
                const start = dragStartRef.current
                dragStartRef.current = null
                if (!start || start.id !== item.id) return
                const finalDx = dragState?.id === item.id ? dragState.dx : 0
                setDragState(null)
                if (finalDx >= SWIPE_DISMISS_PX) {
                  triggerDismissOne(item.id)
                }
              }}
              onTouchCancel={() => {
                dragStartRef.current = null
                setDragState(null)
              }}
              className={`rounded-2xl p-3.5 backdrop-blur-xl ${
                isExiting
                  ? 'animate-notify-slide-out-right pointer-events-none'
                  : 'animate-notify-slide-in pointer-events-auto'
              }`}
              style={{
                background: 'color-mix(in srgb, var(--bg-surface) 92%, transparent)',
                border: '1px solid var(--border-strong)',
                boxShadow: 'var(--shadow-md)',
                animationDelay: isExiting && exitDelay > 0 ? `${exitDelay}ms` : undefined,
                ...(dragDx > 0 && !isExiting
                  ? {
                      transform: `translate3d(${dragDx}px, 0, 0)`,
                      opacity: Math.max(0.25, 1 - dragDx / 240),
                      transition: 'none',
                    }
                  : {}),
              }}
            >
              <div className="flex items-start gap-2.5">
                <div
                  className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0 mt-0.5"
                  style={{
                    background: 'var(--bg-elevated)',
                    border: '1px solid var(--border-subtle)',
                  }}
                >
                  <LevelIcon item={item} />
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-2">
                    <div
                      className="text-[13.5px] font-semibold leading-snug truncate"
                      style={{ color: 'var(--text-primary)' }}
                    >
                      {item.title}
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      <span
                        className="text-[11px] tabular-nums"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        {formatNotifyTime(item.created_at)}
                      </span>
                      <button
                        type="button"
                        aria-label="关闭提醒"
                        onClick={() => triggerDismissOne(item.id)}
                        className="p-1 rounded-lg sidebar-row cursor-pointer"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        <X size={13} />
                      </button>
                    </div>
                  </div>

                  {item.body && (
                    <p
                      className="mt-1 text-[12.5px] leading-relaxed whitespace-pre-wrap break-words line-clamp-3"
                      style={{ color: 'var(--text-secondary)' }}
                    >
                      {item.body}
                    </p>
                  )}

                  {hasAction && (
                    <div className="mt-2 flex items-center justify-end">
                      <button
                        type="button"
                        onClick={() => onAction(item)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11.5px] font-medium pressable cursor-pointer"
                        style={{
                          background: 'var(--bg-elevated)',
                          color: 'var(--text-primary)',
                          border: '1px solid var(--border-subtle)',
                        }}
                      >
                        <span>{item.action_label || '前往查看'}</span>
                        <ArrowRight size={11} />
                      </button>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )
        })}
      </div>

      {/* macOS-like stacked deck hint card when more than 2 historical notifications are waiting */}
      {hasOverflow && !expanded && overflowCount > 0 && (
        <button
          type="button"
          onClick={() => setExpanded(true)}
          data-testid="notification-expand-deck"
          className={`mx-2 -mt-1 px-3.5 py-2 rounded-2xl text-xs font-medium flex items-center justify-between pressable cursor-pointer backdrop-blur-xl ${
            allExiting ? 'animate-notify-slide-out-right pointer-events-none' : 'pointer-events-auto'
          }`}
          style={{
            background: 'color-mix(in srgb, var(--bg-elevated) 90%, transparent)',
            border: '1px solid var(--border-strong)',
            color: 'var(--text-secondary)',
            boxShadow: 'var(--shadow-sm)',
          }}
        >
          <span>还有 {hiddenCount || overflowCount} 条未读定时提醒</span>
          <span className="inline-flex items-center gap-0.5" style={{ color: 'var(--text-primary)' }}>
            <span>点击展开</span>
            <ChevronDown size={13} />
          </span>
        </button>
      )}
    </div>
  )
}
