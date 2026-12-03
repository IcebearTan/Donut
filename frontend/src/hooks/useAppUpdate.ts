import { useCallback, useEffect, useRef, useState } from 'react'
import {
  getNativeAppInfo,
  installDownloadedUpdateNative,
  isNativeApp,
  openNativeInstallPermissionSettings,
  startNativeAppUpdate,
  subscribeNativeUpdateProgress,
  supportsInAppApkUpdate,
  type NativeAppInfo,
  type NativeUpdateProgress,
} from '../utils/nativeBridge'

export interface MobileReleaseInfo {
  available: boolean
  edition: string
  version_name?: string
  version_code?: number
  min_supported_code?: number
  release_notes?: string[]
  sha256?: string
  size_bytes?: number
  filename?: string
  apk_url?: string
  published_at?: string
}

const DISMISSED_CODE_KEY = 'portal_dismissed_apk_code_v1'

function readDismissedCode(): number {
  try {
    return Number(localStorage.getItem(DISMISSED_CODE_KEY) || '0') || 0
  } catch {
    return 0
  }
}

function writeDismissedCode(code: number): void {
  try {
    localStorage.setItem(DISMISSED_CODE_KEY, String(code))
  } catch {
    // ignore storage errors
  }
}

export function formatApkSize(bytes?: number): string {
  if (!bytes || bytes <= 0) return ''
  const mb = bytes / (1024 * 1024)
  return `${mb.toFixed(2)} MB`
}

export interface AppUpdateController {
  isNative: boolean
  nativeInfo: NativeAppInfo | null
  latest: MobileReleaseInfo | null
  hasUpdate: boolean
  checking: boolean
  lastError: string | null
  progress: NativeUpdateProgress
  bannerOpen: boolean
  promptOpen: boolean
  dismissBanner: (rememberSkip?: boolean) => void
  openPrompt: () => void
  closePrompt: (rememberSkip?: boolean) => void
  checkForUpdate: (manual?: boolean) => Promise<'update' | 'latest' | 'unavailable' | 'error'>
  startUpdate: () => void
  installDownloaded: () => boolean
  openInstallSettings: () => void
}

/**
 * Checks `/portal-api/mobile/latest` for the active edition (Donut or Will),
 * prompts Android users when a newer signed APK is published, and tracks native
 * download / SHA-256 verification / installer progress.
 */
