import { useEffect, type ReactNode } from 'react'
import { useMobileDrawerGesture } from '../hooks/useMobileDrawerGesture'

interface Props {
  open: boolean
  disabled?: boolean
  onOpen: () => void
  onClose: () => void
  children: ReactNode
}

/**
 * Full-bleed mobile left slide-over drawer.
 * - Full-screen backdrop sits behind the panel (no right-side seam) and fades in exact lockstep.
 * - Supports Doubao-style right-swipe anywhere to pull open and left-swipe to close.
 */
export function MobileDrawerShell({ open, disabled = false, onOpen, onClose, children }: Props) {
  const { rootRef, backdropRef, panelRef, visible, visualOpen } = useMobileDrawerGesture({
    open,
    disabled,
    onOpen,
    onClose,
  })

  useEffect(() => {
    if (!open) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [open, onClose])

  return (
    <div
      ref={rootRef}
      data-testid="mobile-sidebar-drawer"
      data-visible={visible ? 'true' : 'false'}
      data-open={visualOpen ? 'true' : 'false'}
      className="mobile-drawer-root fixed inset-0 z-50 lg:hidden"
      aria-hidden={!visible}
    >
      <div
        ref={backdropRef}
        data-testid="mobile-sidebar-backdrop"
        data-open={visualOpen ? 'true' : 'false'}
        className="mobile-drawer-backdrop absolute inset-0 bg-black/40"
        onClick={onClose}
      />
      <div
        ref={panelRef}
        data-testid="mobile-sidebar-panel"
        data-open={visualOpen ? 'true' : 'false'}
        className="mobile-drawer-panel absolute inset-y-0 left-0 z-10 h-full safe-pt"
        style={{ background: 'var(--bg-sidebar)' }}
      >
        {children}
      </div>
    </div>
  )
}
