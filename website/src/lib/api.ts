export const WILL_APP_URL =
  import.meta.env.VITE_WILL_APP_URL?.trim() || 'https://ameii-will.top:18760'

export interface MobileReleaseInfo {
  available: boolean
  edition?: string
  version_name?: string
  version_code?: number
  release_notes?: string[]
  sha256?: string
  size_bytes?: number
  filename?: string
  apk_url?: string
  published_at?: string
}

export interface BetaApplyPayload {
  name: string
  email: string
  affiliation: string
  role_type: string
  scenarios: string[]
  platform_pref: 'web' | 'android' | 'ios' | 'desktop'
  note: string
}

export interface BetaApplyResponse {
  ok: boolean
  already_applied: boolean
  receipt_code: string
  status: 'pending' | 'approved' | 'rejected'
  email_queued?: boolean
  created_at: number
}

export interface BetaStatusResponse {
  ok: boolean
  receipt_code: string
  name: string
  status: 'pending' | 'approved' | 'rejected'
  admin_note: string
  created_at: number
  reviewed_at?: number | null
}

async function jsonRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`
    if (typeof data?.detail === 'string') {
      msg = data.detail
    } else if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
      msg = String(data.detail[0].msg)
    }
    throw new Error(msg)
  }
  return data as T
}

export const siteApi = {
  getLatestMobileRelease: () =>
    jsonRequest<MobileReleaseInfo>('/portal-api/mobile/latest', { method: 'GET' }),

  submitBetaApplication: (payload: BetaApplyPayload) =>
    jsonRequest<BetaApplyResponse>('/portal-api/will/beta-apply', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  queryBetaStatus: (email: string, receipt_code: string) =>
    jsonRequest<BetaStatusResponse>('/portal-api/will/beta-status', {
      method: 'POST',
      body: JSON.stringify({ email, receipt_code }),
    }),
}
