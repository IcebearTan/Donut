import { useState } from 'react'
import {
  CalendarDays,
  ChevronRight,
  Download,
  FolderArchive,
  Info,
  Layers,
  LogOut,
  Palette,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Users,
  type LucideIcon,
} from 'lucide-react'
import type { AnnualActivityResponse, UserProfile } from '../../api/client'
import { EDITION_CONFIG, IS_WILL } from '../../edition'
import type { AppUpdateController } from '../../hooks/useAppUpdate'
import { BACK_PRIORITY, useBackHandler } from '../../utils/nativeBridge'
import { getClientVersionDisplay } from '../../utils/versionInfo'
import type { ThemePreference } from '../../utils/theme'
import { UserAvatar } from '../BrandAssistantAvatar'
import type { SettingsSection } from '../ProfileSettingsView'

interface Props {
  user: UserProfile
  theme: ThemePreference
  activity: AnnualActivityResponse | null
  showInstallApp?: boolean
  updater: AppUpdateController
  onSelectSection: (section: SettingsSection) => void
  onNavigateVault: () => void
  onInstallApp?: () => void
  onLogout: () => void
}

interface MenuRow {
  id: string
  label: string
  subtitle?: string
  value?: string
  badge?: string
  dot?: boolean
  icon: LucideIcon
  iconBg: string
  iconColor: string
  onClick: () => void
}

function themeLabel(pref: ThemePreference): string {
  if (pref === 'light') return '浅色'
  if (pref === 'dark') return '深色'
  return '跟随系统'
}

/**
 * Mobile-native grouped-card settings hub inspired by Doubao & ChatGPT apps.
 * Replaces cramped horizontal tabs on small viewports with scannable card groups
 * that drill down into dedicated sub-pages.
 */
