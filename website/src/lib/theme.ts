import { useCallback, useEffect, useState } from 'react'

export type ThemePreference = 'light' | 'dark' | 'system'
export type ResolvedTheme = 'light' | 'dark'

const STORAGE_KEY = 'will_site_theme'

function resolveTheme(pref: ThemePreference): ResolvedTheme {
  if (pref === 'light' || pref === 'dark') return pref
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function useSiteTheme() {
  const [preference, setPreferenceState] = useState<ThemePreference>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY)
      if (saved === 'light' || saved === 'dark' || saved === 'system') return saved
    } catch {
      // ignore
    }
    return 'system'
  })
  const [resolved, setResolved] = useState<ResolvedTheme>(() => resolveTheme(preference))

  const apply = useCallback((pref: ThemePreference) => {
    const next = resolveTheme(pref)
    setResolved(next)
    document.documentElement.setAttribute('data-brand', 'will')
    document.documentElement.setAttribute('data-theme', next)
    const meta = document.querySelector('meta[name="theme-color"]')
    if (meta) meta.setAttribute('content', next === 'dark' ? '#141A16' : '#FBFCF9')
  }, [])

  useEffect(() => {
    apply(preference)
    const mq = window.matchMedia?.('(prefers-color-scheme: dark)')
    if (!mq || preference !== 'system') return
    const onChange = () => apply('system')
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [preference, apply])

  const setTheme = useCallback((next: ThemePreference) => {
    setPreferenceState(next)
    try {
      localStorage.setItem(STORAGE_KEY, next)
    } catch {
      // ignore
    }
  }, [])

  return { themePreference: preference, resolvedTheme: resolved, setTheme }
}
