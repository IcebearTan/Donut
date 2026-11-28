import { useCallback, useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {
  Archive,
  ArrowUp,
  Loader2,
  MessageSquareQuote,
  Newspaper,
  Star,
  X,
} from 'lucide-react'
import { api, type BriefingIssueDetail, type ChatBriefingMeta } from '../../../api/client'
import { CADENCE_LABELS, formatIssueDate } from './briefingsMeta'

const REMARK_PLUGINS = [remarkGfm]
const CLOSE_ANIM_MS = 250

interface Props {
  issueId: string | null
  onClose: () => void
  onQuoteInChat: (briefing: ChatBriefingMeta) => void
  onQuickReply: (text: string, issueId: string) => void
  onOpenArchive: (issueId?: string) => void
  onToast?: (msg: string) => void
}

/**
 * Right-side slide-over magazine drawer with smooth slide-in (right -> left)
 * and smooth retract (left -> right) on close.
 */
export function BriefingDrawer({
  issueId,
  onClose,
  onQuoteInChat,
  onQuickReply,
  onOpenArchive,
  onToast,
}: Props) {
  const [renderedId, setRenderedId] = useState<string | null>(issueId)
  const [open, setOpen] = useState(false)
  const [issue, setIssue] = useState<BriefingIssueDetail | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [replyText, setReplyText] = useState('')
  const [starring, setStarring] = useState(false)
  const composingRef = useRef(false)
  const closeTimerRef = useRef<number | null>(null)

  const clearCloseTimer = useCallback(() => {
    if (closeTimerRef.current !== null) {
      window.clearTimeout(closeTimerRef.current)
      closeTimerRef.current = null
    }
  }, [])

  // Sync incoming issueId -> mount off-screen then slide in; null -> retract then unmount
  useEffect(() => {
    clearCloseTimer()
    if (issueId) {
      setRenderedId(issueId)
      const raf1 = window.requestAnimationFrame(() => {
        window.requestAnimationFrame(() => setOpen(true))
      })
      return () => window.cancelAnimationFrame(raf1)
    }
    setOpen(false)
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    closeTimerRef.current = window.setTimeout(
      () => {
        setRenderedId(null)
        setIssue(null)
        setError(null)
      },
      reduced ? 0 : CLOSE_ANIM_MS,
    )
    return clearCloseTimer
  }, [issueId, clearCloseTimer])

  const requestClose = useCallback(() => {
    clearCloseTimer()
    setOpen(false)
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    closeTimerRef.current = window.setTimeout(
      () => {
        onClose()
      },
      reduced ? 0 : CLOSE_ANIM_MS,
    )
  }, [clearCloseTimer, onClose])

  useEffect(() => {
    if (!renderedId) return
    let cancelled = false
    setLoading(true)
    setError(null)
    api
      .getBriefingIssue(renderedId)
      .then((res) => {
        if (!cancelled) setIssue(res.issue)
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : '加载简报失败')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [renderedId])

  useEffect(() => {
    if (!renderedId) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') requestClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [renderedId, requestClose])

  if (!renderedId) return null

  async function handleToggleStar() {
    if (!issue || starring) return
    setStarring(true)
    try {
      const res = await api.patchBriefingIssue(issue.id, { starred: !issue.starred })
      setIssue((prev) => (prev ? { ...prev, starred: res.issue.starred } : prev))
      onToast?.(res.issue.starred ? '已收藏到时光简报' : '已取消收藏')
    } catch {
      onToast?.('更新收藏状态失败')
    } finally {
      setStarring(false)
    }
  }

  function handleSendQuickReply() {
    const clean = replyText.trim()
    if (!clean || !issue) return
    onQuickReply(clean, issue.id)
    setReplyText('')
    if (window.innerWidth < 1024) requestClose()
  }

  const cadenceLabel =
    issue && (CADENCE_LABELS[issue.cadence as keyof typeof CADENCE_LABELS] || '简报')

  return (
    <>
      <div
        aria-hidden="true"
        data-open={open ? 'true' : 'false'}
        onClick={requestClose}
        className="briefing-drawer-backdrop fixed inset-0 z-[58] bg-black/25 md:hidden"
        style={{ pointerEvents: open ? 'auto' : 'none' }}
      />
      <aside
        data-testid="briefing-drawer"
        data-open={open ? 'true' : 'false'}
        className="briefing-drawer-panel fixed inset-0 md:inset-y-0 md:left-auto md:right-0 md:w-[430px] lg:w-[480px] xl:w-[540px] z-[60] flex flex-col"
        style={{
          background: 'var(--bg-surface)',
          borderLeft: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-md)',
        }}
      >
        <header
          className="shrink-0 safe-pt px-4 sm:px-5 py-3.5 flex items-center justify-between gap-2"
          style={{ borderBottom: '1px solid var(--border-subtle)' }}
        >
          <div className="flex items-center gap-2 min-w-0">
            <span
              className="w-7 h-7 rounded-xl flex items-center justify-center shrink-0"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
            >
              <Newspaper size={14} />
            </span>
            <div className="min-w-0">
              <div className="text-[13.5px] font-semibold tracking-tight truncate">
                {issue?.title || '时光简报'}
              </div>
              {issue && (
                <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
                  {cadenceLabel} · {formatIssueDate(issue.created_at)}
                </div>
              )}
            </div>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            {issue && (
              <>
                <button
                  type="button"
                  onClick={handleToggleStar}
                  disabled={starring}
                  title={issue.starred ? '取消收藏' : '收藏这期'}
                  className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer"
                  style={{ color: issue.starred ? '#f59e0b' : 'var(--text-muted)' }}
                >
                  <Star size={15} fill={issue.starred ? 'currentColor' : 'none'} />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    onQuoteInChat({
                      issue_id: issue.id,
                      stream_id: issue.stream_id,
                      stream_name: issue.stream_name,
                      cadence: issue.cadence,
                      title: issue.title,
                      period_label: issue.period_label,
                      summary: issue.summary,
                      metrics: issue.metrics,
                      file_rel: issue.file_rel,
                    })
                    if (window.innerWidth < 1024) requestClose()
                  }}
                  title="引用到主对话输入框"
                  className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  <MessageSquareQuote size={15} />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    requestClose()
                    onOpenArchive(issue.id)
                  }}
                  title="在工作台档案馆打开"
                  className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  <Archive size={15} />
                </button>
              </>
            )}
            <button
              type="button"
              data-testid="briefing-drawer-close-btn"
              onClick={requestClose}
              title="收起简报抽屉"
              className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer"
              style={{ color: 'var(--text-muted)' }}
            >
              <X size={16} />
            </button>
          </div>
        </header>

        <div className="flex-1 min-h-0 overflow-y-auto chat-scroll px-5 py-4 space-y-4">
          {loading ? (
            <div
              className="py-16 flex items-center justify-center gap-2 text-xs"
              style={{ color: 'var(--text-muted)' }}
            >
              <Loader2 size={14} className="animate-spin" />
              <span>正在展开简报…</span>
            </div>
          ) : error ? (
            <div className="py-12 text-center text-xs" style={{ color: 'var(--danger)' }}>
              {error}
            </div>
          ) : issue ? (
            <>
              {issue.metrics && issue.metrics.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {issue.metrics.map((m, idx) => (
                    <span
                      key={`${m.label}-${idx}`}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px]"
                      style={{
                        background: 'var(--bg-sidebar)',
                        border: '1px solid var(--border-subtle)',
                      }}
                    >
                      <span style={{ color: 'var(--text-muted)' }}>{m.label}</span>
                      <span className="font-semibold tabular-nums">{m.value}</span>
                    </span>
                  ))}
                </div>
              )}
              <article className="md-body text-[14.5px] leading-relaxed">
                <ReactMarkdown remarkPlugins={REMARK_PLUGINS}>{issue.content}</ReactMarkdown>
              </article>
            </>
          ) : null}
        </div>

        {issue && (
          <div
            className="shrink-0 px-4 py-3 safe-pb"
            style={{
              borderTop: '1px solid var(--border-subtle)',
              background: 'var(--bg-sidebar)',
            }}
          >
            <div
              className="flex items-center gap-2 rounded-full pl-3.5 pr-1.5 py-1.5"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-strong)',
              }}
            >
              <input
                type="text"
                value={replyText}
                onChange={(e) => setReplyText(e.target.value)}
                onCompositionStart={() => {
                  composingRef.current = true
                }}
                onCompositionEnd={() => {
                  composingRef.current = false
                }}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter') return
                  if (e.nativeEvent.isComposing || composingRef.current || e.keyCode === 229) return
                  e.preventDefault()
                  handleSendQuickReply()
                }}
                placeholder="对着这期简报直接问 Donut…"
                className="flex-1 bg-transparent outline-none text-[13px]"
                style={{ color: 'var(--text-primary)' }}
              />
              <button
                type="button"
                disabled={!replyText.trim()}
                onClick={handleSendQuickReply}
                title="发送到主对话"
                className="w-7 h-7 rounded-full flex items-center justify-center shrink-0 pressable cursor-pointer disabled:opacity-30"
                style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
              >
                <ArrowUp size={14} />
              </button>
            </div>
          </div>
        )}
      </aside>
    </>
  )
}
