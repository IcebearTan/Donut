import { ArrowUpRight } from 'lucide-react'
import type { CockpitProject } from '../../../api/client'
import { getDomainTone } from './cockpitPalette'

interface Props {
  projects: CockpitProject[]
  onOpenProject: (projectId: string) => void
}

export function CockpitQuietList({ projects, onOpenProject }: Props) {
  if (projects.length === 0) return null

  return (
    <section className="space-y-3 pt-2">
      <div className="flex items-baseline justify-between px-1">
        <h3 className="text-xs font-medium tracking-wide" style={{ color: 'var(--text-muted)' }}>
          平稳归位 · 暂无待办
        </h3>
        <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
          {projects.length} 个项目
        </span>
      </div>

      <div className="cockpit-card rounded-3xl p-2 sm:p-2.5 grid grid-cols-1 md:grid-cols-2 gap-1">
        {projects.map((p) => {
          const tone = getDomainTone(p.domain)
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => onOpenProject(p.id)}
              className="group flex items-center justify-between gap-3 px-4 py-3 rounded-2xl text-left sidebar-row cursor-pointer min-w-0"
            >
              <div className="flex items-center gap-3 min-w-0">
                <span
                  className="w-1.5 h-1.5 rounded-full shrink-0"
                  style={{ background: tone.accent }}
                />
                <span className="text-sm font-medium tracking-tight truncate">{p.name}</span>
                <span className="text-xs shrink-0" style={{ color: 'var(--text-muted)' }}>
                  {p.domain}
                </span>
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
        })}
      </div>
    </section>
  )
}
