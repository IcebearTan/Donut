import {
  AlertTriangle,
  ArrowRight,
  Bell,
  CheckCircle2,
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

const MAX_VISIBLE = 4

function formatNotifyTime(ts: number): string {
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000))
  if (diffSec < 60) return '刚刚'
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`
  const d = new Date(ts)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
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
  if (items.length === 0) return null

  const visible = items.slice(0, MAX_VISIBLE)
  const overflowCount = Math.max(0, items.length - MAX_VISIBLE)

  return (
    <div
      data-testid="notification-stack"
      aria-live="polite"
      className="fixed z-50 safe-pt top-3 right-3 left-3 sm:left-auto sm:top-4 sm:right-4 sm:w-[356px] flex flex-col gap-2.5 pointer-events-none"
    >
      {items.length >= 2 && (
        <div className="flex justify-end pointer-events-auto">
          <button
            type="button"
            onClick={onDismissAll}
            data-testid="notification-dismiss-all"
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium pressable cursor-pointer backdrop-blur-xl"
            style={{
              background: 'color-mix(in srgb, var(--bg-surface) 88%, transparent)',
              border: '1px solid var(--border-strong)',
              color: 'var(--text-secondary)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <span>全部清除（{items.length}）</span>
          </button>
        </div>
      )}

      {visible.map((item) => {
        const hasAction = Boolean(item.action_route)
        return (
          <div
            key={item.id}
            data-testid={`notification-banner-${item.id}`}
            role="status"
            className="pointer-events-auto rounded-2xl p-3.5 backdrop-blur-xl animate-notify-slide-in"
            style={{
              background: 'color-mix(in srgb, var(--bg-surface) 92%, transparent)',
              border: '1px solid var(--border-strong)',
              boxShadow: 'var(--shadow-md)',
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
                    <span className="text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {formatNotifyTime(item.created_at)}
                    </span>
                    <button
                      type="button"
                      aria-label="关闭提醒"
                      onClick={() => onDismiss(item.id)}
                      className="p-1 rounded-lg sidebar-row cursor-pointer"
                      style={{ color: 'var(--text-muted)' }}
                    >
                      <X size={13} />
                    </button>
                  </div>
                </div>

                {item.body && (
                  <p
                    className="mt-1 text-[12.5px] leading-relaxed whitespace-pre-wrap break-words line-clamp-4"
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

      {overflowCount > 0 && (
        <div
          className="self-end px-2.5 py-1 rounded-full text-[11px] pointer-events-auto"
          style={{
            background: 'var(--bg-elevated)',
            color: 'var(--text-muted)',
            border: '1px solid var(--border-subtle)',
          }}
        >
          还有 {overflowCount} 条提醒待查看
        </div>
      )}
    </div>
  )
}
