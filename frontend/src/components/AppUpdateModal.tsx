import { Download, Loader2, PackageCheck, RefreshCw, ShieldAlert, Sparkles, X } from 'lucide-react'
import { EDITION_CONFIG } from '../edition'
import type { AppUpdateController } from '../hooks/useAppUpdate'
import { formatApkSize } from '../hooks/useAppUpdate'
import { BACK_PRIORITY, useBackHandler } from '../utils/nativeBridge'
import { detectClientPlatform } from '../utils/versionInfo'

interface Props {
  updater: AppUpdateController
  onToast?: (msg: string) => void
}

export function AppUpdateModal({ updater, onToast }: Props) {
  const {
    latest,
    nativeInfo,
    progress,
    closePrompt,
    startUpdate,
    installDownloaded,
    openInstallSettings,
  } = updater
  const busy = progress.state === 'downloading' || progress.state === 'verifying'
  const readyToInstall = progress.state === 'installing'

  useBackHandler(
    true,
    () => {
      if (!busy) closePrompt(false)
      return true
    },
    BACK_PRIORITY.MODAL,
  )

  if (!latest?.available || !latest.version_name) return null

  const platform = detectClientPlatform()
  const sizeText = formatApkSize(latest.size_bytes)
  const notes =
    latest.release_notes && latest.release_notes.length > 0
      ? latest.release_notes
      : ['优化原生交互体验与系统稳定性']

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="发现新版本"
      data-testid="app-update-modal"
      className="fixed inset-0 z-[70] flex items-center justify-center p-4 bg-black/45 animate-backdrop-in"
      onClick={() => !busy && closePrompt(false)}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-sm rounded-3xl p-5 sm:p-6 space-y-4 animate-modal-in"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-md)',
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div
              className="w-11 h-11 rounded-2xl flex items-center justify-center shrink-0"
              style={{
                background: 'var(--bg-elevated)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            >
              <Sparkles size={20} />
            </div>
            <div className="min-w-0">
              <h3 className="text-[16px] font-semibold tracking-tight truncate">
                发现 {EDITION_CONFIG.brandName} 新版本
              </h3>
              <p className="text-xs mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
                {platform}{' '}
                {nativeInfo ? `v${nativeInfo.versionName} → ` : ''}v{latest.version_name}
                {sizeText ? ` · ${sizeText}` : ''}
              </p>
            </div>
          </div>
          {!busy && (
            <button
              type="button"
              aria-label="关闭"
              onClick={() => closePrompt(false)}
              className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer"
              style={{ color: 'var(--text-muted)' }}
            >
              <X size={16} />
            </button>
          )}
        </div>

        <div
          className="rounded-2xl p-3.5 space-y-1.5 text-[13px] leading-relaxed"
          style={{
            background: 'var(--bg-elevated)',
            color: 'var(--text-secondary)',
          }}
        >
          <div className="text-[11.5px] font-medium" style={{ color: 'var(--text-muted)' }}>
            新版本更新内容
          </div>
          <ul className="space-y-1 list-disc pl-4">
            {notes.map((line, i) => (
              <li key={i}>{line}</li>
            ))}
          </ul>
        </div>

        {(busy || readyToInstall) && (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs" style={{ color: 'var(--text-secondary)' }}>
              <span className="inline-flex items-center gap-1.5">
                {readyToInstall ? (
                  <PackageCheck size={14} style={{ color: 'var(--success)' }} />
                ) : (
                  <Loader2 size={13} className="animate-spin" />
                )}
                {readyToInstall
                  ? '安装包已就绪，正在拉起系统安装器…'
                  : progress.state === 'verifying'
                    ? '正在校验安装包完整性…'
                    : progress.message || '正在下载更新包…'}
              </span>
              <span className="tabular-nums font-medium">
                {readyToInstall ? '100%' : `${Math.min(100, Math.max(0, progress.percent))}%`}
              </span>
            </div>
            <div
              className="h-2 rounded-full overflow-hidden"
              style={{ background: 'var(--bg-elevated)' }}
            >
              <div
                className="h-full rounded-full transition-[width] duration-150"
                style={{
                  width: readyToInstall ? '100%' : `${Math.min(100, Math.max(4, progress.percent))}%`,
                  background: readyToInstall ? 'var(--success)' : 'var(--accent)',
                }}
              />
            </div>
          </div>
        )}

        {progress.state === 'permission_required' && (
          <div
            className="rounded-2xl p-3 text-xs leading-relaxed flex items-start gap-2.5"
            style={{
              background: 'var(--bg-elevated)',
              border: '1px solid var(--border-subtle)',
              color: 'var(--text-secondary)',
            }}
          >
            <ShieldAlert size={15} className="shrink-0 mt-0.5" style={{ color: 'var(--text-primary)' }} />
            <div className="space-y-2 flex-1">
              <p>首次应用内升级需要开启「允许安装此来源的应用」，开启后返回即自动拉起安装界面。</p>
              <button
                type="button"
                onClick={openInstallSettings}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer"
                style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
              >
                前往开启安装权限
              </button>
            </div>
          </div>
        )}

        {progress.state === 'error' && (
          <div className="text-xs px-1" style={{ color: 'var(--danger)' }}>
            {progress.message || '下载更新失败，请稍后重试'}
          </div>
        )}

        <div className="flex items-center gap-2.5 pt-1">
          <button
            type="button"
            onClick={() => {
              if (busy) {
                closePrompt(false)
                onToast?.('已在后台下载新版本，完成后将自动拉起安装')
              } else {
                closePrompt(true)
              }
            }}
            className="flex-1 py-2.5 rounded-xl text-[13.5px] font-medium sidebar-row pressable cursor-pointer"
            style={{
              background: 'var(--bg-elevated)',
              color: 'var(--text-secondary)',
            }}
          >
            {busy ? '后台下载' : '稍后安装'}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (readyToInstall) {
                if (!installDownloaded()) startUpdate()
              } else {
                startUpdate()
              }
            }}
            className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 rounded-xl text-[13.5px] font-medium pressable cursor-pointer disabled:opacity-60"
            style={{
              background: 'var(--accent)',
              color: 'var(--accent-contrast)',
            }}
          >
            {busy ? (
              <Loader2 size={15} className="animate-spin" />
            ) : readyToInstall ? (
              <PackageCheck size={15} />
            ) : progress.state === 'error' ? (
              <RefreshCw size={15} />
            ) : (
              <Download size={15} />
            )}
            <span>
              {busy
                ? '下载中…'
                : readyToInstall
                  ? '立即安装'
                  : progress.state === 'error'
                    ? '重新下载'
                    : '现在安装'}
            </span>
          </button>
        </div>
      </div>
    </div>
  )
}
