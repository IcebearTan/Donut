import { useState } from 'react'
import { Check, ChevronDown } from 'lucide-react'
import type { CockpitProject } from '../../../api/client'
import {
  COCKPIT_CARD_STYLE,
  COCKPIT_WELL_STYLE,
  CockpitPhaseRail,
  formatDaysLeft,
  formatShortDate,
  isDdlUrgent,
} from './cockpitMeta'
import { getDomainTone } from './cockpitPalette'

interface Props {
  projects: CockpitProject[]
  selectedId: string
  onSelectProject: (projectId: string) => void
}

export function CockpitProjectFocus({ projects, selectedId, onSelectProject }: Props) {
  const [showHistory, setShowHistory] = useState(false)
  const project = projects.find((p) => p.id === selectedId) || projects[0]
  if (!project) return null

  const urgent = isDdlUrgent(project.ddl?.days_left)
  const projectTone = getDomainTone(project.domain)
  const ProjectIcon = projectTone.Icon

  return (
    <div className="space-y-4 animate-slide-from-right">
      {/* Project Switcher Pills */}
      <div className="flex flex-wrap items-center gap-1.5">
        {projects.map((item) => {
          const active = item.id === project.id
          const itemTone = getDomainTone(item.domain)
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onSelectProject(item.id)
                setShowHistory(false)
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs pressable cursor-pointer"
              style={
                active
                  ? {
                      background: itemTone.bg,
                      color: itemTone.text,
                      border: `1px solid ${itemTone.border}`,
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
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ background: itemTone.accent }}
              />
              <span>{item.name}</span>
            </button>
          )
        })}
      </div>

      {/* Project Focus Hero Card */}
      <section className="cockpit-card rounded-2xl overflow-hidden animate-stagger-in">
        <div
          className="p-5 flex flex-col sm:flex-row sm:items-start justify-between gap-4"
          style={{
            background: `linear-gradient(180deg, color-mix(in srgb, ${projectTone.bg} 70%, var(--bg-surface)) 0%, var(--bg-surface) 100%)`,
          }}
        >
          <div className="flex items-start gap-3 min-w-0">
            <span
              className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0 mt-0.5"
              style={{
                background: projectTone.bg,
                color: projectTone.text,
                border: `1px solid ${projectTone.border}`,
              }}
            >
              <ProjectIcon size={18} strokeWidth={2} />
            </span>
            <div className="space-y-1.5 min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <h2 className="text-xl font-semibold tracking-tight">{project.name}</h2>
                <span
                  className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium"
                  style={{
                    background: projectTone.bg,
                    color: projectTone.text,
                    border: `1px solid ${projectTone.border}`,
                  }}
                >
                  <span
                    className="w-1.5 h-1.5 rounded-full"
                    style={{ background: projectTone.accent }}
                  />
                  {project.domain}
                </span>
              </div>
              {project.north_star && (
                <p className="text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                  {project.north_star}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-5 shrink-0">
            {project.ddl && (
              <>
                <div className="text-right">
                  <div className="text-xs font-mono" style={{ color: 'var(--text-muted)' }}>
                    {project.ddl.date}
                  </div>
                  <div
                    className="text-2xl font-bold tabular-nums leading-tight"
                    style={{ color: urgent ? 'var(--notion-rose-text)' : 'var(--text-primary)' }}
                  >
                    {formatDaysLeft(project.ddl.days_left)}
                  </div>
                </div>
                <div className="w-px h-9" style={{ background: 'var(--border-subtle)' }} />
              </>
            )}
            <div className="text-right">
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                待办
              </div>
              <div className="text-2xl font-bold tabular-nums leading-tight">
                {project.counts.active}
              </div>
            </div>
            <div className="w-px h-9" style={{ background: 'var(--border-subtle)' }} />
            <div className="text-right">
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                已解决
              </div>
              <div
                className="text-2xl font-bold tabular-nums leading-tight"
                style={{ color: 'var(--notion-emerald-text)' }}
              >
                {project.counts.resolved_total}
              </div>
            </div>
          </div>
        </div>

        <div
          className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3"
          style={{ borderTop: '1px solid var(--border-subtle)', background: 'var(--bg-surface)' }}
        >
          <CockpitPhaseRail phases={project.phases} accentColor={projectTone.accent} />
          <div
            className="inline-flex items-center gap-2 px-3 py-1 rounded-lg text-xs max-w-full"
            style={COCKPIT_WELL_STYLE}
          >
            <span className="font-mono shrink-0" style={{ color: 'var(--text-muted)' }}>
              {project.next_node.date}
            </span>
            <span className="font-medium truncate">{project.next_node.label}</span>
          </div>
        </div>
      </section>

      {/* Dual-Column Handoff Workspace */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left: Stage-Grouped Tasks */}
        <section className="lg:col-span-7 space-y-4">
          {project.groups.length === 0 ? (
            <div
              className="rounded-3xl p-6 text-center text-xs"
              style={{ ...COCKPIT_CARD_STYLE, color: 'var(--text-muted)' }}
            >
              该项目暂未记录具体事项
            </div>
          ) : (
            project.groups.map((group, gIdx) => {
              const doneInGroup = group.items.filter((t) => t.status === '已完成').length
              return (
                <div
                  key={group.name}
                  className="rounded-3xl overflow-hidden animate-stagger-in"
                  style={{ ...COCKPIT_CARD_STYLE, animationDelay: `${Math.min(gIdx * 45, 220)}ms` }}
                >
                  <div
                    className="px-5 py-3 flex items-center justify-between"
                    style={{ borderBottom: '1px solid var(--border-subtle)' }}
                  >
                    <span className="text-xs font-semibold tracking-tight">{group.name}</span>
                    <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      已解决 {doneInGroup} / {group.items.length}
                    </span>
                  </div>

                  <div>
                    {group.items.map((item, iIdx) => {
                      const isDone = item.status === '已完成'
                      const isWaiting = item.status === '等待中'
                      const isHardDdl =
                        Boolean(item.deadline) && item.deadline_nature === '已确认硬截止'
                      return (
                        <div
                          key={item.id}
                          className="px-5 py-3.5 space-y-1 transition-opacity"
                          style={{
                            opacity: item.parked ? 0.45 : 1,
                            borderTop: iIdx > 0 ? '1px solid var(--border-subtle)' : 'none',
                          }}
                        >
                          <div className="flex items-start justify-between gap-3">
                            <div className="flex items-center gap-2.5 min-w-0">
                              {isDone ? (
                                <span
                                  className="w-4 h-4 rounded-full flex items-center justify-center shrink-0"
                                  style={{
                                    background: 'color-mix(in srgb, var(--success) 14%, transparent)',
                                    color: 'var(--success)',
                                  }}
                                >
                                  <Check size={10} strokeWidth={3} />
                                </span>
                              ) : (
                                <span
                                  className="w-2 h-2 ml-1 rounded-full shrink-0"
                                  style={{
                                    background:
                                      item.status === '进行中'
                                        ? 'var(--text-primary)'
                                        : isWaiting
                                          ? '#d97706'
                                          : 'transparent',
                                    border:
                                      item.status === '待办'
                                        ? '1.5px solid var(--text-muted)'
                                        : 'none',
                                  }}
                                />
                              )}
                              <span
                                className={`text-sm font-medium ${isDone ? 'line-through' : ''}`}
                                style={{
                                  color: isDone ? 'var(--text-muted)' : 'var(--text-primary)',
                                }}
                              >
                                {item.title}
                              </span>
                            </div>

                            <div className="flex items-center gap-1.5 shrink-0">
                              {item.deadline && (
                                <span
                                  className="px-2 py-0.5 rounded-full text-xs font-mono font-medium"
                                  style={
                                    isHardDdl
                                      ? {
                                          background:
                                            'color-mix(in srgb, var(--danger) 12%, transparent)',
                                          color: 'var(--danger)',
                                        }
                                      : {
                                          background: 'var(--bg-elevated)',
                                          color: 'var(--text-muted)',
                                        }
                                  }
                                >
                                  {formatShortDate(item.deadline)}
                                </span>
                              )}
                              {item.parked ? (
                                <span
                                  className="px-2 py-0.5 rounded-full text-xs"
                                  style={{
                                    background: 'var(--bg-elevated)',
                                    color: 'var(--text-muted)',
                                  }}
                                >
                                  停放
                                </span>
                              ) : (
                                isWaiting && (
                                  <span
                                    className="px-2 py-0.5 rounded-full text-xs"
                                    style={{
                                      background: 'rgba(217, 119, 6, 0.14)',
                                      color: '#d97706',
                                    }}
                                  >
                                    等待
                                  </span>
                                )
                              )}
                            </div>
                          </div>

                          {item.note && (
                            <p
                              className="text-xs pl-6 leading-relaxed"
                              style={{ color: 'var(--text-muted)' }}
                            >
                              {item.note}
                            </p>
                          )}
                        </div>
                      )
                    })}
                  </div>
                </div>
              )
            })
          )}
        </section>

        {/* Right: Structured Live Snapshot + Smooth Collapsible History */}
        <aside className="lg:col-span-5 space-y-4">
          <div
            className="rounded-3xl p-5 space-y-4 animate-stagger-in"
            style={{ ...COCKPIT_CARD_STYLE, animationDelay: '60ms' }}
          >
            <h3 className="text-xs font-semibold tracking-tight">思路快照</h3>
            <div className="space-y-4 text-xs leading-relaxed">
              <SnapshotBlock
                label="已确认"
                dotColor="var(--success)"
                labelColor="var(--success)"
                items={project.snapshot.facts}
              />
              <SnapshotBlock
                label="卡点"
                dotColor="#d97706"
                labelColor="#d97706"
                items={project.snapshot.blockers}
                withDivider
              />
              <SnapshotBlock
                label="决策"
                dotColor="var(--text-muted)"
                labelColor="var(--text-primary)"
                items={project.snapshot.decisions}
                mutedItems
                withDivider
              />
            </div>
          </div>

          {project.history.length > 0 && (
            <div className="rounded-3xl overflow-hidden" style={COCKPIT_CARD_STYLE}>
              <button
                type="button"
                onClick={() => setShowHistory((v) => !v)}
                className="w-full px-5 py-3 flex items-center justify-between text-xs sidebar-row cursor-pointer"
                style={{ color: 'var(--text-muted)' }}
              >
                <span>推进记录（{project.history.length}）</span>
                <ChevronDown
                  size={14}
                  className="transition-transform duration-200"
                  style={{ transform: showHistory ? 'rotate(180deg)' : 'rotate(0deg)' }}
                />
              </button>
              <div className="accordion-grid" data-open={showHistory ? 'true' : 'false'}>
                <div className="accordion-inner">
                  <div
                    className="px-5 pb-4 pt-2.5 space-y-2.5"
                    style={{ borderTop: '1px solid var(--border-subtle)' }}
                  >
                    {project.history.map((h, idx) => (
                      <div key={`${h.date}-${idx}`} className="text-xs flex gap-3">
                        <span
                          className="font-mono shrink-0"
                          style={{ color: 'var(--text-muted)' }}
                        >
                          {formatShortDate(h.date)}
                        </span>
                        <span className="leading-relaxed" style={{ color: 'var(--text-primary)' }}>
                          {h.text}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}

function SnapshotBlock({
  label,
  dotColor,
  labelColor,
  items,
  mutedItems = false,
  withDivider = false,
}: {
  label: string
  dotColor: string
  labelColor: string
  items: string[]
  mutedItems?: boolean
  withDivider?: boolean
}) {
  return (
    <div
      className={withDivider ? 'pt-3 space-y-1.5' : 'space-y-1.5'}
      style={withDivider ? { borderTop: '1px solid var(--border-subtle)' } : undefined}
    >
      <div className="font-medium" style={{ color: labelColor }}>
        {label}
      </div>
      {items.length === 0 ? (
        <div style={{ color: 'var(--text-muted)' }}>暂无</div>
      ) : (
        <ul className="space-y-1">
          {items.map((text, idx) => (
            <li
              key={idx}
              className="flex items-start gap-2"
              style={{ color: mutedItems ? 'var(--text-secondary)' : 'var(--text-primary)' }}
            >
              <span
                className="w-1 h-1 rounded-full mt-2 shrink-0"
                style={{ background: dotColor }}
              />
              <span>{text}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
