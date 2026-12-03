import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Eye, Loader2, Pencil, Save, Trash2 } from 'lucide-react'
import type { SkillDetail, SkillItem } from '../../api/client'
import { MobileTopBar } from '../MobileTopBar'
import { SlidingTabs } from '../ui/SlidingTabs'

interface Props {
  detail: SkillDetail | null
  loadingDetail: boolean
  mode: 'preview' | 'edit'
  draftContent: string
  saving: boolean
  isDirty: boolean
  savedTip: string
  mobileSheet?: boolean
  onCloseMobile?: () => void
  onModeChange: (m: 'preview' | 'edit') => void
  onDraftChange: (v: string) => void
  onSave: () => void
  onRequestDelete: (sk: SkillItem) => void
}

export function SkillDetailPanel({
  detail,
  loadingDetail,
  mode,
  draftContent,
  saving,
  isDirty,
  savedTip,
  mobileSheet = false,
  onCloseMobile,
  onModeChange,
  onDraftChange,
  onSave,
  onRequestDelete,
}: Props) {
  const inner = loadingDetail ? (
    <div
      className="py-24 flex flex-col items-center justify-center gap-2 text-xs"
      style={{ color: 'var(--text-muted)' }}
    >
      <Loader2 size={20} className="animate-spin" />
      <span>正在读取技能文档…</span>
    </div>
  ) : !detail ? (
    <div
      className="py-24 px-6 text-center text-sm"
      style={{ color: 'var(--text-muted)' }}
    >
      选择一个技能查看或编辑其完整规则
    </div>
  ) : (
    <div className="min-w-0 max-w-full">
      {/* Detail toolbar */}
      <div
        className="px-4 sm:px-5 py-3.5 flex flex-wrap items-center justify-between gap-2.5"
        style={{ borderBottom: '1px solid var(--border-subtle)' }}
      >
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            {!mobileSheet && <h2 className="text-lg font-semibold truncate">{detail.name}</h2>}
            <span
              className="text-xs px-2 py-0.5 rounded-md font-mono truncate max-w-full"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
            >
              skills/{detail.id}
            </span>
          </div>
          {savedTip && (
            <div
              className="inline-flex items-center gap-1 text-xs mt-1"
              style={{ color: 'var(--success)' }}
            >
              <Check size={12} />
              <span>{savedTip}</span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <SlidingTabs<'preview' | 'edit'>
            rounded="xl"
            size="sm"
            className="!p-0.5"
            buttonClassName="!gap-1"
            value={mode}
            onChange={onModeChange}
            items={[
              { id: 'preview', label: '阅读', icon: <Eye size={13} /> },
              { id: 'edit', label: '编辑', icon: <Pencil size={13} />, testId: 'skill-edit-mode-btn' },
            ]}
          />

          {mode === 'edit' && (
            <button
              type="button"
              disabled={saving || !isDirty}
              onClick={onSave}
              data-testid="skill-save-btn"
              className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-40"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
              }}
            >
              {saving ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
              <span>保存</span>
            </button>
          )}

          {detail.id !== 'skill-forge' && (
            <button
              type="button"
              onClick={() =>
                onRequestDelete({
                  id: detail.id,
                  name: detail.name,
                  description: detail.description,
                  updated_at: detail.updated_at,
                })
              }
              title="删除技能"
              aria-label="删除技能"
              className="p-2 rounded-xl sidebar-row pressable cursor-pointer"
              style={{ color: 'var(--danger)' }}
            >
              <Trash2 size={15} />
            </button>
          )}
        </div>
      </div>

      {/* Overflow-safe Content Body */}
      <div className="p-4 sm:p-6 min-w-0 max-w-full overflow-x-hidden">
        {mode === 'preview' ? (
          <div className="md-body min-w-0 max-w-full overflow-x-hidden text-[14px]">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {detail.content.replace(/^---[\s\S]*?---\s*/, '')}
            </ReactMarkdown>
          </div>
        ) : (
          <textarea
            value={draftContent}
            onChange={(e) => onDraftChange(e.target.value)}
            rows={18}
            className="w-full max-w-full p-3.5 rounded-2xl font-mono text-[13px] leading-relaxed outline-none resize-y whitespace-pre-wrap break-words"
            style={{
              background: 'var(--bg-elevated)',
              border: '1px solid var(--border-subtle)',
              color: 'var(--text-primary)',
            }}
          />
        )}
      </div>
    </div>
  )

  if (mobileSheet) {
    return (
      <div
        data-testid="mobile-skill-detail-sheet"
        className="lg:hidden fixed inset-0 z-40 flex flex-col animate-msg-in"
        style={{ background: 'var(--bg-page)' }}
      >
        <MobileTopBar
          onBack={onCloseMobile}
          onOpenMenu={() => {}}
          title={detail?.name || '技能详情'}
        />
        <div className="chat-scroll flex-1 min-h-0 overflow-y-auto px-4 pt-2 pb-12">
          <div
            className="rounded-2xl overflow-hidden min-w-0 max-w-full"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            {inner}
          </div>
        </div>
      </div>
    )
  }

  return (
    <div
      className="lg:col-span-8 rounded-3xl overflow-hidden min-w-0 max-w-full"
      style={{
        background: 'var(--bg-surface)',
        border: '1px solid var(--border-subtle)',
        boxShadow: 'var(--shadow-sm)',
      }}
    >
      {inner}
    </div>
  )
}
