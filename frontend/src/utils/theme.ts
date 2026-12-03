import { useCallback, useEffect, useState } from 'react'
import { EDITION_CONFIG } from '../edition'
import { syncStatusBarTheme } from './nativeBridge'

export type ThemePreference = 'light' | 'dark' | 'system'
export type ResolvedTheme = 'light' | 'dark'

const THEME_STORAGE_KEY = 'portal_theme'

export function readThemePreference(): ThemePreference {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY)
    if (saved === 'light' || saved === 'dark' || saved === 'system') return saved
  } catch {
    // ignore storage errors
  }
  return 'system'
}

function getSystemTheme(): ResolvedTheme {
  if (typeof window === 'undefined') return 'light'
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function resolveTheme(pref: ThemePreference, systemTheme: ResolvedTheme): ResolvedTheme {
  return pref === 'system' ? systemTheme : pref
}

/**
 * Manages the user's theme preference (`light` | `dark` | `system`) and keeps
 * `data-theme`, `color-scheme`, and mobile status bar meta tags in sync.
 */
export function usePortalTheme() {
  const [preference, setPreferenceState] = useState<ThemePreference>(readThemePreference)
  const [systemTheme, setSystemTheme] = useState<ResolvedTheme>(getSystemTheme)

  useEffect(() => {
    const mql = window.matchMedia?.('(prefers-color-scheme: dark)')
    if (!mql) return
    const handleChange = (e: MediaQueryListEvent) => {
      setSystemTheme(e.matches ? 'dark' : 'light')
    }
    setSystemTheme(mql.matches ? 'dark' : 'light')
    mql.addEventListener('change', handleChange)
    return () => mql.removeEventListener('change', handleChange)
  }, [])

  const resolvedTheme = resolveTheme(preference, systemTheme)

  const setPreference = useCallback((next: ThemePreference) => {
    setPreferenceState(next)
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next)
    } catch {
      // ignore storage errors
    }
  }, [])

  useEffect(() => {
    const scheme = resolvedTheme === 'dark' ? 'dark' : 'light dark'
    document.documentElement.setAttribute('data-theme', resolvedTheme)
    document.documentElement.style.colorScheme = scheme

    const schemeMeta = document.querySelector('meta[name="color-scheme"]')
    if (schemeMeta) schemeMeta.setAttribute('content', 'light dark')
    const bgColor =
      resolvedTheme === 'dark' ? EDITION_CONFIG.themeColorDark : EDITION_CONFIG.themeColorLight
    const meta = document.querySelector('meta[name="theme-color"]')
    if (meta) {
      meta.setAttribute('content', bgColor)
    }
    const appleStatus = document.querySelector('meta[name="apple-mobile-web-app-status-bar-style"]')
    if (appleStatus) {
      appleStatus.setAttribute('content', resolvedTheme === 'dark' ? 'black-translucent' : 'default')
    }
    syncStatusBarTheme(resolvedTheme, bgColor)
  }, [resolvedTheme])

  return {
    themePreference: preference,
    resolvedTheme,
    systemTheme,
    setThemePreference: setPreference,
  }
}
