import { useEffect, useRef } from 'react'

/**
 * Single centralized bridge between the Portal SPA and the Android Capacitor shell.
 *
 * All native interactions (hierarchical Back button, status/nav bar theme sync,
 * Blob file export to Android Downloads, screen wake-lock) MUST flow through this
 * module so UI components stay clean and platform-agnostic.
 */

export const PORTAL_WEB_VERSION = 'v51'

export interface NativeAppInfo {
  versionName: string
  versionCode: number
  applicationId: string
}

export interface NativeUpdateProgress {
  state: 'idle' | 'downloading' | 'verifying' | 'installing' | 'permission_required' | 'error'
  percent: number
  message?: string
}

export interface PortalAndroidBridge {
  isAndroidShell?: () => boolean
  hasAudioPermission?: () => boolean
  requestAudioPermission?: () => void
  openAppSettings?: () => void
  setStatusBarStyle?: (isDark: boolean, bgColorHex: string) => void
  saveBase64File?: (base64: string, filename: string, mimeType: string) => boolean
  setKeepScreenOn?: (enabled: boolean) => void
  getAppVersionInfo?: () => string
  canRequestPackageInstalls?: () => boolean
  openInstallPermissionSettings?: () => void
  downloadAndInstallUpdate?: (apkUrl: string, expectedSha256: string, versionName: string) => boolean
  downloadAndInstallUpdateWithSize?: (
    apkUrl: string,
    expectedSha256: string,
    versionName: string,
    expectedSizeBytes: number,
  ) => boolean
  installDownloadedUpdate?: () => boolean
}

export interface NativePermissionResult {
  permission: 'audio' | string
  granted: boolean
}

declare global {
  interface Window {
    PortalAndroid?: PortalAndroidBridge
    Capacitor?: {
      isNativePlatform?: () => boolean
      getPlatform?: () => string
    }
    __portalHandleBack?: () => boolean
    __portalUpdateProgress?: (payload: NativeUpdateProgress) => void
    __portalPermissionResult?: (payload: NativePermissionResult) => void
  }
}

export const BACK_PRIORITY = {
  /** Top-level modal dialogs, confirmation sheets, fullscreen overlays */
  MODAL: 100,
  /** Slide-over drawers and bottom sheets (BriefingDrawer, CompanionPanel, SessionSidebar) */
  DRAWER: 80,
  /** In-module sub-views (Cockpit detail, Vault subfolder/search, Skills editor) */
  SUBVIEW: 60,
  /** Top-level SPA route fallback (#workbench/<mod> -> #workbench -> #chat, #app/* -> #chat) */
  ROUTE: 40,
} as const

type BackHandlerFn = () => boolean | void

interface BackEntry {
  id: number
  priority: number
  handler: BackHandlerFn
}

let nextEntryId = 1
const backStack: BackEntry[] = []

export function isNativeApp(): boolean {
  if (typeof window === 'undefined') return false
  if (window.PortalAndroid?.isAndroidShell?.()) return true
  try {
    if (window.Capacitor?.isNativePlatform?.()) return true
  } catch {
    // ignore
  }
  return false
}

export function registerBackHandler(
  handler: BackHandlerFn,
  priority: number = BACK_PRIORITY.MODAL,
): () => void {
  const entry: BackEntry = { id: nextEntryId++, priority, handler }
  backStack.push(entry)
  return () => {
    const idx = backStack.indexOf(entry)
    if (idx >= 0) backStack.splice(idx, 1)
  }
}

/**
 * Executes the highest-priority registered back handler.
 * Returns `true` if the SPA consumed the Back press; `false` when already at root
 * so Android can prompt "再按一次返回桌面" and move the task to background.
 */
export function handleNativeBack(): boolean {
  if (typeof window === 'undefined') return false

  const ordered = [...backStack].sort(
    (a, b) => b.priority - a.priority || b.id - a.id,
  )

  for (const entry of ordered) {
    try {
      const result = entry.handler()
      if (result !== false) return true
    } catch {
      // Fall through to lower priority handlers if one throws
    }
  }

  // Safety net: if an unregistered modal dialog is open, try dismissing it via Escape.
  const openDialog = document.querySelector('[role="dialog"], [aria-modal="true"]')
  if (openDialog) {
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    return true
  }

  return false
}

// Install global hooks immediately on client module evaluation so MainActivity can call them anytime.
const updateListeners = new Set<(payload: NativeUpdateProgress) => void>()

if (typeof window !== 'undefined') {
  window.__portalHandleBack = handleNativeBack
  window.__portalUpdateProgress = (payload: NativeUpdateProgress) => {
    for (const listener of updateListeners) {
      try {
        listener(payload)
      } catch {
        // isolate listener errors
      }
    }
  }
}

export function getNativeAppInfo(): NativeAppInfo | null {
  if (typeof window === 'undefined') return null
  const raw = window.PortalAndroid?.getAppVersionInfo?.()
  if (!raw) return null
  try {
    const parsed = JSON.parse(raw) as Partial<NativeAppInfo>
    if (typeof parsed.versionName === 'string' && typeof parsed.versionCode === 'number') {
      return {
        versionName: parsed.versionName,
        versionCode: parsed.versionCode,
        applicationId: String(parsed.applicationId || ''),
      }
    }
  } catch {
    // ignore malformed bridge JSON
  }
  return null
}

export function supportsInAppApkUpdate(): boolean {
  return typeof window !== 'undefined' && typeof window.PortalAndroid?.downloadAndInstallUpdate === 'function'
}

export function subscribeNativeUpdateProgress(
  listener: (payload: NativeUpdateProgress) => void,
): () => void {
  updateListeners.add(listener)
  return () => {
    updateListeners.delete(listener)
  }
}

