import { EDITION_CONFIG, IS_WILL } from '../edition'
import { isNativeApp, type NativeAppInfo } from './nativeBridge'

export type ClientPlatform = 'Android' | 'iOS' | 'HarmonyOS' | 'macOS' | 'Windows' | 'Web'

/**
 * Product / Core release versions per edition (Donut vs Will).
 * Decoupled from individual native shell versions (Android / iOS / HarmonyOS / macOS / Windows)
 * so Web features and each native shell can evolve independently without confusion.
 */
export const EDITION_RELEASE_VERSIONS = {
  donut: '1.3.1',
  will: '1.3.1',
} as const

export function getEditionReleaseVersion(): string {
  return IS_WILL ? EDITION_RELEASE_VERSIONS.will : EDITION_RELEASE_VERSIONS.donut
}

export function getEditionVersionDisplay(): string {
  return `${EDITION_CONFIG.brandName} v${getEditionReleaseVersion()}`
}

export function detectClientPlatform(): ClientPlatform {
  if (typeof window === 'undefined') return 'Web'
  if (window.PortalAndroid?.isAndroidShell?.()) return 'Android'

  try {
    const capPlatform = window.Capacitor?.getPlatform?.()?.toLowerCase()
    if (capPlatform === 'android') return 'Android'
    if (capPlatform === 'ios') return 'iOS'
  } catch {
    // ignore
  }

  const ua = typeof navigator !== 'undefined' ? navigator.userAgent : ''
  if (isNativeApp()) {
    if (/HarmonyOS|OpenHarmony/i.test(ua)) return 'HarmonyOS'
    if (/iPhone|iPad|iPod/i.test(ua)) return 'iOS'
    if (/Macintosh/i.test(ua)) return 'macOS'
    if (/Windows/i.test(ua)) return 'Windows'
    return 'Android'
  }

  return 'Web'
}

/**
 * Clean single-line client version display:
 * - Native shells: "<Platform> v<ShellVersion>" (e.g. "Android v1.2.0", "iOS v1.0.0")
 * - Web browser:   "Web v<EditionVersion>"
 */
export function getClientVersionDisplay(nativeInfo: NativeAppInfo | null): string {
  const platform = detectClientPlatform()
  if (platform === 'Web') {
    return `Web v${getEditionReleaseVersion()}`
  }
  const ver = nativeInfo?.versionName || getEditionReleaseVersion()
  return `${platform} v${ver}`
}
