import { Check, CheckCircle2, Download, Monitor, Moon, Smartphone, Sun } from 'lucide-react'
import type { ResolvedTheme, ThemePreference } from '../../utils/theme'
import { SectionHeader, SettingsCard } from './SettingsPrimitives'

interface Props {
  theme: ThemePreference
  resolvedTheme: ResolvedTheme
  showInstallApp?: boolean
  onSetTheme: (pref: ThemePreference) => void
  onInstallApp?: () => void
}

const THEME_CARDS: Array<{
  id: ThemePreference
  title: string
  desc: string
  icon: typeof Sun
}> = [
  {
    id: 'light',
    title: '极简浅色',
    desc: '柔和纸感留白，适合白天阅读与书写',
    icon: Sun,
  },
  {
    id: 'dark',
    title: '极简深色',
    desc: '低眩光暖炭灰，适合夜间专注与护眼',
    icon: Moon,
  },
  {
    id: 'system',
    title: '跟随系统',
    desc: '随操作系统明暗模式自动平滑切换',
    icon: Monitor,
  },
]

function ThemePreviewThumbnail({ id }: { id: ThemePreference }) {
  if (id === 'system') {
    return (
      <div
        className="h-24 rounded-xl overflow-hidden grid grid-cols-2 border"
        style={{ borderColor: 'var(--border-subtle)' }}
      >
        {/* Light half */}
        <div className="flex h-full" style={{ background: '#ffffff' }}>
          <div className="w-1/3 h-full" style={{ background: '#f5f5f3' }} />
          <div className="flex-1 p-2.5 flex flex-col justify-center gap-1.5">
            <div className="w-4/5 h-2.5 rounded-full" style={{ background: '#efefec' }} />
            <div className="w-2/3 h-2.5 rounded-full self-end" style={{ background: '#202024' }} />
          </div>
        </div>
        {/* Dark half */}
        <div
          className="flex h-full border-l"
          style={{ background: '#212121', borderColor: 'rgba(128,128,128,0.22)' }}
        >
          <div className="w-1/3 h-full" style={{ background: '#171717' }} />
          <div className="flex-1 p-2.5 flex flex-col justify-center gap-1.5">
            <div className="w-4/5 h-2.5 rounded-full" style={{ background: '#2e2e32' }} />
            <div className="w-2/3 h-2.5 rounded-full self-end" style={{ background: '#eae8e3' }} />
          </div>
        </div>
      </div>
    )
  }

  const isLight = id === 'light'
  return (
    <div
      className="h-24 rounded-xl overflow-hidden flex border"
      style={{
        background: isLight ? '#ffffff' : '#212121',
        borderColor: 'var(--border-subtle)',
      }}
    >
      <div className="w-1/4 h-full" style={{ background: isLight ? '#f7f7f5' : '#171717' }} />
      <div className="flex-1 p-3 flex flex-col justify-center gap-2">
        <div
          className="w-2/3 h-2.5 rounded-full"
          style={{ background: isLight ? '#f1f1ed' : '#2c2c30' }}
        />
        <div
          className="w-1/2 h-2.5 rounded-full self-end"
          style={{ background: isLight ? '#202024' : '#eae8e3' }}
        />
        <div
          className="w-3/5 h-2.5 rounded-full"
          style={{ background: isLight ? '#f1f1ed' : '#2c2c30' }}
        />
      </div>
    </div>
  )
}

export function AppearanceSection({
  theme,
  resolvedTheme,
  showInstallApp,
  onSetTheme,
  onInstallApp,
}: Props) {
  return (
    <div className="space-y-5 animate-msg-in">
      <div className="hidden lg:block">
        <SectionHeader
          title="外观与设备"
          description="选择最舒适的阅读外观，或将 Donut 安装到设备主屏幕获得独立窗口体验"
        />
      </div>

      <SettingsCard
        title="界面主题"
        description={
          theme === 'system'
            ? `已开启自动跟随，当前系统处于${resolvedTheme === 'dark' ? '深色' : '浅色'}外观`
            : '切换后的主题偏好会保存在当前设备浏览器中'
        }
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {THEME_CARDS.map(({ id, title, desc, icon: Icon }) => {
            const active = theme === id
            return (
              <button
                key={id}
                type="button"
                data-testid={`appearance-theme-${id}`}
                onClick={() => onSetTheme(id)}
                className="p-3.5 rounded-2xl text-left space-y-3 pressable cursor-pointer transition-all"
                style={{
                  background: active ? 'var(--bg-surface)' : 'var(--bg-sidebar)',
                  border: `1.5px solid ${active ? 'var(--accent)' : 'var(--border-subtle)'}`,
                  boxShadow: active ? 'var(--shadow-sm)' : 'none',
                }}
              >
                <ThemePreviewThumbnail id={id} />
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-[13.5px] font-semibold flex items-center gap-1.5">
                      <Icon size={13} style={{ color: 'var(--text-secondary)' }} />
                      <span>{title}</span>
                    </div>
                    <p className="text-[11.5px] mt-1 leading-relaxed" style={{ color: 'var(--text-muted)' }}>
                      {desc}
                    </p>
                  </div>
                  {active && (
                    <span
                      className="w-5 h-5 rounded-full flex items-center justify-center shrink-0 mt-0.5"
                      style={{
                        background: 'var(--accent)',
                        color: 'var(--accent-contrast)',
                      }}
                    >
                      <Check size={12} strokeWidth={2.5} />
                    </span>
                  )}
                </div>
              </button>
            )
          })}
        </div>
      </SettingsCard>

      {/* PWA / Device Mode Card */}
      <SettingsCard
        title="独立应用模式（PWA）"
        description="安装到手机或桌面后，将以无地址栏的全屏独立窗口运行"
      >
        {showInstallApp && onInstallApp ? (
          <div
            className="p-4 rounded-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4"
            style={{
              background: 'var(--bg-sidebar)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <div className="flex items-center gap-3 min-w-0">
              <span
                className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
                style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
              >
                <Smartphone size={17} style={{ color: 'var(--text-secondary)' }} />
              </span>
              <div className="min-w-0">
                <div className="text-[13.5px] font-medium">尚未安装为独立应用</div>
                <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                  支持 iOS Safari、安卓/鸿蒙浏览器与桌面端 Chrome / Edge
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onInstallApp}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer shrink-0 self-start sm:self-auto"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
              }}
            >
              <Download size={13} />
              <span>查看安装引导</span>
            </button>
          </div>
        ) : (
          <div
            className="p-4 rounded-xl flex items-center gap-3"
            style={{
              background: 'var(--bg-sidebar)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <CheckCircle2 size={18} className="shrink-0" style={{ color: 'var(--success)' }} />
            <div className="min-w-0">
              <div className="text-[13.5px] font-medium">当前正以独立应用模式运行</div>
              <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                已启用原生级全屏窗口与快捷启动图标
              </p>
            </div>
          </div>
        )}
      </SettingsCard>
    </div>
  )
}
