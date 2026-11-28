import type { ReactNode } from 'react'
import { AlertCircle, Loader2, RotateCcw, Save } from 'lucide-react'

export function SectionHeader({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3 pb-1">
      <div className="min-w-0">
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        {description && (
          <p className="text-[13px] mt-0.5 leading-relaxed" style={{ color: 'var(--text-muted)' }}>
            {description}
          </p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </header>
  )
}

export function SettingsCard({
  title,
  description,
  action,
  tone = 'surface',
  className = '',
  children,
}: {
  title?: string
  description?: string
  action?: ReactNode
  tone?: 'surface' | 'subtle' | 'danger'
  className?: string
  children: ReactNode
}) {
  const bg = tone === 'subtle' ? 'var(--bg-sidebar)' : 'var(--bg-surface)'
  const borderColor =
    tone === 'danger'
      ? 'color-mix(in srgb, var(--danger) 28%, var(--border-subtle))'
      : 'var(--border-subtle)'

  return (
    <section
      className={`rounded-2xl p-5 sm:p-6 space-y-4 ${className}`}
      style={{
        background: bg,
        border: `1px solid ${borderColor}`,
        boxShadow: tone === 'surface' ? 'var(--shadow-card)' : 'none',
      }}
    >
      {(title || description || action) && (
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            {title && <h3 className="text-[15px] font-semibold tracking-tight">{title}</h3>}
            {description && (
              <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--text-muted)' }}>
                {description}
              </p>
            )}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </div>
      )}
      {children}
    </section>
  )
}

export function InlineErrorBanner({ message }: { message: string }) {
  if (!message) return null
  return (
    <div
      role="alert"
      className="flex items-center gap-2 px-3.5 py-2.5 rounded-xl text-xs font-medium animate-msg-in"
      style={{
        background: 'color-mix(in srgb, var(--danger) 9%, var(--bg-surface))',
        border: '1px solid color-mix(in srgb, var(--danger) 28%, transparent)',
        color: 'var(--danger)',
      }}
    >
      <AlertCircle size={14} className="shrink-0" />
      <span>{message}</span>
    </div>
  )
}

export function StickySaveBar({
  visible,
  saving,
  label = '有未保存的更改',
  saveLabel = '保存更改',
  saveTestId,
  onReset,
  onSave,
}: {
  visible: boolean
  saving: boolean
  label?: string
  saveLabel?: string
  saveTestId?: string
  onReset: () => void
  onSave?: () => void
}) {
  if (!visible) return null
  return (
    <div className="sticky bottom-4 z-20 pt-2 animate-pop-up">
      <div
        className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 rounded-2xl"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-strong)',
          boxShadow: 'var(--shadow-md)',
        }}
      >
        <div className="flex items-center gap-2 text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
          <span className="w-2 h-2 rounded-full shrink-0" style={{ background: '#f59e0b' }} />
          <span>{label}</span>
        </div>
        <div className="flex items-center gap-2 ml-auto">
          <button
            type="button"
            disabled={saving}
            onClick={onReset}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium sidebar-row pressable cursor-pointer disabled:opacity-45"
            style={{
              background: 'var(--bg-elevated)',
              color: 'var(--text-secondary)',
            }}
          >
            <RotateCcw size={13} />
            <span>还原</span>
          </button>
          <button
            type={onSave ? 'button' : 'submit'}
            disabled={saving}
            data-testid={saveTestId}
            onClick={onSave}
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-45"
            style={{
              background: 'var(--accent)',
              color: 'var(--accent-contrast)',
            }}
          >
            {saving ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
            <span>{saving ? '保存中…' : saveLabel}</span>
          </button>
        </div>
      </div>
    </div>
  )
}
