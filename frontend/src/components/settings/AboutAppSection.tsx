import { Loader2, RefreshCw, Server, Smartphone } from 'lucide-react'
import { EDITION_CONFIG, IS_WILL } from '../../edition'
import type { AppUpdateController } from '../../hooks/useAppUpdate'
import { getClientVersionDisplay, getEditionVersionDisplay } from '../../utils/versionInfo'
import { DonutLogo } from '../DonutLogo'

interface Props {
  updater: AppUpdateController
  onToast?: (msg: string) => void
}

export function AboutAppSection({ updater, onToast }: Props) {
  const { isNative, nativeInfo, latest, hasUpdate, checking, checkForUpdate, openPrompt } = updater

  const clientVersionText = getClientVersionDisplay(nativeInfo)
  const editionVersionText = getEditionVersionDisplay()

  async function handleCheckUpdate() {
    if (checking) return
    if (!isNative) {
      onToast?.(`当前已是最新 ${editionVersionText}`)
      return
    }
    const status = await checkForUpdate(true)
    if (status === 'update') {
      openPrompt()
    } else if (status === 'latest') {
      onToast?.('当前已是最新版本')
    } else if (status === 'unavailable') {
      onToast?.('暂未发布新版客户端，当前已是最新版本')
    } else {
      onToast?.('检查更新失败，请检查网络连接')
    }
  }

  const infoRows = [
    { icon: Smartphone, label: '客户端版本', value: clientVersionText },
    { icon: Server, label: '发行版', value: editionVersionText },
  ]

  return (
    <div className="space-y-6 animate-msg-in" data-testid="settings-about-section">
      {/* Borderless Brand Identity Hero (no container card) */}
      <section className="pt-4 pb-2 flex flex-col items-center text-center gap-3">
        <DonutLogo
          className="w-20 h-20 rounded-[22px] shrink-0"
          style={{
            border: IS_WILL ? 'none' : '1px solid var(--border-subtle)',
            boxShadow: IS_WILL ? 'none' : 'var(--shadow-card)',
          }}
        />
        <div>
          <h3 className="text-[22px] font-bold tracking-tight">{EDITION_CONFIG.brandName}</h3>
          <p className="text-[13px] mt-1" style={{ color: 'var(--text-muted)' }}>
            {EDITION_CONFIG.tagline}
          </p>
        </div>
      </section>

      {/* Minimalist 2-Row Version Info Card */}
      <section
        className="rounded-2xl overflow-hidden"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-sm)',
        }}
      >
        {infoRows.map(({ icon: Icon, label, value }, idx) => (
          <div
            key={label}
            className="flex items-center justify-between gap-4 px-4 py-3.5 text-[14px]"
            style={idx > 0 ? { borderTop: '1px solid var(--border-subtle)' } : undefined}
          >
            <span
              className="inline-flex items-center gap-2.5 shrink-0"
              style={{ color: 'var(--text-secondary)' }}
            >
              <Icon size={15} className="opacity-80" />
              <span>{label}</span>
            </span>
            <span className="text-right truncate font-medium tabular-nums" style={{ color: 'var(--text-primary)' }}>
              {value}
            </span>
          </div>
        ))}
      </section>

      {/* Bottom Full-Width Check Update Action Bar */}
      <div className="pt-1">
        <button
          type="button"
          data-testid="about-check-update-btn"
          disabled={checking}
          onClick={() => void handleCheckUpdate()}
          className="w-full py-3.5 px-4 rounded-2xl text-[14.5px] font-medium inline-flex items-center justify-center gap-2 pressable cursor-pointer disabled:opacity-60"
          style={{
            background: hasUpdate ? 'var(--accent)' : 'var(--bg-surface)',
            color: hasUpdate ? 'var(--accent-contrast)' : 'var(--text-primary)',
            border: hasUpdate ? 'none' : '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-sm)',
          }}
        >
          {checking ? (
            <Loader2 size={16} className="animate-spin" />
          ) : (
            <RefreshCw size={15} />
          )}
          <span>
            {checking
              ? '正在检查更新…'
              : hasUpdate && latest?.version_name
                ? `发现新版本 v${latest.version_name} · 点击安装`
                : '检查更新'}
          </span>
        </button>
      </div>
    </div>
  )
}
