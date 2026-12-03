import { useCallback, useEffect, useRef, useState } from 'react'
import {
  api,
  type VaultBrowseResponse,
  type VaultFileItem,
  type VaultFolderItem,
  type VaultPaginationMeta,
} from '../api/client'
import { VAULT_UPDATED_EVENT } from '../utils/portalRoute'

export type VaultScope = 'archive' | 'artifacts' | 'inbox'
export type VaultTab = 'all' | 'artifacts' | 'inbox'

export const DEFAULT_VAULT_PAGE_SIZE = 24

export interface ActiveVaultDir {
  scope: VaultScope
  path: string
}

export interface VaultCrumb {
  name: string
  scope: VaultScope | null
  dir: string
}

export interface VaultSnapshot {
  folders: VaultFolderItem[]
  files: VaultFileItem[]
  breadcrumbs: VaultCrumb[]
  summary: VaultBrowseResponse['summary'] | null
  pagination: VaultPaginationMeta
}

export function scopeDisplayLabel(scope: VaultScope): string {
  if (scope === 'artifacts') return '近期生成'
  if (scope === 'inbox') return '近期上传'
  return '归档'
}

export function parentDirOf(dir: string): string {
  if (!dir) return ''
  const idx = dir.lastIndexOf('/')
  return idx >= 0 ? dir.slice(0, idx) : ''
}

/**
 * Race-free auto-fetching & server-paginated hook for the File Vault.
 * - Uses the single unified `/portal-api/vault/page` endpoint (tabs, subfolders, and search).
 * - Debounces search input (200ms) while fetching tab/folder/page changes immediately.
 * - Cancels stale responses via monotonic request IDs and retries transient errors once.
 * - Silently revalidates on app foreground, window focus, network recovery, and vault mutations.
 */
export function useVaultData(
  tab: VaultTab,
  activeDir: ActiveVaultDir | null,
  query: string,
  page: number,
  pageSize = DEFAULT_VAULT_PAGE_SIZE,
) {
  const [snapshot, setSnapshot] = useState<VaultSnapshot | null>(null)
  const [initialLoading, setInitialLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [debouncedQuery, setDebouncedQuery] = useState(query.trim())

  const reqIdRef = useRef(0)
  const hasLoadedRef = useRef(false)
  const lastSyncAtRef = useRef(0)
  const trimmedQuery = query.trim()

  useEffect(() => {
    if (!trimmedQuery) {
      setDebouncedQuery('')
      return
    }
    const timer = window.setTimeout(() => {
      setDebouncedQuery(trimmedQuery)
    }, 200)
    return () => window.clearTimeout(timer)
  }, [trimmedQuery])

  const loadData = useCallback(
    async (opts?: { silent?: boolean; retryOnce?: boolean }) => {
      const reqId = ++reqIdRef.current
      const isSilent = Boolean(opts?.silent && hasLoadedRef.current)
      if (!isSilent) {
        if (!hasLoadedRef.current) setInitialLoading(true)
        else setSyncing(true)
      } else {
        setSyncing(true)
      }
      if (!isSilent) setError(null)

      const runOnce = () =>
        api.getVaultPage({
          tab,
          scope: activeDir?.path ? activeDir.scope : '',
          dir: activeDir?.path || '',
          q: debouncedQuery,
          page,
          page_size: pageSize,
        })

      try {
        let next: VaultSnapshot
        try {
          next = await runOnce()
        } catch (firstErr) {
          if (opts?.retryOnce === false || reqId !== reqIdRef.current) throw firstErr
          await new Promise((r) => window.setTimeout(r, 800))
          if (reqId !== reqIdRef.current) return
          next = await runOnce()
        }
        if (reqId !== reqIdRef.current) return
        setSnapshot(next)
        setError(null)
        hasLoadedRef.current = true
        lastSyncAtRef.current = Date.now()
      } catch (e) {
        if (reqId !== reqIdRef.current) return
        if (!isSilent) {
          setError(e instanceof Error ? e.message : '加载文件仓失败')
        }
      } finally {
        if (reqId === reqIdRef.current) {
          setInitialLoading(false)
          setSyncing(false)
        }
      }
    },
    [tab, activeDir, debouncedQuery, page, pageSize],
  )

  useEffect(() => {
    void loadData({ silent: false, retryOnce: true })
  }, [loadData])

  // Auto-revalidate on foreground, focus, online recovery, and cross-view mutations
  useEffect(() => {
    const maybeSync = (force = false) => {
      const now = Date.now()
      if (!force && now - lastSyncAtRef.current < 2500) return
      void loadData({ silent: true, retryOnce: false })
    }
    const onVisible = () => {
      if (document.visibilityState === 'visible') maybeSync(false)
    }
    const onFocus = () => maybeSync(false)
    const onOnline = () => maybeSync(true)
    const onVaultEvent = () => maybeSync(true)

    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('focus', onFocus)
    window.addEventListener('online', onOnline)
    window.addEventListener(VAULT_UPDATED_EVENT, onVaultEvent)
    return () => {
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('online', onOnline)
      window.removeEventListener(VAULT_UPDATED_EVENT, onVaultEvent)
    }
  }, [loadData])

  const revalidate = useCallback(async () => {
    await loadData({ silent: true, retryOnce: true })
  }, [loadData])

  return {
    snapshot,
    initialLoading,
    syncing,
    searching: Boolean(trimmedQuery && trimmedQuery !== debouncedQuery) || Boolean(debouncedQuery && syncing),
    error,
    setError,
    revalidate,
  }
}