export function useAppUpdate(enabled: boolean): AppUpdateController {
  const [isNative] = useState<boolean>(() => isNativeApp())
  const [nativeInfo] = useState<NativeAppInfo | null>(() => getNativeAppInfo())
  const [latest, setLatest] = useState<MobileReleaseInfo | null>(null)
  const [checking, setChecking] = useState(false)
  const [lastError, setLastError] = useState<string | null>(null)
  const [bannerOpen, setBannerOpen] = useState(false)
  const [promptOpen, setPromptOpen] = useState(false)
  const [progress, setProgress] = useState<NativeUpdateProgress>({ state: 'idle', percent: 0 })
  const stallTimerRef = useRef<number | null>(null)

  const clearStallTimer = useCallback(() => {
    if (stallTimerRef.current !== null) {
      window.clearTimeout(stallTimerRef.current)
      stallTimerRef.current = null
    }
  }, [])

  const latestCode = latest?.available ? Number(latest.version_code || 0) : 0
  const currentCode = nativeInfo?.versionCode ?? 0
  const hasUpdate = Boolean(
    isNative && latest?.available && latestCode > 0 && (currentCode === 0 || latestCode > currentCode),
  )

  useEffect(() => {
    if (!isNative) return
    const unsub = subscribeNativeUpdateProgress((ev) => {
      if (ev.state !== 'downloading' || ev.percent > 0) {
        clearStallTimer()
      }
      setProgress(ev)
      if (ev.state === 'permission_required') {
        // Surface permission guide even if download was started in the background
        setBannerOpen(false)
        setPromptOpen(true)
      }
      if (ev.state === 'error' && ev.message) {
        setLastError(ev.message)
      } else if (ev.state !== 'error') {
        setLastError(null)
      }
    })
    return () => {
      clearStallTimer()
      unsub()
    }
  }, [isNative, clearStallTimer])

  const checkForUpdate = useCallback(
    async (manual = false): Promise<'update' | 'latest' | 'unavailable' | 'error'> => {
      setChecking(true)
      setLastError(null)
      try {
        const res = await fetch('/portal-api/mobile/latest', {
          credentials: 'same-origin',
          cache: 'no-store',
        })
        if (!res.ok) throw new Error(`HTTP ${res.status}`)
        const data = (await res.json()) as MobileReleaseInfo
        setLatest(data)
        if (!data.available || !data.version_code || !data.apk_url) {
          return 'unavailable'
        }
        const newer = isNative && (currentCode === 0 || data.version_code > currentCode)
        if (newer) {
          const dismissed = readDismissedCode()
          if (manual) {
            setBannerOpen(false)
            setPromptOpen(true)
          } else if (data.version_code > dismissed) {
            setBannerOpen(true)
          }
          return 'update'
        }
        return 'latest'
      } catch (err) {
        setLastError(err instanceof Error ? err.message : '检查更新失败')
        return 'error'
      } finally {
        setChecking(false)
      }
    },
    [isNative, currentCode],
  )

  // Silent check once shortly after app startup (Android native shell only)
  useEffect(() => {
    if (!enabled || !isNative) return
    const timer = window.setTimeout(() => {
      void checkForUpdate(false)
    }, 1800)
    return () => window.clearTimeout(timer)
  }, [enabled, isNative, checkForUpdate])

  const startUpdate = useCallback(() => {
    if (!latest?.available || !latest.apk_url || !latest.version_name) return
    setLastError(null)
    clearStallTimer()
    if (supportsInAppApkUpdate()) {
      setProgress({ state: 'downloading', percent: 0, message: '正在连接服务器…' })
      let started = false
      try {
        started = startNativeAppUpdate(
          latest.apk_url,
          latest.sha256 || '',
          latest.version_name,
          latest.size_bytes || 0,
        )
      } catch {
        started = false
      }
      if (!started) {
        setProgress({ state: 'error', percent: 0, message: '无法启动应用内更新下载，请重试或前往浏览器下载' })
        return
      }
      stallTimerRef.current = window.setTimeout(() => {
        setProgress((prev) =>
          prev.state === 'downloading' && prev.percent === 0
            ? { state: 'error', percent: 0, message: '连接下载服务器超时，请检查网络后重试' }
            : prev,
        )
      }, 20_000)
      return
    }
    // Graceful fallback for older v1.1.x APK shells without in-app installer bridge
    window.location.href = latest.apk_url
  }, [latest, clearStallTimer])

  const installDownloaded = useCallback(() => {
    return installDownloadedUpdateNative()
  }, [])

  const dismissBanner = useCallback(
    (rememberSkip = true) => {
      setBannerOpen(false)
      if (rememberSkip && latest?.version_code) {
        writeDismissedCode(latest.version_code)
      }
    },
    [latest],
  )

  const closePrompt = useCallback(
    (rememberSkip = false) => {
      if (rememberSkip && latest?.version_code) {
        writeDismissedCode(latest.version_code)
      }
      setPromptOpen(false)
      if (progress.state === 'error' || progress.state === 'permission_required') {
        setProgress({ state: 'idle', percent: 0 })
      }
    },
    [latest, progress.state],
  )

  return {
    isNative,
    nativeInfo,
    latest,
    hasUpdate,
    checking,
    lastError,
    progress,
    bannerOpen,
    promptOpen,
    dismissBanner,
    openPrompt: () => {
      setBannerOpen(false)
      setPromptOpen(true)
    },
    closePrompt,
    checkForUpdate,
    startUpdate,
    installDownloaded,
    openInstallSettings: openNativeInstallPermissionSettings,
  }
}
