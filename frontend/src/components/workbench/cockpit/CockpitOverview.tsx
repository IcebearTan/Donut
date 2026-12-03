import { useMemo } from 'react'
import type { CockpitProject, CockpitState } from '../../../api/client'
import { SlidingTabs } from '../../ui/SlidingTabs'
import { CockpitKpiStrip } from './CockpitKpiStrip'
import { CockpitProjectCard } from './CockpitProjectCard'
import { CockpitQuietList } from './CockpitQuietList'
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

function isFocusedProject(p: CockpitProject): boolean {
  return Boolean(p.ddl) || p.counts.active > 0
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
  const { domains, projects } = state

  const domainOptions = useMemo(() => ['全部', ...domains], [domains])

  const activePool = useMemo(
    () => projects.filter((p) => p.status !== '已结项'),
    [projects],
  )

  const domainCounts = useMemo(() => {
    const map: Record<string, number> = { 全部: activePool.length }
    for (const p of activePool) {
      map[p.domain] = (map[p.domain] || 0) + 1
    }
    return map
  }, [activePool])

  const totalFocusCount = useMemo(
    () => activePool.filter(isFocusedProject).length,
    [activePool],
  )

  const { focusedProjects, quietProjects, archivedProjects } = useMemo(() => {
    const filteredActive =
      activeDomain === '全部' ? activePool : activePool.filter((p) => p.domain === activeDomain)
    const sorted = sortCockpitProjects(filteredActive, sortMode)
    const focused = sorted.filter(isFocusedProject)
    const quiet = sorted.filter((p) => !isFocusedProject(p))
    const archived = projects.filter(
      (p) => p.status === '已结项' && (activeDomain === '全部' || p.domain === activeDomain),
    )
    return { focusedProjects: focused, quietProjects: quiet, archivedProjects: archived }
  }, [activePool, projects, activeDomain, sortMode])

  return (
    <div className="space-y-6 animate-slide-from-left">
      {/* 1. Asymmetric 5:7 Hero Contrast Center + Unified Metrics */}
      <CockpitKpiStrip
        state={state}
        replayKey={replayKey}
        focusProjectCount={totalFocusCount}
        onOpenProject={onOpenProject}
      />

      {/* 2. Restrained Monochrome Domain Filter + Sort */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SlidingTabs<string>
          variant="pill"
          layout="wrap"
          rounded="full"
          size="sm"
          buttonClassName="!px-3.5 pressable"
          value={activeDomain}
          onChange={onChangeDomain}
          items={domainOptions.map((domain) => {
            const active = activeDomain === domain
            const isAll = domain === '全部'
            const tone = getDomainTone(domain)
            const count = domainCounts[domain] ?? 0
            return {
              id: domain,
              label: domain,
              icon: !isAll ? (
                <span
                  className="w-1.5 h-1.5 rounded-full shrink-0"
                  style={{ background: active ? 'var(--accent-contrast)' : tone.accent }}
                />
              ) : undefined,
              badge: <span className="text-[11px] tabular-nums opacity-60">{count}</span>,
            }
          })}
        />

        <SlidingTabs<'urgency' | 'default'>
          rounded="full"
          size="sm"
          className="!p-0.5"
          buttonClassName="!px-3 !py-1 pressable"
          value={sortMode}
          onChange={onChangeSort}
          items={[
            { id: 'urgency', label: '紧迫度', activeBg: 'var(--cockpit-card)' },
            { id: 'default', label: '默认', activeBg: 'var(--cockpit-card)' },
          ]}
        />
      </div>

      {/* 3. Primary Gallery: Active / DDL-Bearing Projects */}
      {focusedProjects.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-baseline justify-between px-1">
            <h3
              className="text-xs font-medium tracking-wide"
              style={{ color: 'var(--text-muted)' }}
            >
              重点推进
            </h3>
            <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {focusedProjects.length} 个项目
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {focusedProjects.map((project, idx) => (
              <CockpitProjectCard
                key={project.id}
                project={project}
                index={idx}
                onOpenProject={onOpenProject}
              />
            ))}
          </div>
        </section>
      )}

      {/* 4. Secondary Directory: Quiet / Cleared + Collapsible Archived Projects */}
      <CockpitQuietList
        projects={quietProjects}
        archivedProjects={archivedProjects}
        onOpenProject={onOpenProject}
      />
    </div>
  )
}
