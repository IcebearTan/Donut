import { useMemo } from 'react'
import { Check, CheckCircle2 } from 'lucide-react'
import type { CockpitState } from '../../../api/client'
import { CockpitKpiStrip } from './CockpitKpiStrip'
import { CockpitProjectCard } from './CockpitProjectCard'
import { sortCockpitProjects } from './cockpitMeta'
import { getDomainTone } from './cockpitPalette'

interface Props {
  state: CockpitState
  activeDomain: string
  sortMode: 'urgency' | 'default'
  replayKey: number
  onChangeDomain: (domain: string) => void
  onChangeSort: (mode: 'urgency' | 'default') => void
  onOpenProject: (projectId: string) => void
}

export function CockpitOverview({
  state,
  activeDomain,
  sortMode,
  replayKey,
  onChangeDomain,
  onChangeSort,
  onOpenProject,
}: Props) {
  const { today_resolved: todayResolved, domains, projects } = state

  const domainOptions = useMemo(() => ['全部', ...domains], [domains])

  const domainCounts = useMemo(() => {
    const map: Record<string, number> = { 全部: projects.length }
    for (const p of projects) {
      map[p.domain] = (map[p.domain] || 0) + 1
    }
    return map
  }, [projects])

  const visibleProjects = useMemo(() => {
    const filtered =
      activeDomain === '全部' ? projects : projects.filter((p) => p.domain === activeDomain)
    return sortCockpitProjects(filtered, sortMode)
  }, [projects, activeDomain, sortMode])

  return (
    <div className="space-y-5 animate-slide-from-left">
      {/* 1. Upgraded Notion-Style KPI Strip */}
      <CockpitKpiStrip state={state} replayKey={replayKey} onOpenProject={onOpenProject} />

      {/* 2. Today Resolved Strip */}
      <section
        className="cockpit-card rounded-2xl px-5 py-3.5 animate-stagger-in"
        style={{
          animationDelay: '130ms',
          background:
            todayResolved.length > 0
              ? 'linear-gradient(90deg, color-mix(in srgb, var(--notion-emerald-bg) 42%, var(--bg-surface)) 0%, var(--bg-surface) 55%)'
              : 'var(--cockpit-canvas)',
        }}
      >
        {todayResolved.length === 0 ? (
          <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--text-muted)' }}>
            <CheckCircle2 size={14} style={{ color: 'var(--text-muted)' }} />
            <span>今日暂未记入已解决事项</span>
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-medium"
                  style={{
                    background: 'var(--notion-emerald-bg)',
                    color: 'var(--notion-emerald-text)',
                  }}
                >
                  <CheckCircle2 size={11} />
                  今日推进记录
                </span>
                <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
                  共完成 {todayResolved.length} 项
                </span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
              {todayResolved.map((item) => (
                <button
                  key={`${item.project_id}-${item.task_id}`}
                  type="button"
                  onClick={() => onOpenProject(item.project_id)}
                  className="flex items-center justify-between gap-2 text-xs min-w-0 text-left hover:opacity-80 transition cursor-pointer"
                >
                  <div className="flex items-center gap-2 min-w-0">
                    <span
                      className="w-4 h-4 rounded-md flex items-center justify-center shrink-0"
                      style={{
                        background: 'var(--notion-emerald-bg)',
                        color: 'var(--notion-emerald-text)',
                      }}
                    >
                      <Check size={10} strokeWidth={3} />
                    </span>
                    <span className="truncate font-medium" style={{ color: 'var(--text-primary)' }}>
                      {item.title}
                    </span>
                  </div>
                  <span
                    className="px-2 py-0.5 rounded text-[11px] shrink-0"
                    style={{
                      background: 'var(--bg-elevated)',
                      color: 'var(--text-secondary)',
                    }}
                  >
                    {item.project_name}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* 3. Notion-Style Color-Coded Domain Filter + Sort */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-0.5">
        <div className="flex flex-wrap gap-1.5">
          {domainOptions.map((domain) => {
            const active = activeDomain === domain
            const isAll = domain === '全部'
            const tone = getDomainTone(domain)
            const count = domainCounts[domain] ?? 0
            return (
              <button
                key={domain}
                type="button"
                onClick={() => onChangeDomain(domain)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs pressable cursor-pointer"
                style={
                  active
                    ? isAll
                      ? {
                          background: 'var(--accent)',
                          color: 'var(--accent-contrast)',
                          border: '1px solid transparent',
                          fontWeight: 600,
                        }
                      : {
                          background: tone.bg,
                          color: tone.text,
                          border: `1px solid ${tone.border}`,
                          fontWeight: 600,
                        }
                    : {
                        background: 'var(--bg-surface)',
                        color: 'var(--text-secondary)',
                        border: '1px solid var(--border-subtle)',
                        fontWeight: 400,
                      }
                }
              >
                {!isAll && (
                  <span
                    className="w-2 h-2 rounded-full shrink-0"
                    style={{ background: tone.accent }}
                  />
                )}
                <span>{domain}</span>
                <span
                  className="text-[11px] tabular-nums opacity-70"
                  style={{ color: active && !isAll ? tone.text : undefined }}
                >
                  {count}
                </span>
              </button>
            )
          })}
        </div>

        <div
          className="inline-flex p-0.5 rounded-lg text-xs"
          style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
        >
          {(['urgency', 'default'] as const).map((mode) => {
            const active = sortMode === mode
            return (
              <button
                key={mode}
                type="button"
                onClick={() => onChangeSort(mode)}
                className="px-3 py-1 rounded-md pressable cursor-pointer"
                style={{
                  background: active ? 'var(--bg-surface)' : 'transparent',
                  color: active ? 'var(--text-primary)' : 'var(--text-muted)',
                  fontWeight: active ? 500 : 400,
                  boxShadow: active ? 'var(--shadow-sm)' : 'none',
                }}
              >
                {mode === 'urgency' ? '紧迫度' : '默认'}
              </button>
            )
          })}
        </div>
      </div>

      {/* 4. Project Cards Grid */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {visibleProjects.map((project, idx) => (
          <CockpitProjectCard
            key={project.id}
            project={project}
            index={idx}
            onOpenProject={onOpenProject}
          />
        ))}
      </section>
    </div>
  )
}
