import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowLeft, ChevronDown, LayoutGrid, RefreshCw } from 'lucide-react'
import { api, type CockpitState } from '../../../api/client'
import { PORTAL_RESUME_EVENT } from '../../../hooks/usePortalRealtime'
import { BACK_PRIORITY, useBackHandler } from '../../../utils/nativeBridge'
import { CockpitOverview } from './CockpitOverview'
import { CockpitProjectFocus } from './CockpitProjectFocus'
import { getDomainTone } from './cockpitPalette'

interface Props {
  userId: string
  onToast: (msg: string) => void
}

function CockpitSkeleton() {
  return (
    <div className="space-y-5" aria-hidden="true">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div
          className="lg:col-span-5 h-44 rounded-3xl animate-soft-breathe"
          style={{ background: 'var(--cockpit-card)' }}
        />
        <div
          className="lg:col-span-7 h-44 rounded-3xl animate-soft-breathe"
          style={{ background: 'var(--cockpit-card)' }}
        />
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {[0, 1].map((i) => (
          <div
            key={i}
            className="h-48 rounded-3xl animate-soft-breathe"
            style={{ background: 'var(--cockpit-card)' }}
          />
        ))}
      </div>
    </div>
  )
}

export function CockpitTab({ userId, onToast }: Props) {
  const [state, setState] = useState<CockpitState | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [replayKey, setReplayKey] = useState(0)
  const [activeDomain, setActiveDomain] = useState('全部')
  const [sortMode, setSortMode] = useState<'urgency' | 'default'>('urgency')
  const [selectedId, setSelectedId] = useState('')
  const [switcherOpen, setSwitcherOpen] = useState(false)
  const switcherRef = useRef<HTMLDivElement | null>(null)

  useBackHandler(
    switcherOpen || Boolean(selectedId),
    () => {
      if (switcherOpen) {
        setSwitcherOpen(false)
        return true
      }
      if (selectedId) {
        setSelectedId('')
        return true
      }
      return false
    },
    BACK_PRIORITY.SUBVIEW,
  )

  const loadState = useCallback(
    async (manual = false) => {
      if (manual) setRefreshing(true)
      try {
        const next = await api.getCockpitState()
        setState(next)
        setSelectedId((cur) =>
          cur && next.projects.some((p) => p.id === cur) ? cur : '',
        )
        setActiveDomain((cur) =>
          cur !== '全部' && !next.domains.includes(cur) ? '全部' : cur,
        )
        if (manual) setReplayKey((k) => k + 1)
      } catch (e) {
        onToast(e instanceof Error ? e.message : '加载项目驾驶舱失败')
      } finally {
        setLoading(false)
        setRefreshing(false)
      }
    },
    [onToast],
  )

  useEffect(() => {
    setLoading(true)
    setSelectedId('')
    void loadState(false)
  }, [userId, loadState])

  useEffect(() => {
    const onResume = () => void loadState(false)
    window.addEventListener(PORTAL_RESUME_EVENT, onResume)
    return () => window.removeEventListener(PORTAL_RESUME_EVENT, onResume)
  }, [loadState])

  useEffect(() => {
    if (!selectedId) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        const tag = (e.target as HTMLElement | null)?.tagName
        if (tag === 'INPUT' || tag === 'TEXTAREA') return
        setSwitcherOpen(false)
        setSelectedId('')
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [selectedId])

  useEffect(() => {
    if (!switcherOpen) return
    const onDocClick = (e: MouseEvent) => {
      if (switcherRef.current && !switcherRef.current.contains(e.target as Node)) {
        setSwitcherOpen(false)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [switcherOpen])

  const selectedProject = selectedId
    ? state?.projects.find((p) => p.id === selectedId) || null
    : null
  const activePeers = state?.projects.filter((p) => p.status !== '已结项') || []
  const archivedPeers = state?.projects.filter((p) => p.status === '已结项') || []

  return (
    <div data-testid="cockpit-tab" className="space-y-5">
      {/* Single Unified Header: Master Title OR Detail Back Button + Quick Switcher */}
      <header className="flex items-center justify-between gap-4">
        {selectedProject ? (
          <button
            type="button"
            onClick={() => {
              setSwitcherOpen(false)
              setSelectedId('')
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-full text-xs font-medium pressable cursor-pointer"
            style={{
              background: 'var(--cockpit-card)',
              color: 'var(--text-primary)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <ArrowLeft size={14} strokeWidth={2} />
            <span>返回总览</span>
          </button>
        ) : (
          <div className="flex items-center gap-3 min-w-0">
            <div
              className="w-9 h-9 rounded-2xl flex items-center justify-center shrink-0"
              style={{ background: 'var(--cockpit-card)', boxShadow: 'var(--shadow-sm)' }}
            >
              <LayoutGrid size={17} style={{ color: 'var(--text-primary)' }} />
            </div>
            <h1 className="text-xl font-semibold tracking-tight truncate">项目驾驶舱</h1>
          </div>
        )}

        <div className="flex items-center gap-2 shrink-0">
          {selectedProject && state && state.projects.length > 1 && (
            <div ref={switcherRef} className="relative">
              <button
                type="button"
                onClick={() => setSwitcherOpen((v) => !v)}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs pressable cursor-pointer"
                style={{
                  background: 'var(--cockpit-card)',
                  color: 'var(--text-secondary)',
                  boxShadow: 'var(--shadow-sm)',
                }}
              >
                <span>切换项目</span>
                <ChevronDown
                  size={13}
                  className="transition-transform duration-150"
                  style={{ transform: switcherOpen ? 'rotate(180deg)' : 'rotate(0deg)' }}
                />
              </button>

              {switcherOpen && (
                <div
                  className="absolute right-0 mt-2 w-60 max-h-80 overflow-y-auto rounded-2xl p-1.5 z-20 space-y-0.5"
                  style={{
                    background: 'var(--cockpit-card)',
                    boxShadow: 'var(--cockpit-shadow-hover)',
                  }}
                >
                  {activePeers.map((item) => {
                    const active = item.id === selectedProject.id
                    const tone = getDomainTone(item.domain)
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => {
                          setSelectedId(item.id)
                          setSwitcherOpen(false)
                        }}
                        className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs text-left sidebar-row cursor-pointer"
                        style={{
                          background: active ? 'var(--bg-active)' : undefined,
                          fontWeight: active ? 600 : 400,
                        }}
                      >
                        <span className="inline-flex items-center gap-2 min-w-0">
                          <span
                            className="w-1.5 h-1.5 rounded-full shrink-0"
                            style={{ background: tone.accent }}
                          />
                          <span className="truncate">{item.name}</span>
                        </span>
                        <span className="text-[11px] shrink-0" style={{ color: tone.text }}>
                          {item.domain}
                        </span>
                      </button>
                    )
                  })}
                  {archivedPeers.length > 0 && (
                    <>
                      <div
                        className="px-3 pt-2 pb-1 text-[10px] font-medium"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        已结项档案
                      </div>
                      {archivedPeers.map((item) => {
                        const active = item.id === selectedProject.id
                        const tone = getDomainTone(item.domain)
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => {
                              setSelectedId(item.id)
                              setSwitcherOpen(false)
                            }}
                            className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-xs text-left sidebar-row cursor-pointer opacity-75"
                            style={{
                              background: active ? 'var(--bg-active)' : undefined,
                              fontWeight: active ? 600 : 400,
                            }}
                          >
                            <span className="inline-flex items-center gap-2 min-w-0">
                              <span
                                className="w-1.5 h-1.5 rounded-full shrink-0"
                                style={{ background: tone.accent }}
                              />
                              <span className="truncate">{item.name}</span>
                            </span>
                            <span className="text-[11px] shrink-0" style={{ color: 'var(--text-muted)' }}>
                              {item.domain}
                            </span>
                          </button>
                        )
                      })}
                    </>
                  )}
                </div>
              )}
            </div>
          )}

          <button
            type="button"
            onClick={() => void loadState(true)}
            disabled={refreshing}
            aria-label="刷新项目驾驶舱"
            className="w-9 h-9 rounded-full flex items-center justify-center pressable cursor-pointer"
            style={{
              background: 'var(--cockpit-card)',
              color: 'var(--text-secondary)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <RefreshCw size={14} className={refreshing ? 'animate-spin' : ''} />
          </button>
        </div>
      </header>

      {/* Body */}
      <div className={refreshing ? 'ledger-refreshing' : ''}>
        {loading && !state ? (
          <CockpitSkeleton />
        ) : !state || state.projects.length === 0 ? (
          <div className="cockpit-card rounded-3xl p-10 text-center space-y-2 animate-stagger-in">
            <div className="text-sm font-medium">项目驾驶舱暂无项目</div>
            <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
              直接对 Donut 说出你想追踪的项目、硬截止或待办，副驾驶会自动写入这里。
            </p>
          </div>
        ) : selectedProject ? (
          <CockpitProjectFocus project={selectedProject} />
        ) : (
          <CockpitOverview
            state={state}
            activeDomain={activeDomain}
            sortMode={sortMode}
            replayKey={replayKey}
            onChangeDomain={setActiveDomain}
            onChangeSort={setSortMode}
            onOpenProject={setSelectedId}
          />
        )}
      </div>
    </div>
  )
}
