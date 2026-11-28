import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Loader2, MessageSquareQuote, Newspaper, Star, Trash2 } from 'lucide-react'
import type { BriefingIssueDetail, ChatBriefingMeta } from '../../../api/client'
import { CADENCE_LABELS, formatIssueDate } from './briefingsMeta'

const REMARK_PLUGINS = [remarkGfm]

interface Props {
  issue: BriefingIssueDetail | null
  loading: boolean
  onToggleStar: (issue: BriefingIssueDetail) => Promise<void>
  onDelete: (issueId: string) => Promise<void>
  onChatWithBriefing?: (briefing: ChatBriefingMeta) => void
}

export function BriefingReader({
  issue,
  loading,
  onToggleStar,
  onDelete,
  onChatWithBriefing,
}: Props) {
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [busy, setBusy] = useState(false)

  if (loading) {
    return (
      <div
        className="rounded-3xl p-10 flex items-center justify-center gap-2 text-xs min-h-[340px]"
        style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-muted)' }}
      >
        <Loader2 size={15} className="animate-spin" />
        <span>正在展开本期简报…</span>
      </div>
    )
  }

  if (!issue) {
    return (
      <div
        className="rounded-3xl p-10 flex flex-col items-center justify-center text-center gap-2.5 min-h-[340px]"
        style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
      >
        <span
          className="w-11 h-11 rounded-2xl flex items-center justify-center"
          style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
        >
          <Newspaper size={20} />
        </span>
        <div className="text-sm font-medium">还没有选中的简报</div>
        <p className="text-xs max-w-xs m-0" style={{ color: 'var(--text-muted)' }}>
          点击上方任意刊物的「立即出刊」，或等待定时出刊后在这里回看全部往期档案。
        </p>
      </div>
    )
  }

  const cadenceLabel = CADENCE_LABELS[issue.cadence as keyof typeof CADENCE_LABELS] || '简报'

  async function handleDelete() {
    if (!issue || busy) return
    setBusy(true)
    try {
      await onDelete(issue.id)
      setConfirmDelete(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div
      data-testid="briefing-reader"
      className="rounded-3xl p-5 sm:p-7 space-y-5 animate-msg-in"
      style={{
        background: 'var(--bg-surface)',
        border: '1px solid var(--border-subtle)',
        boxShadow: 'var(--shadow-sm)',
      }}
    >
      <header
        className="flex flex-wrap items-start justify-between gap-3 pb-4"
        style={{ borderBottom: '1px solid var(--border-subtle)' }}
      >
        <div className="space-y-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span
              className="px-2 py-0.5 rounded-full text-[11px] font-medium"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
            >
              {cadenceLabel}
            </span>
            <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {formatIssueDate(issue.created_at)}
            </span>
          </div>
          <h2 className="text-lg sm:text-xl font-semibold tracking-tight">{issue.title}</h2>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {onChatWithBriefing && (
            <button
              type="button"
              onClick={() =>
                onChatWithBriefing({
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
              }
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium pressable cursor-pointer hover:opacity-90"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              <MessageSquareQuote size={13} />
              <span>回主对话聊这期</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => void onToggleStar(issue)}
            title={issue.starred ? '取消收藏' : '收藏'}
            className="p-2 rounded-xl sidebar-row pressable cursor-pointer"
            style={{ color: issue.starred ? '#f59e0b' : 'var(--text-muted)' }}
          >
            <Star size={15} fill={issue.starred ? 'currentColor' : 'none'} />
          </button>
          {confirmDelete ? (
            <div className="inline-flex items-center gap-1">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleDelete()}
                className="px-2.5 py-1 rounded-lg text-xs font-medium cursor-pointer"
                style={{ background: 'var(--danger)', color: '#fff' }}
              >
                确认删除
              </button>
              <button
                type="button"
                onClick={() => setConfirmDelete(false)}
                className="px-2 py-1 rounded-lg text-xs cursor-pointer"
                style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
              >
                取消
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmDelete(true)}
              title="删除本期"
              className="p-2 rounded-xl sidebar-row pressable cursor-pointer"
              style={{ color: 'var(--text-muted)' }}
            >
              <Trash2 size={15} />
            </button>
          )}
        </div>
      </header>

      {issue.metrics && issue.metrics.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {issue.metrics.map((m, idx) => (
            <div
              key={`${m.label}-${idx}`}
              className="px-3 py-1.5 rounded-2xl text-xs flex items-center gap-1.5"
              style={{
                background: 'var(--bg-sidebar)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              <span style={{ color: 'var(--text-muted)' }}>{m.label}</span>
              <span className="font-semibold tabular-nums">{m.value}</span>
            </div>
          ))}
        </div>
      )}

      <article className="md-body text-[14.5px] leading-relaxed">
        <ReactMarkdown remarkPlugins={REMARK_PLUGINS}>{issue.content}</ReactMarkdown>
      </article>
    </div>
  )
}
