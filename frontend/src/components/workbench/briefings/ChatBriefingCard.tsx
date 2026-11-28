import { memo } from 'react'
import { Archive, BookOpen, MessageSquareQuote, Newspaper } from 'lucide-react'
import type { ChatBriefingMeta } from '../../../api/client'
import { CADENCE_LABELS } from './briefingsMeta'

interface Props {
  briefing: ChatBriefingMeta
  onOpenDrawer: (issueId: string) => void
  onQuoteBriefing?: (briefing: ChatBriefingMeta) => void
  onOpenArchive?: () => void
}

/**
 * Compact foldable card rendered inside Main Chat for 时光简报 deliveries.
 * Keeps Main Chat calm and readable while giving 0-click overview + 1-click slide-over full read.
 */
export const ChatBriefingCard = memo(function ChatBriefingCard({
  briefing,
  onOpenDrawer,
  onQuoteBriefing,
  onOpenArchive,
}: Props) {
  const cadenceLabel = CADENCE_LABELS[briefing.cadence as keyof typeof CADENCE_LABELS] || '简报'
  const metrics = (briefing.metrics || []).slice(0, 4)

  return (
    <div className="flex flex-col items-start max-w-3xl w-full mx-auto animate-asst-arrive">
      <div
        data-testid="chat-briefing-card"
        className="w-full max-w-[94%] sm:max-w-[540px] rounded-2xl p-4 space-y-3"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-strong)',
          boxShadow: 'var(--shadow-bubble)',
        }}
      >
        <div className="flex items-start justify-between gap-2.5">
          <div className="flex items-center gap-2.5 min-w-0">
            <span
              className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
              style={{
                background: 'var(--bg-elevated)',
                color: 'var(--text-primary)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              <Newspaper size={15} />
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span
                  className="px-1.5 py-0.5 rounded-md text-[10.5px] font-medium shrink-0"
                  style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                >
                  {cadenceLabel}
                </span>
                <span className="text-[13.5px] font-semibold tracking-tight truncate">
                  {briefing.title}
                </span>
              </div>
              <div className="text-[11px] mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
                时光简报 · {briefing.period_label}
              </div>
            </div>
          </div>
          {onOpenArchive && (
            <button
              type="button"
              onClick={onOpenArchive}
              title="前往时光简报档案馆"
              className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer shrink-0"
              style={{ color: 'var(--text-muted)' }}
            >
              <Archive size={14} />
            </button>
          )}
        </div>

        {metrics.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {metrics.map((m, idx) => (
              <span
                key={`${m.label}-${idx}`}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px]"
                style={{
                  background: 'var(--bg-sidebar)',
                  border: '1px solid var(--border-subtle)',
                  color: 'var(--text-secondary)',
                }}
              >
                <span style={{ color: 'var(--text-muted)' }}>{m.label}</span>
                <span className="font-medium tabular-nums" style={{ color: 'var(--text-primary)' }}>
                  {m.value}
                </span>
              </span>
            ))}
          </div>
        )}

        {briefing.summary && (
          <p
            className="text-[13px] leading-relaxed line-clamp-3 m-0"
            style={{ color: 'var(--text-secondary)' }}
          >
            {briefing.summary}
          </p>
        )}

        <div
          className="flex flex-wrap items-center justify-between gap-2 pt-2.5"
          style={{ borderTop: '1px solid var(--border-subtle)' }}
        >
          <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
            直接发消息即可就本期追问
          </span>
          <div className="flex items-center gap-1.5">
            {onQuoteBriefing && (
              <button
                type="button"
                onClick={() => onQuoteBriefing(briefing)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full text-[11.5px] font-medium sidebar-row pressable cursor-pointer"
                style={{
                  background: 'var(--bg-elevated)',
                  color: 'var(--text-secondary)',
                }}
              >
                <MessageSquareQuote size={12} />
                <span>引用追问</span>
              </button>
            )}
            <button
              type="button"
              data-testid="chat-briefing-expand-btn"
              onClick={() => onOpenDrawer(briefing.issue_id)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[11.5px] font-medium pressable cursor-pointer hover:opacity-90"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
              }}
            >
              <BookOpen size={12} />
              <span>展开全文</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
})
