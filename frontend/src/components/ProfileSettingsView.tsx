import { useCallback, useEffect, useState } from 'react'
import { CalendarDays, Layers, Palette, ShieldCheck, Sparkles, type LucideIcon } from 'lucide-react'
import { api, type AnnualActivityResponse, type UserProfile } from '../api/client'
import type { ResolvedTheme, ThemePreference } from '../utils/theme'
import { SkillsView } from './SkillsView'
import { AccountSecuritySection } from './settings/AccountSecuritySection'
import { AppearanceSection } from './settings/AppearanceSection'
import { AssistantPersonaSection } from './settings/AssistantPersonaSection'
import { ProfileOverviewSection } from './settings/ProfileOverviewSection'

export type SettingsSection = 'overview' | 'assistant' | 'skills' | 'appearance' | 'account'

interface Props {
  user: UserProfile
  theme: ThemePreference
  resolvedTheme: ResolvedTheme
  initialSection?: SettingsSection
  showInstallApp?: boolean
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
  items: Array<{ id: SettingsSection; label: string; icon: LucideIcon }>
}

const NAV_GROUPS: NavGroup[] = [
  {
    heading: '空间与足迹',
    items: [{ id: 'overview', label: '个人主页', icon: CalendarDays }],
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
]

const FLAT_NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items)

export function ProfileSettingsView({
  user,
  theme,
  resolvedTheme,
  initialSection = 'overview',
  showInstallApp,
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

  const containerWidth = section === 'skills' ? 'max-w-7xl' : 'max-w-5xl'

  return (
    <div data-testid="profile-settings-page" className="chat-scroll flex-1 min-h-0 overflow-y-auto">
      <div className={`${containerWidth} mx-auto px-4 sm:px-8 pt-6 sm:pt-8 pb-16 transition-[max-width] duration-200`}>
        {/* Page Heading */}
        <header className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight">个人中心与设置</h1>
          <p className="text-[13.5px] mt-1" style={{ color: 'var(--text-muted)' }}>
            管理你的陪伴足迹、专属助手人设、界面外观与账号安全
          </p>
        </header>

        {/* Mobile Horizontal Segmented Tabs */}
        <nav
          aria-label="设置导航"
          className="flex lg:hidden items-center gap-1.5 overflow-x-auto pb-3 mb-4"
        >
          {FLAT_NAV_ITEMS.map(({ id, label, icon: Icon }) => {
            const active = section === id
            return (
              <button
                key={id}
                type="button"
                onClick={() => selectSection(id)}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[13px] font-medium whitespace-nowrap shrink-0 pressable cursor-pointer transition-colors"
                style={{
                  background: active ? 'var(--bg-elevated)' : 'transparent',
                  border: `1px solid ${active ? 'var(--border-subtle)' : 'transparent'}`,
                  color: active ? 'var(--text-primary)' : 'var(--text-secondary)',
                }}
              >
                <Icon size={14} className="shrink-0 opacity-85" />
                <span>{label}</span>
              </button>
            )
          })}
        </nav>

        <div className="grid grid-cols-1 lg:grid-cols-[208px_minmax(0,1fr)] gap-8 items-start">
          {/* Desktop Grouped Sticky Navigation */}
          <nav
            aria-label="设置导航"
            className="hidden lg:block sticky top-8 space-y-5 select-none"
          >
            {NAV_GROUPS.map((group) => (
              <div key={group.heading} className="space-y-1">
                <div
                  className="px-3 pb-1 text-[11px] font-medium tracking-wider uppercase"
                  style={{ color: 'var(--text-muted)' }}
                >
                  {group.heading}
                </div>
                {group.items.map(({ id, label, icon: Icon }) => {
                  const active = section === id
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
                      <span className="truncate">{label}</span>
                    </button>
                  )
                })}
              </div>
            ))}
          </nav>

          {/* Main Section Canvas */}
          <div className="min-w-0">
            {section === 'overview' && (
              <ProfileOverviewSection
                user={user}
                activity={activity}
                loadingActivity={loadingActivity}
                onSelectYear={setSelectedYear}
                onOpenAssistant={() => selectSection('assistant')}
                onOpenSkills={() => selectSection('skills')}
                onNavigateVault={onNavigateVault}
                onOpenChat={onTeachInChat}
              />
            )}

            {section === 'assistant' && (
              <AssistantPersonaSection
                user={user}
                onUserUpdated={onUserUpdated}
                onToast={onToast}
              />
            )}

            {section === 'skills' && (
              <div className="animate-msg-in">
                <SkillsView
                  embedded
                  user={user}
                  onTeachInChat={onTeachInChat}
                  onChanged={onChanged}
                />
              </div>
            )}

            {section === 'appearance' && (
              <AppearanceSection
                theme={theme}
                resolvedTheme={resolvedTheme}
                showInstallApp={showInstallApp}
                onSetTheme={onSetTheme}
                onInstallApp={onInstallApp}
              />
            )}

            {section === 'account' && (
              <AccountSecuritySection
                user={user}
                onUserUpdated={onUserUpdated}
                onToast={onToast}
                onLogout={onLogout}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
