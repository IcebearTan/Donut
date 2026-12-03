import { Suspense, lazy, useCallback, useEffect, useState } from 'react'
import {
  CalendarDays,
  Info,
  Layers,
  Palette,
  ShieldCheck,
  Sparkles,
  UserCheck,
  Users,
  type LucideIcon,
} from 'lucide-react'
import { api, type AnnualActivityResponse, type UserProfile } from '../api/client'
import { EDITION_CONFIG, IS_WILL } from '../edition'
import type { AppUpdateController } from '../hooks/useAppUpdate'
import { BACK_PRIORITY, useBackHandler } from '../utils/nativeBridge'
import type { ResolvedTheme, ThemePreference } from '../utils/theme'
import { SkillsView } from './SkillsView'
import { AboutAppSection } from './settings/AboutAppSection'
import { AccountSecuritySection } from './settings/AccountSecuritySection'
import { AppearanceSection } from './settings/AppearanceSection'
import { AssistantPersonaSection } from './settings/AssistantPersonaSection'
import { MobileSettingsHub } from './settings/MobileSettingsHub'
import { ProfileOverviewSection } from './settings/ProfileOverviewSection'

const WillBetaAdminSection = IS_WILL
  ? lazy(() => import('../edition/will/WillBetaAdminSection').then((m) => ({ default: m.WillBetaAdminSection })))
  : null

const WillUsersAdminSection = IS_WILL
  ? lazy(() => import('../edition/will/WillUsersAdminSection').then((m) => ({ default: m.WillUsersAdminSection })))
  : null

export type SettingsSection =
  | 'hub'
  | 'overview'
  | 'assistant'
  | 'skills'
  | 'appearance'
  | 'account'
  | 'about'
  | 'beta'
  | 'users'

type DetailSection = Exclude<SettingsSection, 'hub'>

interface Props {
  user: UserProfile
  theme: ThemePreference
  resolvedTheme: ResolvedTheme
  initialSection?: SettingsSection
  showInstallApp?: boolean
  updater: AppUpdateController
  onSectionChange?: (section: SettingsSection) => void
  onSetTheme: (pref: ThemePreference) => void
  onUserUpdated: (user: UserProfile) => void
  onNavigateVault: () => void
  onTeachInChat: () => void
  onChanged?: () => void
  onToast?: (msg: string) => void
  onInstallApp?: () => void
  onLogout: () => void
}

interface NavGroup {
  heading: string
  items: Array<{ id: DetailSection; label: string; icon: LucideIcon }>
}

const NAV_GROUPS: NavGroup[] = [
  {
    heading: '空间与足迹',
    items: [{ id: 'overview', label: '活跃日历', icon: CalendarDays }],
  },
  {
    heading: '专属助手',
    items: [
      { id: 'assistant', label: '人设与档案', icon: Sparkles },
      { id: 'skills', label: '技能库', icon: Layers },
    ],
  },
  {
    heading: '偏好与安全',
    items: [
      { id: 'appearance', label: '外观与设备', icon: Palette },
      { id: 'account', label: '账号与安全', icon: ShieldCheck },
    ],
  },
  {
    heading: '软件信息',
    items: [{ id: 'about', label: `关于 ${EDITION_CONFIG.brandName}`, icon: Info }],
  },
]

export const SETTINGS_SECTION_TITLES: Record<DetailSection, string> = {
  overview: '活跃日历',
  assistant: '专属助手人设',
  skills: '技能库与规则',
  appearance: '外观与主题',
  account: '账号与安全',
  about: `关于 ${EDITION_CONFIG.brandName}`,
  beta: '内测资格申请',
  users: '用户管理',
}