export function MobileSettingsHub({
  user,
  theme,
  activity,
  showInstallApp,
  updater,
  onSelectSection,
  onNavigateVault,
  onInstallApp,
  onLogout,
}: Props) {
  const [confirmLogout, setConfirmLogout] = useState(false)
  const summary = activity?.summary
  const assistantName = user.assistant_name || EDITION_CONFIG.brandName

  useBackHandler(
    confirmLogout,
    () => {
      setConfirmLogout(false)
      return true
    },
    BACK_PRIORITY.MODAL,
  )

  const versionSummary = getClientVersionDisplay(updater.nativeInfo)

  const groups: Array<{ id: string; rows: MenuRow[] }> = [
    {
      id: 'space',
      rows: [
        {
          id: 'overview',
          label: '活跃日历',
          value: summary ? `活跃 ${summary.active_days} 天` : undefined,
          icon: CalendarDays,
          iconBg: 'var(--notion-emerald-bg)',
          iconColor: 'var(--notion-emerald-text)',
          onClick: () => onSelectSection('overview'),
        },
        {
          id: 'vault',
          label: '文件仓',
          value: summary ? `${summary.vault_files_count} 个文件` : undefined,
          icon: FolderArchive,
          iconBg: 'var(--notion-blue-bg)',
          iconColor: 'var(--notion-blue-text)',
          onClick: onNavigateVault,
        },
      ],
    },
    {
      id: 'assistant',
      rows: [
        {
          id: 'assistant',
          label: '专属助手人设',
          subtitle: '定制昵称、性格、记忆与回复风格',
          value: assistantName,
          icon: Sparkles,
          iconBg: 'var(--notion-purple-bg)',
          iconColor: 'var(--notion-purple-text)',
          onClick: () => onSelectSection('assistant'),
        },
        {
          id: 'skills',
          label: '技能库与规则',
          value: summary ? `${summary.skills_count} 项` : undefined,
          icon: Layers,
          iconBg: 'var(--notion-indigo-bg)',
          iconColor: 'var(--notion-indigo-text)',
          onClick: () => onSelectSection('skills'),
        },
      ],
    },
    {
      id: 'prefs',
      rows: [
        {
          id: 'appearance',
          label: '外观与主题',
          value: themeLabel(theme),
          icon: Palette,
          iconBg: 'var(--notion-amber-bg)',
          iconColor: 'var(--notion-amber-text)',
          onClick: () => onSelectSection('appearance'),
        },
        {
          id: 'account',
          label: '账号与安全',
          icon: ShieldCheck,
          iconBg: 'var(--notion-cyan-bg)',
          iconColor: 'var(--notion-cyan-text)',
          onClick: () => onSelectSection('account'),
        },
      ],
    },
    {
      id: 'software',
      rows: [
        ...(IS_WILL && user.role === 'admin'
          ? [
              {
                id: 'users',
                label: '用户管理',
                subtitle: '活跃统计、每日额度、账号启停与公告',
                icon: Users,
                iconBg: 'var(--notion-blue-bg)',
                iconColor: 'var(--notion-blue-text)',
                onClick: () => onSelectSection('users'),
              },
              {
                id: 'beta',
                label: '内测申请审核',
                subtitle: '查看官网提交的内测资格申请',
                icon: UserCheck,
                iconBg: 'var(--notion-emerald-bg)',
                iconColor: 'var(--notion-emerald-text)',
                onClick: () => onSelectSection('beta'),
              },
            ]
          : []),
        {
          id: 'about',
          label: `关于 ${EDITION_CONFIG.brandName}`,
          value: updater.hasUpdate && updater.latest?.version_name ? undefined : versionSummary,
          badge: updater.hasUpdate && updater.latest?.version_name ? `新版本 v${updater.latest.version_name}` : undefined,
          dot: updater.hasUpdate,
          icon: Info,
          iconBg: 'var(--notion-stone-bg)',
          iconColor: 'var(--notion-stone-text)',
          onClick: () => onSelectSection('about'),
        },
        ...(showInstallApp && onInstallApp
          ? [
              {
                id: 'install',
                label: '安装到桌面',
                value: 'PWA',
                icon: Download,
                iconBg: 'var(--notion-emerald-bg)',
                iconColor: 'var(--notion-emerald-text)',
                onClick: onInstallApp,
              },
            ]
          : []),
      ],
    },
  ]

  return (
    <div className="space-y-5 animate-msg-in" data-testid="mobile-settings-hub">
      {/* Centered Hero Profile Identity (Doubao-inspired) */}
      <section className="flex flex-col items-center text-center pt-1 pb-2">
        <UserAvatar
          user={user}
          sizeClass="w-24 h-24"
          textClass="text-5xl"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-card)',
          }}
        />
        <h2 className="mt-3.5 text-[24px] font-bold tracking-tight leading-snug">{user.display_name}</h2>

        {summary && (
          <button
            type="button"
            onClick={() => onSelectSection('overview')}
            className="mt-3.5 inline-flex items-center gap-3 px-4 py-1.5 rounded-full text-[12px] pressable cursor-pointer"
            style={{
              background: 'var(--bg-surface)',
              color: 'var(--text-secondary)',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <span>{summary.year_turns} 轮对话</span>
            <span style={{ color: 'var(--border-strong)' }}>·</span>
            <span>{summary.active_days} 天活跃</span>
            <span style={{ color: 'var(--border-strong)' }}>·</span>
            <span>{summary.skills_count} 项技能</span>
          </button>
        )}
      </section>

      {/* Grouped Rounded Setting Cards (ChatGPT / Doubao style) */}
      {groups.map((group) => (
        <section
          key={group.id}
          className="rounded-2xl overflow-hidden"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-sm)',
          }}
        >
          {group.rows.map((row, idx) => {
            const Icon = row.icon
            return (
              <button
                key={row.id}
                type="button"
                data-testid={`mobile-settings-row-${row.id}`}
                onClick={row.onClick}
                className="w-full flex items-center gap-3 px-4 py-3.5 text-left sidebar-row active:opacity-80 cursor-pointer"
                style={idx > 0 ? { borderTop: '1px solid var(--border-subtle)' } : undefined}
              >
                <span
                  className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
                  style={{ background: row.iconBg, color: row.iconColor }}
                >
                  <Icon size={16} />
                </span>
                <div className="flex-1 min-w-0">
                  <div className="text-[14.5px] font-medium flex items-center gap-1.5 truncate">
                    <span className="truncate">{row.label}</span>
                    {row.dot && (
                      <span
                        className="w-1.5 h-1.5 rounded-full shrink-0"
                        style={{ background: 'var(--danger)' }}
                      />
                    )}
                  </div>
                  {row.subtitle && (
                    <div className="text-[12px] mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
                      {row.subtitle}
                    </div>
                  )}
                </div>
                {row.badge ? (
                  <span
                    className="px-2 py-0.5 rounded-full text-[11px] font-medium shrink-0"
                    style={{ background: 'var(--danger)', color: '#ffffff' }}
                  >
                    {row.badge}
                  </span>
                ) : (
                  row.value && (
                    <span className="text-[12.5px] truncate max-w-[108px] shrink-0" style={{ color: 'var(--text-muted)' }}>
                      {row.value}
                    </span>
                  )
                )}
                <ChevronRight size={16} className="shrink-0 opacity-45" />
              </button>
            )
          })}
        </section>
      ))}

      {/* Calm Logout Card */}
      <section
        className="rounded-2xl overflow-hidden"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-sm)',
        }}
      >
        {confirmLogout ? (
          <div className="p-3.5 flex items-center justify-between gap-2">
            <span className="text-[13px] pl-1" style={{ color: 'var(--text-secondary)' }}>
              确认退出当前账号？
            </span>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setConfirmLogout(false)}
                className="px-3 py-1.5 rounded-xl text-xs font-medium cursor-pointer"
                style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
              >
                取消
              </button>
              <button
                type="button"
                onClick={onLogout}
                className="px-3 py-1.5 rounded-xl text-xs font-medium cursor-pointer"
                style={{ background: 'var(--danger)', color: '#ffffff' }}
              >
                确认退出
              </button>
            </div>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setConfirmLogout(true)}
            className="w-full flex items-center justify-center gap-2 py-3.5 text-[14px] font-medium sidebar-row cursor-pointer"
            style={{ color: 'var(--danger)' }}
          >
            <LogOut size={15} />
            <span>退出登录</span>
          </button>
        )}
      </section>
    </div>
  )
}
