import { useState } from 'react'
import { Archive, ArrowUpRight, ChevronDown } from 'lucide-react'
import type { CockpitProject } from '../../../api/client'
import { getDomainTone } from './cockpitPalette'

interface Props {
  projects: CockpitProject[]
  archivedProjects: CockpitProject[]
  onOpenProject: (projectId: string) => void
}

function CompactProjectRow({
  project: p,
  onOpenProject,
}: {
  project: CockpitProject
  onOpenProject: (projectId: string) => void
}) {
  const tone = getDomainTone(p.domain)
  return (
    <button
      type="button"
      onClick={() => onOpenProject(p.id)}
      className="group flex items-center justify-between gap-3 px-4 py-3 rounded-2xl text-left sidebar-row cursor-pointer min-w-0"
    >
      <div className="flex items-center gap-3 min-w-0">
        <span
          className="w-2 h-2 rounded-full shrink-0"
          style={{ background: tone.accent }}
        />
        <span className="text-sm font-medium tracking-tight truncate">{p.name}</span>
        <span className="text-xs shrink-0" style={{ color: tone.text }}>
          {p.domain}
        </span>
        {p.status === '持续领域' && (
          <span className="text-[11px] shrink-0 hidden sm:inline" style={{ color: 'var(--text-muted)' }}>
            · 持续领域
          </span>
        )}
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
          已解决 {p.counts.resolved_total}
        </span>
        <ArrowUpRight
          size={13}
          className="opacity-0 group-hover:opacity-100 transition-opacity"
          style={{ color: 'var(--text-secondary)' }}
        />
      </div>
    </button>
  )
}

export function CockpitQuietList({ projects, archivedProjects, onOpenProject }: Props) {
  const [showArchived, setShowArchived] = useState(false)
  const archivedWinsSum = archivedProjects.reduce((s, p) => s + p.counts.resolved_total, 0)

  return (
    <>
      {projects.length > 0 && (
        <section className="space-y-3 pt-1">
          <div className="flex items-baseline justify-between px-1">
            <h3 className="text-xs font-medium tracking-wide" style={{ color: 'var(--text-muted)' }}>
              平稳归位 · 暂无待办
            </h3>
            <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
              {projects.length} 个项目
            </span>
          </div>

          <div className="cockpit-card rounded-3xl p-2 sm:p-2.5 grid grid-cols-1 md:grid-cols-2 gap-1">
            {projects.map((p) => (
              <CompactProjectRow key={p.id} project={p} onOpenProject={onOpenProject} />
            ))}
          </div>
        </section>
      )}

      {archivedProjects.length > 0 && (
        <section className="pt-1">
          <button
            type="button"
            onClick={() => setShowArchived((v) => !v)}
            className="w-full flex items-center justify-between gap-3 px-2 py-2 text-xs hover:opacity-80 transition cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            <span className="inline-flex items-center gap-2 font-medium">
              <Archive size={13} strokeWidth={1.8} />
              <span>已结项档案 · {archivedProjects.length} 个项目</span>
              <span className="tabular-nums font-normal opacity-75">
                （累计已解决 {archivedWinsSum} 项）
              </span>
            </span>
            <ChevronDown
              size={14}
              className="transition-transform duration-200"
              style={{ transform: showArchived ? 'rotate(180deg)' : 'rotate(0deg)' }}
            />
          </button>

          {showArchived && (
            <div className="mt-2 cockpit-card rounded-3xl p-2 sm:p-2.5 grid grid-cols-1 md:grid-cols-2 gap-1 opacity-85">
              {archivedProjects.map((p) => (
                <CompactProjectRow key={p.id} project={p} onOpenProject={onOpenProject} />
              ))}
            </div>
          )}
        </section>
      )}
    </>
  )
}
