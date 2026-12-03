/**
 * Centralized compile-time edition configuration (`donut` vs `will`).
 *
 * Vite statically replaces `import.meta.env.VITE_EDITION` during production builds,
 * so any branch gated by `IS_WILL` / `EDITION_CONFIG` is physically tree-shaken
 * from the opposite edition's JS bundle.
 */

export type PortalEditionId = 'donut' | 'will'

export const EDITION: PortalEditionId =
  import.meta.env.VITE_EDITION === 'will' ? 'will' : 'donut'

export const IS_WILL = EDITION === 'will'

export interface FrontendEditionConfig {
  id: PortalEditionId
  brandName: string
  tagline: string
  isWill: boolean
  allowRegister: boolean
  showIland: boolean
  enableReimbursements: boolean
  enableCron: boolean
  enableFocusOcr: boolean
  themeColorLight: string
  themeColorDark: string
  manifestPath: string
  swCachePrefix: string
}

export const EDITION_CONFIG: FrontendEditionConfig = IS_WILL
  ? {
      id: 'will',
      brandName: 'Will',
      tagline: '你的个人 AI 学习与项目工作台',
      isWill: true,
      allowRegister: true,
      showIland: false,
      enableReimbursements: false,
      enableCron: false,
      enableFocusOcr: true,
      themeColorLight: '#FBFCF9',
      themeColorDark: '#141A16',
      manifestPath: '/manifest-will.webmanifest',
      swCachePrefix: 'will-portal-shell',
    }
  : {
      id: 'donut',
      brandName: 'Donut',
      tagline: '双人专属极简 AI 陪伴空间',
      isWill: false,
      allowRegister: false,
      showIland: true,
      enableReimbursements: true,
      enableCron: true,
      enableFocusOcr: false,
      themeColorLight: '#ffffff',
      themeColorDark: '#212121',
      manifestPath: '/manifest.webmanifest',
      swCachePrefix: 'donut-portal-shell',
    }
