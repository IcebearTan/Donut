import {
  CheckCircle2,
  Download,
  Globe,
  Loader2,
  RefreshCw,
  Server,
  Smartphone,
  Sparkles,
} from 'lucide-react'
import { EDITION_CONFIG, IS_WILL } from '../../edition'
import type { AppUpdateController } from '../../hooks/useAppUpdate'
import { formatApkSize } from '../../hooks/useAppUpdate'
import { PORTAL_WEB_VERSION } from '../../utils/nativeBridge'
import { SectionHeader, SettingsCard } from './SettingsPrimitives'
import { DonutLogo } from '../DonutLogo'

interface Props {
  updater: AppUpdateController
  onToast?: (msg: string) => void
}

function detectRuntimeLabel(isNative: boolean): string {
  if (isNative) return 'Android 原生应用'
  if (
    typeof window !== 'undefined' &&
    (window.matchMedia?.('(display-mode: standalone)').matches ||
      Boolean((window.navigator as { standalone?: boolean }).standalone))
  ) {
    return 'PWA 桌面应用'
  }
  return 'Web 浏览器'
}

export function AboutAppSection({ updater, onToast }: Props) {
  const { isNative, nativeInfo, latest, hasUpdate, checking, checkForUpdate, openPrompt } = updater
  const runtimeLabel = detectRuntimeLabel(isNative)

  const nativeVersionText = nativeInfo
    ? `v${nativeInfo.versionName} (${nativeInfo.versionCode})`
    : isNative
      ? '已安装旧版原生壳'
      : 'Web 在线实时版'

  const originText = typeof window !== 'undefined' ? window.location.origin : ''
  const editionLabel = IS_WILL ? 'Will · 校园多用户工作台' : 'Donut · 个人云双人空间'

  async function handleManualCheck() {
    const status = await checkForUpdate(true)
    if (status === 'update') {
      openPrompt()
    } else if (status === 'latest') {
      onToast?.('当前已是最新版本')
    } else if (status === 'unavailable') {
      onToast?.('服务端暂未发布新版 APK，当前 Web 已为最新')
    } else {
      onToast?.('检查更新失败，请检查网络连接')
    }
  }

  const infoRows = [
    { icon: Smartphone, label: '运行形态', value: runtimeLabel },
    { icon: Sparkles, label: '客户端版本', value: nativeVersionText },
    { icon: Globe, label: 'Web 界面版本', value: `Web ${PORTAL_WEB_VERSION}` },
    { icon: Server, label: '发行版', value: editionLabel },
  ]

  return (
    <div className="space-y-5 animate-msg-in" data-testid="settings-about-section">
      <div className="hidden lg:block">
        <SectionHeader
          title={`关于 ${EDITION_CONFIG.brandName}`}
          description="查看当前软件版本、运行环境与原生安装包更新状态"
        />
      </div>

      {/* Brand Identity Card */}
      <SettingsCard className="p-6 flex flex-col items-center text-center gap-3">
        <DonutLogo
          className="w-16 h-16 rounded-2xl shrink-0"
          style={{
            border: IS_WILL ? 'none' : '1px solid var(--border-subtle)',
            boxShadow: IS_WILL ? 'none' : 'var(--shadow-sm)',
          }}
        />
        <div>
          <h3 className="text-lg font-semibold tracking-tight">{EDITION_CONFIG.brandName}</h3>
          <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            {EDITION_CONFIG.tagline}
          </p>
        </div>
        <div className="flex items-center justify-center flex-wrap gap-2 pt-0.5">
          <span
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium"
            style={{
              background: 'var(--bg-elevated)',
              color: 'var(--text-primary)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            {nativeVersionText}
          </span>
          <span
            className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs"
            style={{
              background: 'var(--bg-sidebar)',
              color: 'var(--text-secondary)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            Web {PORTAL_WEB_VERSION}
          </span>
        </div>
      </SettingsCard>

      {/* Update Action Card */}
      <SettingsCard className="p-5 space-y-3">
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <div className="text-[14px] font-medium flex items-center gap-2">
              <span>软件更新</span>
              {hasUpdate && latest?.version_name && (
                <span
                  className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium"
                  style={{ background: 'var(--danger)', color: '#ffffff' }}
                >
                  新版本 v{latest.version_name}
                </span>
              )}
            </div>
            <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
              {isNative
                ? hasUpdate && latest?.version_name
                  ? `发现新版原生壳 v${latest.version_name}${latest.size_bytes ? `（${formatApkSize(latest.size_bytes)}）` : ''}，支持应用内一键覆盖升级`
                  : '页面功能随云端自动热更新，原生壳支持在此一键检查升级'
                : '网页与桌面 PWA 会自动同步最新线上版本，无需手动安装'}
            </p>
          </div>

          {isNative ? (
            hasUpdate ? (
              <button
                type="button"
                data-testid="about-open-update-btn"
                onClick={openPrompt}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium shrink-0 pressable cursor-pointer"
                style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
              >
                <Download size={14} />
                <span>立即更新</span>
              </button>
            ) : (
              <button
                type="button"
                data-testid="about-check-update-btn"
                disabled={checking}
                onClick={() => void handleManualCheck()}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium shrink-0 sidebar-row pressable cursor-pointer disabled:opacity-50"
                style={{
                  background: 'var(--bg-elevated)',
                  color: 'var(--text-primary)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                {checking ? <Loader2 size={14} className="animate-spin" /> : <RefreshCw size={14} />}
                <span>{checking ? '检查中…' : '检查更新'}</span>
              </button>
            )
          ) : (
            <span
              className="inline-flex items-center gap-1 text-xs shrink-0"
              style={{ color: 'var(--success)' }}
            >
              <CheckCircle2 size={14} />
              <span>实时同步</span>
            </span>
          )}
        </div>

        {latest?.available && latest.release_notes && latest.release_notes.length > 0 && (
          <div
            className="rounded-xl p-3 text-xs space-y-1"
            style={{
              background: 'var(--bg-sidebar)',
              border: '1px solid var(--border-subtle)',
              color: 'var(--text-secondary)',
            }}
          >
            <div className="font-medium" style={{ color: 'var(--text-primary)' }}>
              最新原生壳 v{latest.version_name} 更新内容
            </div>
            <ul className="list-disc pl-4 space-y-0.5">
              {latest.release_notes.map((note, idx) => (
                <li key={idx}>{note}</li>
              ))}
            </ul>
          </div>
        )}
      </SettingsCard>

      {/* Runtime Details */}
      <SettingsCard className="overflow-hidden">
        {infoRows.map(({ icon: Icon, label, value }, idx) => (
          <div
            key={label}
            className="flex items-center justify-between gap-4 px-4 py-3.5 text-[13.5px]"
            style={idx > 0 ? { borderTop: '1px solid var(--border-subtle)' } : undefined}
          >
            <span className="inline-flex items-center gap-2.5 shrink-0" style={{ color: 'var(--text-secondary)' }}>
              <Icon size={15} className="opacity-80" />
              <span>{label}</span>
            </span>
            <span className="text-right truncate font-medium" style={{ color: 'var(--text-primary)' }}>
              {value}
            </span>
          </div>
        ))}
        {originText && (
          <div
            className="flex items-center justify-between gap-4 px-4 py-3.5 text-[13px]"
            style={{ borderTop: '1px solid var(--border-subtle)' }}
          >
            <span style={{ color: 'var(--text-secondary)' }}>服务端节点</span>
            <span className="truncate font-mono text-xs" style={{ color: 'var(--text-muted)' }}>
              {originText}
            </span>
          </div>
        )}
      </SettingsCard>
    </div>
  )
}
