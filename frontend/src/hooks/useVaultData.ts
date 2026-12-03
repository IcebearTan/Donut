import { useCallback, useEffect, useRef, useState } from 'react'
import {
  api,
  type VaultBrowseResponse,
  type VaultFileItem,
  type VaultFolderItem,
} from '../api/client'
import { VAULT_UPDATED_EVENT } from '../utils/portalRoute'

export type VaultScope = 'archive' | 'artifacts' | 'inbox'
export type VaultTab = 'all' | 'artifacts' | 'inbox'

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
}

const TAB_ROOT_LABELS: Record<VaultTab, string> = {
  all: '全部',
  artifacts: '近期生成',
  inbox: '近期上传',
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

async function fetchTabSnapshot(
  tab: VaultTab,
  activeDir: ActiveVaultDir | null,
): Promise<VaultSnapshot> {
  if (activeDir && activeDir.path) {
    const res = await api.browseVault(activeDir.scope, activeDir.path)
    const rootLabel = TAB_ROOT_LABELS[tab]
    return {
      folders: res.folders,
      files: res.files,
      summary: res.summary,
      breadcrumbs: [
        { name: rootLabel, scope: null, dir: '' },
        ...res.breadcrumbs.map((b) => ({ name: b.name, scope: activeDir.scope, dir: b.dir })),
      ],
    }
  }

  if (tab === 'all') {
    const [arch, art, inb] = await Promise.all([
      api.browseVault('archive', ''),
      api.browseVault('artifacts', ''),
      api.browseVault('inbox', ''),
    ])
    const folders = [...arch.folders, ...art.folders, ...inb.folders].sort((a, b) =>
      a.name.localeCompare(b.name, 'zh-CN'),
    )
    const files = [...arch.files, ...art.files, ...inb.files].sort(
      (a, b) => b.updated_at - a.updated_at,
    )
    return {
      folders,
      files,
      summary: arch.summary,
      breadcrumbs: [{ name: '全部', scope: null, dir: '' }],
    }
  }

  // Recent tabs ('artifacts' / 'inbox'): surface all files recursively sorted newest-first,
  // while keeping directory summary & any top-level folders available.
  const [browseRes, listRes] = await Promise.all([
    api.browseVault(tab, ''),
    api.listVaultFiles(),
  ])
  const recentFiles = tab === 'artifacts' ? listRes.artifacts || [] : listRes.inbox || []
  return {
    folders: browseRes.folders,
    files: recentFiles.length > 0 ? recentFiles : browseRes.files,
    summary: browseRes.summary,
    breadcrumbs: [{ name: TAB_ROOT_LABELS[tab], scope: null, dir: '' }],
  }
}

/**
 * Race-free auto-fetching hook for the Vault.
 * - Cancels stale responses via monotonic request IDs.
 * - Retries transient network errors once automatically.
 * - Silently revalidates on app foreground (`visibilitychange`), window `focus`,
 *   network recovery (`online`), and cross-view `VAULT_UPDATED_EVENT` notifications.
 */
export function useVaultData(
  tab: VaultTab,
  activeDir: ActiveVaultDir | null,
  query: string,
) {
  const [snapshot, setSnapshot] = useState<VaultSnapshot | null>(null)
  const [initialLoading, setInitialLoading] = useState(true)
  const [syncing, setSyncing] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [searching, setSearching] = useState(false)
  const [searchResult, setSearchResult] = useState<{
    files: VaultFileItem[]
    folders: VaultFolderItem[]
  } | null>(null)

  const reqIdRef = useRef(0)
  const hasLoadedRef = useRef(false)
  const lastSyncAtRef = useRef(0)
  const trimmedQuery = query.trim()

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

      const runOnce = () => fetchTabSnapshot(tab, activeDir)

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
    [tab, activeDir],
  )

  // Fetch whenever tab or folder path changes
  useEffect(() => {
    void loadData({ silent: false, retryOnce: true })
  }, [loadData])

  // Debounced global search across all scopes
  useEffect(() => {
    if (!trimmedQuery) {
      setSearchResult(null)
      setSearching(false)
      return
    }
    let cancelled = false
    setSearching(true)
    const timer = window.setTimeout(async () => {
      try {
        const res = await api.searchVault(trimmedQuery)
        if (!cancelled) {
          setSearchResult(res)
          setError(null)
        }
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : '搜索失败')
      } finally {
        if (!cancelled) setSearching(false)
      }
    }, 200)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [trimmedQuery])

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
    if (trimmedQuery) {
      try {
        const res = await api.searchVault(trimmedQuery)
        setSearchResult(res)
      } catch {
        // ignore search sync error
      }
    }
  }, [loadData, trimmedQuery])

  return {
    snapshot,
    searchResult,
    initialLoading,
    syncing,
    searching,
    error,
    setError,
    revalidate,
  }
}
