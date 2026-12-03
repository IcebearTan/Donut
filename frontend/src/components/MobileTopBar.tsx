import { ArrowLeft, Menu } from 'lucide-react'
import type { ReactNode } from 'react'

interface Props {
  /** When set, renders a circular back arrow (no text) instead of the sidebar menu button. */
  onBack?: () => void
  onOpenMenu: () => void
  /** Centered page title; omit to render a minimal action-only bar (e.g. Settings hub). */
  title?: ReactNode
  /** Optional right-side slot to balance or add an action. */
  rightSlot?: ReactNode
}

/**
 * Unified mobile (< lg) top navigation bar for non-chat views.
 * Keeps the circular button geometry, surface elevation, and pressable animation
 * consistent with the Chat screen's floating menu trigger, with zero harsh divider lines.
 */
export function MobileTopBar({ onBack, onOpenMenu, title, rightSlot }: Props) {
  const isBack = Boolean(onBack)

  return (
    <header
      data-testid="mobile-top-bar"
      className="lg:hidden safe-pt shrink-0 relative z-10"
      style={{ background: 'var(--bg-page)' }}
    >
      <div className="h-14 px-3 pt-1 grid grid-cols-[1fr_auto_1fr] items-center gap-2">
        <button
          type="button"
          onClick={isBack ? onBack : onOpenMenu}
          data-testid={isBack ? 'mobile-nav-back-btn' : 'mobile-menu-btn'}
          aria-label={isBack ? '返回' : '打开侧边栏'}
          className="justify-self-start w-9 h-9 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer"
          style={{
            color: 'var(--text-secondary)',
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            boxShadow: 'var(--shadow-sm)',
          }}
        >
          {isBack ? <ArrowLeft size={18} /> : <Menu size={18} />}
        </button>

        <div className="justify-self-center flex items-center gap-1.5 min-w-0 max-w-[66vw]">
          {title ? (
            typeof title === 'string' ? (
              <h1 className="text-[15.5px] font-semibold tracking-tight truncate">{title}</h1>
            ) : (
              title
            )
          ) : null}
        </div>

        <div className="justify-self-end flex items-center">{rightSlot || null}</div>
      </div>
    </header>
  )
}
