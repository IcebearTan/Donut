import { useEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'

const EXIT_ANIM_MS = 230

interface Props {
  message: string | null
  nonce: number
}

/**
 * Top-center floating status pill toast.
 * Enters softly from top and always retracts smoothly to the right on close.
 */
export function PortalToast({ message, nonce }: Props) {
  const [rendered, setRendered] = useState<string | null>(message)
  const [exiting, setExiting] = useState(false)
  const exitTimerRef = useRef<number | null>(null)

  useEffect(() => {
    if (exitTimerRef.current !== null) {
      window.clearTimeout(exitTimerRef.current)
      exitTimerRef.current = null
    }
    if (message) {
      setRendered(message)
      setExiting(false)
      return
    }
    if (!rendered) return
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (reduced) {
      setRendered(null)
      setExiting(false)
      return
    }
    setExiting(true)
    exitTimerRef.current = window.setTimeout(() => {
      setRendered(null)
      setExiting(false)
      exitTimerRef.current = null
    }, EXIT_ANIM_MS)
  }, [message, nonce, rendered])

  useEffect(
    () => () => {
      if (exitTimerRef.current !== null) window.clearTimeout(exitTimerRef.current)
    },
    [],
  )

  if (!rendered) return null

  return (
    <div
      key={nonce}
      data-testid="toast-banner"
      data-exiting={exiting ? 'true' : 'false'}
      role="status"
      aria-live="polite"
      className={`fixed top-4 z-50 portal-toast-anchor inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-medium pointer-events-none ${
        exiting ? 'animate-toast-out-right' : 'animate-toast-in'
      }`}
      style={{
        background: 'var(--accent)',
        color: 'var(--accent-contrast)',
        boxShadow: 'var(--shadow-md)',
      }}
    >
      <Check size={13} />
      <span>{rendered}</span>
    </div>
  )
}
