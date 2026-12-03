import { Download, Sparkles, X } from 'lucide-react'
import { EDITION_CONFIG } from '../edition'
import type { AppUpdateController } from '../hooks/useAppUpdate'
import { formatApkSize } from '../hooks/useAppUpdate'

interface Props {
  updater: AppUpdateController
  onStartBackgroundUpdate: () => void
}

/**
 * Unobtrusive bottom floating bubble shown when a newer native APK is detected on startup.
 * Asks the user whether to update; accepting triggers background download with a toast hint.
 */
export function AppUpdateBanner({ updater, onStartBackgroundUpdate }: Props) {
  const { latest, bannerOpen, dismissBanner, openPrompt } = updater

  if (!bannerOpen || !latest?.available || !latest.version_name) return null

  const sizeText = formatApkSize(latest.size_bytes)
  const summaryNote = latest.release_notes?.[0] || `是否立即更新 ${EDITION_CONFIG.brandName}？`

  return (
    <div
      role="status"
      aria-live="polite"
      data-testid="app-update-bubble"
      className="fixed inset-x-3 sm:inset-x-auto sm:right-5 sm:w-[376px] bottom-[max(1rem,env(safe-area-inset-bottom,0px))] z-[65] animate-pop-up"
    >
      <div
        className="rounded-2xl p-3.5 flex items-center gap-3"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-strong)',
          boxShadow: 'var(--shadow-md)',
        }}
      >
        <button
          type="button"
          onClick={openPrompt}
          className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 pressable cursor-pointer"
          style={{
            background: 'var(--bg-elevated)',
            color: 'var(--text-primary)',
          }}
          aria-label="查看更新详情"
        >
          <Sparkles size={18} />
        </button>

        <button
          type="button"
          onClick={openPrompt}
          className="flex-1 min-w-0 text-left cursor-pointer"
        >
          <div className="text-[13.5px] font-semibold tracking-tight truncate">
            发现新版本 v{latest.version_name}
            {sizeText ? (
              <span className="ml-1.5 text-[11px] font-normal" style={{ color: 'var(--text-muted)' }}>
                {sizeText}
              </span>
            ) : null}
          </div>
          <div className="text-[12px] mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
            {summaryNote}
          </div>
        </button>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            data-testid="app-update-bubble-accept"
            onClick={onStartBackgroundUpdate}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full text-xs font-medium pressable cursor-pointer"
            style={{
              background: 'var(--accent)',
              color: 'var(--accent-contrast)',
            }}
          >
            <Download size={12.5} />
            <span>更新</span>
          </button>

          <button
            type="button"
            data-testid="app-update-bubble-dismiss"
            onClick={() => dismissBanner(true)}
            aria-label="暂不更新"
            className="w-7 h-7 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            <X size={14} />
          </button>
        </div>
      </div>
    </div>
  )
}
