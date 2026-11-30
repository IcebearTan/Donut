import { useMemo } from 'react'
import { ArrowRight, Check } from 'lucide-react'
import type { CockpitState } from '../../../api/client'
import { useAnimatedNumber } from '../ledger/useAnimatedNumber'
import {
  COCKPIT_CARD_STYLE,
  COCKPIT_WELL_STYLE,
  CockpitPhaseRail,
  formatDaysLeft,
  isDdlUrgent,
  sortCockpitProjects,
} from './cockpitMeta'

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
  const { summary, today_resolved: todayResolved, domains, projects } = state
  const nearest = summary.nearest_ddl

  const animResolved = Math.round(useAnimatedNumber(summary.today_resolved_count, { replayKey }))
  const animProjects = Math.round(useAnimatedNumber(summary.active_projects_count, { replayKey }))
  const animTodos = Math.round(useAnimatedNumber(summary.active_todos_count, { replayKey }))
  const animDays = Math.round(
    useAnimatedNumber(nearest ? Math.abs(nearest.days_left) : 0, {
      disabled: !nearest,
      replayKey,
    }),
  )

  const domainOptions = useMemo(() => ['全部', ...domains], [domains])
  const visibleProjects = useMemo(() => {
    const filtered =
      activeDomain === '全部' ? projects : projects.filter((p) => p.domain === activeDomain)
    return sortCockpitProjects(filtered, sortMode)
  }, [projects, activeDomain, sortMode])

  return (
    <div className="space-y-4 animate-slide-from-left">
      {/* 4 Separate Uniform Top Metric Cards */}
      <section className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div
          className="rounded-3xl p-5 animate-stagger-in"
          style={{ ...COCKPIT_CARD_STYLE, animationDelay: '0ms' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            今日已解决
          </div>
          <div className="mt-2 flex items-baseline gap-1">
            <span
              className="text-2xl font-semibold tracking-tight tabular-nums"
              style={{ color: 'var(--success)' }}
            >
              {animResolved}
            </span>
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              项
            </span>
          </div>
        </div>

        <div
          className="rounded-3xl p-5 animate-stagger-in"
          style={{ ...COCKPIT_CARD_STYLE, animationDelay: '35ms' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            活跃项目
          </div>
          <div className="mt-2 flex items-baseline gap-1">
            <span className="text-2xl font-semibold tracking-tight tabular-nums">
              {animProjects}
            </span>
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              个
            </span>
          </div>
        </div>

        <div
          className="rounded-3xl p-5 animate-stagger-in"
          style={{ ...COCKPIT_CARD_STYLE, animationDelay: '70ms' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            当前待办
          </div>
          <div className="mt-2 flex items-baseline gap-1">
            <span className="text-2xl font-semibold tracking-tight tabular-nums">{animTodos}</span>
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              项
            </span>
          </div>
        </div>

        <button
          type="button"
          disabled={!nearest}
          onClick={() => nearest && onOpenProject(nearest.project_id)}
          className="rounded-3xl p-5 text-left pressable animate-stagger-in disabled:cursor-default cursor-pointer"
          style={{ ...COCKPIT_CARD_STYLE, animationDelay: '105ms' }}
        >
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            最近截止
          </div>
          {nearest ? (
            <div className="mt-2 flex items-baseline gap-1.5 min-w-0">
              <span
                className="text-2xl font-semibold tracking-tight tabular-nums shrink-0"
                style={{ color: isDdlUrgent(nearest.days_left) ? 'var(--danger)' : 'var(--text-primary)' }}
              >
                {nearest.days_left < 0 ? `-${animDays}` : animDays}
                <span className="text-xs font-normal ml-0.5">天</span>
              </span>
              <span className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
                {nearest.project_name}
              </span>
            </div>
          ) : (
            <div className="mt-2 text-lg font-medium" style={{ color: 'var(--text-muted)' }}>
              无硬截止
            </div>
          )}
        </button>
      </section>

      {/* Compact Today Resolved Strip */}
      <section
        className="rounded-3xl px-5 py-3.5 animate-stagger-in"
        style={{ ...COCKPIT_CARD_STYLE, animationDelay: '120ms' }}
      >
        {todayResolved.length === 0 ? (
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            今日暂未记入已解决事项
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2">
            {todayResolved.map((item) => (
              <button
                key={`${item.project_id}-${item.task_id}`}
                type="button"
                onClick={() => onOpenProject(item.project_id)}
                className="flex items-center justify-between gap-2 text-xs min-w-0 text-left hover:opacity-85 transition cursor-pointer"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className="w-4 h-4 rounded-full flex items-center justify-center shrink-0"
                    style={{
                      background: 'color-mix(in srgb, var(--success) 14%, transparent)',
                      color: 'var(--success)',
                    }}
                  >
                    <Check size={10} strokeWidth={3} />
                  </span>
                  <span className="truncate" style={{ color: 'var(--text-primary)' }}>
                    {item.title}
                  </span>
                </div>
                <span className="shrink-0" style={{ color: 'var(--text-muted)' }}>
                  {item.project_name}
                </span>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* Domain Filter + Sort */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
        <div className="flex flex-wrap gap-1.5">
          {domainOptions.map((domain) => {
            const active = activeDomain === domain
            return (
              <button
                key={domain}
                type="button"
                onClick={() => onChangeDomain(domain)}
                className="px-3.5 py-1.5 rounded-full text-xs pressable cursor-pointer"
                style={{
                  background: active ? 'var(--accent)' : 'var(--bg-surface)',
                  color: active ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                  border: active ? '1px solid transparent' : '1px solid var(--border-subtle)',
                  fontWeight: active ? 500 : 400,
                }}
              >
                {domain}
              </button>
            )
          })}
        </div>

        <div
          className="inline-flex p-0.5 rounded-full text-xs"
          style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
        >
          {(['urgency', 'default'] as const).map((mode) => {
            const active = sortMode === mode
            return (
              <button
                key={mode}
                type="button"
                onClick={() => onChangeSort(mode)}
                className="px-2.5 py-1 rounded-full pressable cursor-pointer"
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

      {/* Project Cards Grid */}
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {visibleProjects.map((p, idx) => {
          const urgent = isDdlUrgent(p.ddl?.days_left)
          const subCounts = [
            p.counts.doing > 0 ? `${p.counts.doing} 进行中` : '',
            p.counts.waiting > 0 ? `${p.counts.waiting} 等待` : '',
            p.counts.parked > 0 ? `${p.counts.parked} 停放` : '',
          ]
            .filter(Boolean)
            .join(' · ')

          return (
            <article
              key={p.id}
              onClick={() => onOpenProject(p.id)}
              className="group rounded-3xl p-5 flex flex-col justify-between gap-4 pressable animate-stagger-in cursor-pointer"
              style={{
                ...COCKPIT_CARD_STYLE,
                animationDelay: `${Math.min(idx * 45, 270)}ms`,
              }}
            >
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 min-w-0">
                  <h2 className="text-base font-semibold tracking-tight truncate">{p.name}</h2>
                  <span
                    className="px-2 py-0.5 rounded-full text-xs shrink-0"
                    style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
                  >
                    {p.domain}
                  </span>
                </div>
                <ArrowRight
                  size={14}
                  className="opacity-0 group-hover:opacity-100 transition-opacity shrink-0"
                  style={{ color: 'var(--text-muted)' }}
                />
              </div>

              <div className="grid grid-cols-12 gap-2.5">
                <div
                  className="col-span-7 rounded-2xl p-3.5 flex flex-col justify-between gap-1"
                  style={COCKPIT_WELL_STYLE}
                >
                  {p.ddl ? (
                    <>
                      <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
                        {p.ddl.label}
                      </div>
                      <div
                        className="text-2xl font-semibold tracking-tight tabular-nums leading-tight"
                        style={{ color: urgent ? 'var(--danger)' : 'var(--text-primary)' }}
                      >
                        {formatDaysLeft(p.ddl.days_left)}
                      </div>
                      <div className="text-xs font-mono" style={{ color: 'var(--text-muted)' }}>
                        {p.ddl.date}
                      </div>
                    </>
                  ) : (
                    <>
                      <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                        截止日期
                      </div>
                      <div
                        className="text-lg font-medium py-1"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        无硬截止
                      </div>
                      <div className="text-xs">&nbsp;</div>
                    </>
                  )}
                </div>

                <div
                  className="col-span-5 rounded-2xl p-3.5 flex flex-col justify-between gap-1"
                  style={COCKPIT_WELL_STYLE}
                >
                  <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                    待办
                  </div>
                  <div className="text-2xl font-semibold tracking-tight tabular-nums leading-tight">
                    {p.counts.active}
                    <span
                      className="text-xs font-normal ml-1"
                      style={{ color: 'var(--text-muted)' }}
                    >
                      项
                    </span>
                  </div>
                  <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
                    {subCounts || '暂无进行中'}
                  </div>
                </div>
              </div>

              <div
                className="rounded-2xl px-3.5 py-2.5 flex items-center justify-between gap-3"
                style={COCKPIT_WELL_STYLE}
              >
                <span className="text-xs font-medium truncate">{p.next_node.label}</span>
                <span
                  className="px-2 py-0.5 rounded-full text-xs font-mono shrink-0"
                  style={{ background: 'var(--bg-surface)', color: 'var(--text-primary)' }}
                >
                  {p.next_node.date}
                </span>
              </div>

              <div
                className="pt-2.5 flex items-center justify-between gap-3"
                style={{ borderTop: '1px solid var(--border-subtle)' }}
              >
                <div className="min-w-0">
                  <CockpitPhaseRail phases={p.phases} />
                </div>
                <span
                  className="text-xs tabular-nums font-medium shrink-0"
                  style={{ color: 'var(--success)' }}
                >
                  已解决 {p.counts.resolved_total}
                </span>
              </div>
            </article>
          )
        })}
      </section>
    </div>
  )
}
