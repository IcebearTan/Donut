import { useEffect, useState } from 'react'

/**
 * Reusable 60s countdown state for email verification code buttons.
 */
export function useEmailCodeCountdown() {
  const [countdown, setCountdown] = useState(0)

  useEffect(() => {
    if (countdown <= 0) return
    const timer = window.setInterval(() => {
      setCountdown((prev) => (prev <= 1 ? 0 : prev - 1))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [countdown])

  return {
    countdown,
    startCountdown: (seconds = 60) => setCountdown(Math.max(1, seconds)),
    resetCountdown: () => setCountdown(0),
  }
}
