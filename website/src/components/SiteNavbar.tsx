import { useEffect, useState } from 'react'
import { ArrowUpRight, Menu, Monitor, Moon, Sparkles, Sun, X } from 'lucide-react'
import { WILL_APP_URL } from '../lib/api'
import type { ResolvedTheme, ThemePreference } from '../lib/theme'

interface Props {
  themePreference: ThemePreference
  resolvedTheme: ResolvedTheme
  onSetTheme: (pref: ThemePreference) => void
  onOpenApply: () => void
}

const NAV_LINKS = [
  { href: '#showcase', label: '交互体验' },
  { href: '#features', label: '核心能力' },
  { href: '#download', label: '多端下载' },
  { href: '#security', label: '隐私架构' },
  { href: '#faq', label: '常见问题' },
]

export function SiteNavbar({ themePreference, resolvedTheme, onSetTheme, onOpenApply }: Props) {
  const [scrolled, setScrolled] = useState(false)
  const [mobileOpen, setMobileOpen] = useState(false)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  function cycleTheme() {
    const order: ThemePreference[] = ['light', 'dark', 'system']
    const idx = order.indexOf(themePreference)
    onSetTheme(order[(idx + 1) % order.length])
  }

  const ThemeIcon =
    themePreference === 'system' ? Monitor : resolvedTheme === 'dark' ? Moon : Sun
  const themeLabel =
    themePreference === 'system' ? '跟随系统' : resolvedTheme === 'dark' ? '深色模式' : '浅色模式'

  return (
    <header
      className="fixed top-0 inset-x-0 z-40 transition-all duration-300"
      style={{
        background: scrolled ? 'var(--nav-glass)' : 'transparent',
        backdropFilter: scrolled ? 'blur(18px) saturate(1.4)' : 'none',
        WebkitBackdropFilter: scrolled ? 'blur(18px) saturate(1.4)' : 'none',
        borderBottom: scrolled ? '1px solid var(--border-subtle)' : '1px solid transparent',
      }}
    >
      <div className="max-w-6xl mx-auto px-5 sm:px-8 h-16 flex items-center justify-between gap-4">
        {/* Brand */}
        <a href="#top" className="flex items-center gap-2.5 shrink-0 group">
          <img
            src="/brand/app-icon.svg"
            alt="Will"
            className="w-8 h-8 rounded-[10px] transition-transform duration-300 group-hover:scale-105"
            style={{ border: '1px solid var(--border-subtle)', boxShadow: 'var(--shadow-sm)' }}
          />
          <span className="text-[17px] font-semibold tracking-tight" style={{ color: 'var(--text-primary)' }}>
            Will
          </span>
          <span
            className="hidden sm:inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
          >
            Beta
          </span>
        </a>

        {/* Desktop Nav */}
        <nav aria-label="主导航" className="hidden md:flex items-center gap-1">
          {NAV_LINKS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className="px-3.5 py-1.5 rounded-xl text-[13.5px] font-medium transition-colors hover:bg-[var(--bg-hover)]"
              style={{ color: 'var(--text-secondary)' }}
            >
              {item.label}
            </a>
          ))}
        </nav>

        {/* Actions */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={cycleTheme}
            title={`当前：${themeLabel}（点击切换）`}
            aria-label={`切换主题，当前为${themeLabel}`}
            className="w-9 h-9 rounded-xl inline-flex items-center justify-center pressable cursor-pointer hover:bg-[var(--bg-hover)]"
            style={{ color: 'var(--text-secondary)', border: '1px solid var(--border-subtle)' }}
          >
            <ThemeIcon size={16} />
          </button>

          <a
            href={WILL_APP_URL}
            className="hidden sm:inline-flex items-center gap-1 px-3.5 h-9 rounded-xl text-[13px] font-medium pressable hover:bg-[var(--bg-hover)]"
            style={{ color: 'var(--text-primary)', border: '1px solid var(--border-subtle)' }}
          >
            <span>进入工作台</span>
            <ArrowUpRight size={14} className="opacity-70" />
          </a>

          <button
            type="button"
            onClick={onOpenApply}
            className="inline-flex items-center gap-1.5 px-4 h-9 rounded-xl text-[13px] font-medium pressable cursor-pointer"
            style={{
              background: 'var(--accent)',
              color: 'var(--accent-contrast)',
              boxShadow: 'var(--shadow-user-bubble)',
            }}
          >
            <Sparkles size={13} />
            <span>申请内测</span>
          </button>

          <button
            type="button"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="展开导航菜单"
            className="md:hidden w-9 h-9 rounded-xl inline-flex items-center justify-center pressable cursor-pointer"
            style={{ color: 'var(--text-secondary)', border: '1px solid var(--border-subtle)' }}
          >
            {mobileOpen ? <X size={17} /> : <Menu size={17} />}
          </button>
        </div>
      </div>

      {/* Mobile Dropdown */}
      {mobileOpen && (
        <div
          className="md:hidden px-5 pb-5 pt-2 space-y-2 animate-modal-in"
          style={{
            background: 'var(--bg-page)',
            borderBottom: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-card)',
          }}
        >
          {NAV_LINKS.map((item) => (
            <a
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className="block px-3.5 py-2.5 rounded-xl text-sm font-medium hover:bg-[var(--bg-hover)]"
              style={{ color: 'var(--text-primary)' }}
            >
              {item.label}
            </a>
          ))}
          <a
            href={WILL_APP_URL}
            onClick={() => setMobileOpen(false)}
            className="flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-medium"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
          >
            <span>已有邀请码？直接进入工作台</span>
            <ArrowUpRight size={15} />
          </a>
        </div>
      )}
    </header>
  )
}
