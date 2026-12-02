import { useEffect, useRef, useState } from 'react'
import { ArrowLeft, Check, ChevronDown } from 'lucide-react'
import type { CockpitProject } from '../../../api/client'
import {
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
  onBack: () => void
}

export function CockpitProjectFocus({ projects, selectedId, onSelectProject, onBack }: Props) {
  const [showHistory, setShowHistory] = useState(false)
  const [switcherOpen, setSwitcherOpen] = useState(false)
  const switcherRef = useRef<HTMLDivElement | null>(null)
  const project = projects.find((p) => p.id === selectedId) || projects[0]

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

  if (!project) return null

  const urgent = isDdlUrgent(project.ddl?.days_left)
  const projectTone = getDomainTone(project.domain)
  const activePeers = projects.filter((p) => p.status !== '已结项')
  const archivedPeers = projects.filter((p) => p.status === '已结项')

  return (
    <div
      className="rounded-[28px] p-4 sm:p-6 space-y-5 animate-slide-from-right"
      style={{ background: 'var(--cockpit-stage)' }}
    >
      {/* Focused Action Bar: Back to Overview + Compact Optional Switcher */}
      <div className="flex items-center justify-between gap-3">
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 text-xs font-medium hover:opacity-75 transition cursor-pointer"
          style={{ color: 'var(--text-secondary)' }}
        >
          <ArrowLeft size={14} strokeWidth={2} />
          <span>全部项目总览</span>
          <span
            className="hidden sm:inline text-[11px] font-mono ml-1 opacity-55"
            style={{ color: 'var(--text-muted)' }}
          >
            Esc
          </span>
        </button>

        {projects.length > 1 && (
          <div ref={switcherRef} className="relative">
            <button
              type="button"
              onClick={() => setSwitcherOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs pressable cursor-pointer"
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
                  const active = item.id === project.id
                  const tone = getDomainTone(item.domain)
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        onSelectProject(item.id)
                        setShowHistory(false)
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
                      const active = item.id === project.id
                      const tone = getDomainTone(item.domain)
                      return (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => {
                            onSelectProject(item.id)
                            setShowHistory(false)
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
      </div>

      {/* Project Focus Hero Card */}
      <section className="cockpit-card rounded-3xl overflow-hidden animate-stagger-in">
        <div className="p-6 flex flex-col sm:flex-row sm:items-start justify-between gap-4">
          <div className="space-y-1.5 min-w-0">
            <div className="flex items-center gap-2.5 flex-wrap">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ background: projectTone.accent }}
              />
              <h2 className="text-xl font-semibold tracking-tight">{project.name}</h2>
              <span className="text-xs font-medium" style={{ color: projectTone.text }}>
                {project.domain}
              </span>
              {project.status && project.status !== '推进中' && (
                <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  · {project.status}
                </span>
              )}
            </div>
            {project.north_star && (
              <p className="text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                {project.north_star}
              </p>
            )}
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
            className="inline-flex items-center gap-2 px-3 py-1 rounded-full text-xs max-w-full"
            style={{ background: 'var(--bg-elevated)' }}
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
              className="cockpit-card rounded-3xl p-6 text-center text-xs"
              style={{ color: 'var(--text-muted)' }}
            >
              该项目暂未记录具体事项
            </div>
          ) : (
            project.groups.map((group, gIdx) => {
              const doneInGroup = group.items.filter((t) => t.status === '已完成').length
              return (
                <div
                  key={group.name}
                  className="cockpit-card rounded-3xl overflow-hidden animate-stagger-in"
                  style={{ animationDelay: `${Math.min(gIdx * 45, 220)}ms` }}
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
            className="cockpit-card rounded-3xl p-5 space-y-4 animate-stagger-in"
            style={{ animationDelay: '60ms' }}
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
            <div className="cockpit-card rounded-3xl overflow-hidden">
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
