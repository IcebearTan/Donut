import { useCallback, useEffect, useState } from 'react'
import { LayoutGrid, RefreshCw } from 'lucide-react'
import { api, type CockpitState } from '../../../api/client'
import { PORTAL_RESUME_EVENT } from '../../../hooks/usePortalRealtime'
import { CockpitOverview } from './CockpitOverview'
import { CockpitProjectFocus } from './CockpitProjectFocus'
import { COCKPIT_CARD_STYLE } from './cockpitMeta'

interface Props {
  userId: string
  onToast: (msg: string) => void
}

function CockpitSkeleton() {
  return (
    <div className="space-y-4" aria-hidden="true">
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {[0, 1, 2, 3].map((i) => (
          <div
            key={i}
            className="h-24 rounded-3xl animate-soft-breathe"
            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
          />
        ))}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {[0, 1].map((i) => (
          <div
            key={i}
            className="h-56 rounded-3xl animate-soft-breathe"
            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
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
  const [activeTab, setActiveTab] = useState<'overview' | 'detail'>('overview')
  const [activeDomain, setActiveDomain] = useState('全部')
  const [sortMode, setSortMode] = useState<'urgency' | 'default'>('urgency')
  const [selectedId, setSelectedId] = useState('')

  const loadState = useCallback(
    async (manual = false) => {
      if (manual) setRefreshing(true)
      try {
        const next = await api.getCockpitState()
        setState(next)
        setSelectedId((cur) => {
          if (cur && next.projects.some((p) => p.id === cur)) return cur
          return next.projects[0]?.id || ''
        })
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
    void loadState(false)
  }, [userId, loadState])

  useEffect(() => {
    const onResume = () => void loadState(false)
    window.addEventListener(PORTAL_RESUME_EVENT, onResume)
    return () => window.removeEventListener(PORTAL_RESUME_EVENT, onResume)
  }, [loadState])

  function handleOpenProject(projectId: string) {
    setSelectedId(projectId)
    setActiveTab('detail')
  }

  return (
    <div data-testid="cockpit-tab" className="space-y-5">
      {/* Header */}
      <header
        className="flex items-center justify-between gap-4 pb-4"
        style={{ borderBottom: '1px solid var(--border-subtle)' }}
      >
        <div className="flex items-center gap-3 min-w-0">
          <div
            className="w-9 h-9 rounded-2xl flex items-center justify-center shrink-0"
            style={COCKPIT_CARD_STYLE}
          >
            <LayoutGrid size={17} style={{ color: 'var(--text-primary)' }} />
          </div>
          <h1 className="text-xl font-semibold tracking-tight truncate">项目驾驶舱</h1>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <div
            className="inline-flex p-1 rounded-full"
            style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
          >
            {(['overview', 'detail'] as const).map((tab) => {
              const active = activeTab === tab
              const disabled = tab === 'detail' && (!state || state.projects.length === 0)
              return (
                <button
                  key={tab}
                  type="button"
                  disabled={disabled}
                  onClick={() => setActiveTab(tab)}
                  className="px-4 py-1.5 rounded-full text-xs pressable cursor-pointer disabled:opacity-40 disabled:cursor-default"
                  style={{
                    background: active ? 'var(--bg-surface)' : 'transparent',
                    color: active ? 'var(--text-primary)' : 'var(--text-muted)',
                    fontWeight: active ? 500 : 400,
                    boxShadow: active ? 'var(--shadow-sm)' : 'none',
                  }}
                >
                  {tab === 'overview' ? '总览' : '项目聚焦'}
                </button>
              )
            })}
          </div>

          <button
            type="button"
            onClick={() => void loadState(true)}
            disabled={refreshing}
            aria-label="刷新项目驾驶舱"
            className="w-9 h-9 rounded-full flex items-center justify-center pressable cursor-pointer"
            style={{ ...COCKPIT_CARD_STYLE, color: 'var(--text-secondary)' }}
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
          <div
            className="rounded-3xl p-10 text-center space-y-2 animate-stagger-in"
            style={COCKPIT_CARD_STYLE}
          >
            <div className="text-sm font-medium">项目驾驶舱暂无项目</div>
            <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
              直接对 Donut 说出你想追踪的项目、硬截止或从 Notion 同步，副驾驶会通过 API 自动写入这里。
            </p>
          </div>
        ) : activeTab === 'overview' ? (
          <CockpitOverview
            state={state}
            activeDomain={activeDomain}
            sortMode={sortMode}
            replayKey={replayKey}
            onChangeDomain={setActiveDomain}
            onChangeSort={setSortMode}
            onOpenProject={handleOpenProject}
          />
        ) : (
          <CockpitProjectFocus
            projects={state.projects}
            selectedId={selectedId}
            onSelectProject={setSelectedId}
          />
        )}
      </div>
    </div>
  )
}