export function startNativeAppUpdate(
  apkUrl: string,
  expectedSha256: string,
  versionName: string,
  expectedSizeBytes = 0,
): boolean {
  if (typeof window === 'undefined') return false
  const bridge = window.PortalAndroid
  if (!bridge) return false
  const absoluteUrl = new URL(apkUrl, window.location.origin).toString()
  // Android WebView @JavascriptInterface methods MUST stay bound to `window.PortalAndroid`;
  // detaching them into a standalone variable throws `TypeError: Illegal invocation`.
  try {
    if (typeof bridge.downloadAndInstallUpdateWithSize === 'function') {
      return Boolean(
        bridge.downloadAndInstallUpdateWithSize(
          absoluteUrl,
          expectedSha256 || '',
          versionName,
          Math.max(0, Math.round(expectedSizeBytes || 0)),
        ),
      )
    }
    if (typeof bridge.downloadAndInstallUpdate === 'function') {
      return Boolean(
        bridge.downloadAndInstallUpdate(absoluteUrl, expectedSha256 || '', versionName),
      )
    }
  } catch {
    return false
  }
  return false
}

export function installDownloadedUpdateNative(): boolean {
  if (typeof window === 'undefined') return false
  try {
    return Boolean(window.PortalAndroid?.installDownloadedUpdate?.())
  } catch {
    return false
  }
}

export function openNativeInstallPermissionSettings(): void {
  try {
    window.PortalAndroid?.openInstallPermissionSettings?.()
  } catch {
    // ignore outside Android shell
  }
}

/**
 * React hook that registers a hierarchical Back handler while `active` is true.
 * Handlers with higher `priority` run first; ties break LIFO (most recently opened wins).
 */
export function useBackHandler(
  active: boolean,
  onBack: BackHandlerFn,
  priority: number = BACK_PRIORITY.MODAL,
): void {
  const onBackRef = useRef(onBack)
  onBackRef.current = onBack

  useEffect(() => {
    if (!active) return
    return registerBackHandler(() => onBackRef.current(), priority)
  }, [active, priority])
}

/** Syncs Android system status bar & navigation bar colors and icon contrast with the active theme. */
export function syncStatusBarTheme(resolvedTheme: 'light' | 'dark', bgColorHex: string): void {
  if (typeof window === 'undefined') return
  try {
    window.PortalAndroid?.setStatusBarStyle?.(resolvedTheme === 'dark', bgColorHex)
  } catch {
    // Web / non-Android browsers safely ignore
  }
}

/** Keeps the Android screen awake (e.g., during Pomodoro focus / desk clock mode). */
export function setKeepScreenOn(enabled: boolean): void {
  if (typeof window === 'undefined') return
  try {
    window.PortalAndroid?.setKeepScreenOn?.(enabled)
  } catch {
    // ignore outside Android shell
  }
}

function triggerWebBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/**
 * Downloads a Blob cleanly on both Web browsers and Android WebView.
 * Inside Android WebView, `<a download>` on `blob:` URLs silently fails, so this
 * serializes the Blob to base64 and delegates to `PortalAndroid.saveBase64File`.
 */
export function downloadBlobNative(blob: Blob, filename: string): Promise<void> {
  const bridge = typeof window !== 'undefined' ? window.PortalAndroid : undefined
  if (!bridge || typeof bridge.saveBase64File !== 'function') {
    triggerWebBlobDownload(blob, filename)
    return Promise.resolve()
  }

  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => {
      try {
        const result = typeof reader.result === 'string' ? reader.result : ''
        const commaIdx = result.indexOf(',')
        const base64 = commaIdx >= 0 ? result.slice(commaIdx + 1) : result
        const mime = blob.type || 'application/octet-stream'
        const ok = bridge.saveBase64File!(base64, filename, mime)
        if (!ok) {
          reject(new Error('保存到手机下载目录失败'))
          return
        }
        resolve()
      } catch (err) {
        reject(err instanceof Error ? err : new Error('保存到手机下载目录失败'))
      }
    }
    reader.onerror = () => reject(new Error('读取导出文件失败'))
    reader.readAsDataURL(blob)
  })
}

export function hasNativeAudioPermission(): boolean {
  if (typeof window === 'undefined') return true
  if (!window.PortalAndroid?.hasAudioPermission) return true
  try {
    return !!window.PortalAndroid.hasAudioPermission()
  } catch {
    return false
  }
}

export function requestNativeAudioPermission(timeoutMs = 30000): Promise<boolean> {
  if (typeof window === 'undefined') return Promise.resolve(false)
  const bridge = window.PortalAndroid
  if (!bridge?.requestAudioPermission) {
    return Promise.resolve(true)
  }
  if (bridge.hasAudioPermission?.()) {
    return Promise.resolve(true)
  }
  return new Promise((resolve) => {
    const prev = window.__portalPermissionResult
    let settled = false
    const finish = (granted: boolean) => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      if (window.__portalPermissionResult === handler) {
        window.__portalPermissionResult = prev
      }
      resolve(granted)
    }
    const handler = (payload: NativePermissionResult) => {
      prev?.(payload)
      if (payload?.permission === 'audio') {
        finish(!!payload.granted)
      }
    }
    const timer = window.setTimeout(() => finish(!!bridge.hasAudioPermission?.()), timeoutMs)
    window.__portalPermissionResult = handler
    try {
      bridge.requestAudioPermission?.()
    } catch {
      finish(false)
    }
  })
}

export function openNativeAppSettings(): void {
  try {
    window.PortalAndroid?.openAppSettings?.()
  } catch {
    // ignore
  }
}