export function ProfileSettingsView({
  user,
  theme,
  resolvedTheme,
  initialSection = 'hub',
  showInstallApp,
  updater,
  onSectionChange,
  onSetTheme,
  onUserUpdated,
  onNavigateVault,
  onTeachInChat,
  onChanged,
  onToast,
  onInstallApp,
  onLogout,
}: Props) {
  const [section, setSection] = useState<SettingsSection>(initialSection)
  const [activity, setActivity] = useState<AnnualActivityResponse | null>(null)
  const [selectedYear, setSelectedYear] = useState<number | undefined>(undefined)
  const [loadingActivity, setLoadingActivity] = useState(true)

  useEffect(() => {
    setSection(initialSection)
  }, [initialSection])

  const selectSection = useCallback(
    (next: SettingsSection) => {
      setSection(next)
      onSectionChange?.(next)
    },
    [onSectionChange],
  )

  // On mobile (< lg), pressing Android Back inside a settings detail page drills back to the hub first.
  const isMobileDetail = section !== 'hub'
  useBackHandler(
    isMobileDetail,
    () => {
      if (typeof window !== 'undefined' && window.innerWidth >= 1024) return false
      selectSection('hub')
      return true
    },
    BACK_PRIORITY.SUBVIEW,
  )

  const loadActivity = useCallback(async (yr?: number) => {
    setLoadingActivity(true)
    try {
      const res = await api.getAnnualActivity(yr)
      setActivity(res)
    } catch {
      // ignore transient failures
    } finally {
      setLoadingActivity(false)
    }
  }, [])

  useEffect(() => {
    loadActivity(selectedYear)
  }, [loadActivity, selectedYear])

  const isWillAdmin = IS_WILL && user.role === 'admin'
  const navGroups: NavGroup[] = isWillAdmin
    ? [
        ...NAV_GROUPS,
        {
          heading: '站点管理',
          items: [
            { id: 'users', label: '用户管理', icon: Users },
            { id: 'beta', label: '内测申请审核', icon: UserCheck },
          ],
        },
      ]
    : NAV_GROUPS

  const desktopActive: DetailSection =
    section === 'hub' || ((section === 'beta' || section === 'users') && !isWillAdmin)
      ? 'overview'
      : section
  const containerWidth =
    desktopActive === 'skills' || desktopActive === 'users' ? 'max-w-7xl' : 'max-w-5xl'

  const renderDetailSection = (target: DetailSection) => {
    switch (target) {
      case 'overview':
        return (
          <ProfileOverviewSection
            activity={activity}
            loadingActivity={loadingActivity}
            onSelectYear={setSelectedYear}
          />
        )
      case 'assistant':
        return (
          <AssistantPersonaSection
            user={user}
            onUserUpdated={onUserUpdated}
            onToast={onToast}
          />
        )
      case 'skills':
        return (
          <div className="animate-msg-in">
            <SkillsView
              embedded
              user={user}
              onTeachInChat={onTeachInChat}
              onChanged={onChanged}
            />
          </div>
        )
      case 'appearance':
        return (
          <AppearanceSection
            theme={theme}
            resolvedTheme={resolvedTheme}
            showInstallApp={showInstallApp}
            onSetTheme={onSetTheme}
            onInstallApp={onInstallApp}
          />
        )
      case 'account':
        return (
          <AccountSecuritySection
            user={user}
            onUserUpdated={onUserUpdated}
            onToast={onToast}
            onLogout={onLogout}
          />
        )
      case 'about':
        return <AboutAppSection updater={updater} onToast={onToast} />
      case 'beta':
        if (isWillAdmin && WillBetaAdminSection) {
          return (
            <Suspense
              fallback={
                <div className="py-12 text-center text-xs" style={{ color: 'var(--text-muted)' }}>
                  正在加载内测审核面板…
                </div>
              }
            >
              <WillBetaAdminSection onToast={onToast} />
            </Suspense>
          )
        }
        return <AboutAppSection updater={updater} onToast={onToast} />
      case 'users':
        if (isWillAdmin && WillUsersAdminSection) {
          return (
            <Suspense
              fallback={
                <div className="py-12 text-center text-xs" style={{ color: 'var(--text-muted)' }}>
                  正在加载用户管理面板…
                </div>
              }
            >
              <WillUsersAdminSection currentAdminId={user.id} onToast={onToast} />
            </Suspense>
          )
        }
        return <AboutAppSection updater={updater} onToast={onToast} />
    }
  }

  return (
    <div data-testid="profile-settings-page" className="chat-scroll flex-1 min-h-0 overflow-y-auto">
      {/* Mobile (< lg): Native grouped-card Hub <-> Dedicated full-screen Detail view (header owned by MobileTopBar) */}
      <div className="lg:hidden max-w-2xl mx-auto px-4 pt-2 pb-16">
        {section === 'hub' ? (
          <MobileSettingsHub
            user={user}
            theme={theme}
            activity={activity}
            showInstallApp={showInstallApp}
            updater={updater}
            onSelectSection={selectSection}
            onNavigateVault={onNavigateVault}
            onInstallApp={onInstallApp}
            onLogout={onLogout}
          />
        ) : (
          renderDetailSection(section)
        )}
      </div>

      {/* Desktop (>= lg): Classic two-column sticky grouped sidebar + content canvas */}
      <div className={`hidden lg:block ${containerWidth} mx-auto px-8 pt-8 pb-16 transition-[max-width] duration-200`}>
        <header className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight">个人中心与设置</h1>
          <p className="text-[13.5px] mt-1" style={{ color: 'var(--text-muted)' }}>
            管理你的陪伴足迹、专属助手人设、界面外观、账号安全与软件版本
          </p>
        </header>

        <div className="grid grid-cols-[208px_minmax(0,1fr)] gap-8 items-start">
          <nav aria-label="设置导航" className="sticky top-8 space-y-5 select-none">
            {navGroups.map((group) => (
              <div key={group.heading} className="space-y-1">
                <div
                  className="px-3 pb-1 text-[11px] font-medium tracking-wider uppercase"
                  style={{ color: 'var(--text-muted)' }}
                >
                  {group.heading}
                </div>
                {group.items.map(({ id, label, icon: Icon }) => {
                  const active = desktopActive === id
                  const showUpdateDot = id === 'about' && updater.hasUpdate
                  return (
                    <button
                      key={id}
                      type="button"
                      data-testid={`settings-nav-${id}`}
                      data-active={active ? 'true' : 'false'}
                      onClick={() => selectSection(id)}
                      className="w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13.5px] font-medium text-left sidebar-row pressable cursor-pointer"
                      style={{
                        background: active ? 'var(--bg-elevated)' : 'transparent',
                        color: active ? 'var(--text-primary)' : 'var(--text-secondary)',
                      }}
                    >
                      <Icon size={15} className="shrink-0 opacity-80" />
                      <span className="truncate flex-1">{label}</span>
                      {showUpdateDot && (
                        <span
                          className="w-2 h-2 rounded-full shrink-0"
                          style={{ background: 'var(--danger)' }}
                        />
                      )}
                    </button>
                  )
                })}
              </div>
            ))}
          </nav>

          <div className="min-w-0">{renderDetailSection(desktopActive)}</div>
        </div>
      </div>
    </div>
  )
}
