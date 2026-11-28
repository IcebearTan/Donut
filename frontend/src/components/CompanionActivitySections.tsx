import { useState } from 'react'
import {
  AlertCircle,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Clock,
  FileSpreadsheet,
  FileText,
  Image,
  Newspaper,
} from 'lucide-react'
import type { CompanionOutputItem, CompanionRoutineItem } from '../api/client'

interface Props {
  routines: CompanionRoutineItem[]
  outputs: CompanionOutputItem[]
  isMobile: boolean
  onCloseMobile: () => void
  onOpenCron: () => void
  onOpenBriefings: () => void
  onOpenBriefingIssue: (issueId: string) => void
  onOpenVault: () => void
  onEditProject: (projectId: string) => void
}

const DEFAULT_VISIBLE = 4

export function formatRelativePast(ts: number | null | undefined): string {
  if (!ts) return '刚刚'
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000))
  if (diffSec < 60) return '刚刚'
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return `${diffMin}分钟前`
  const diffHr = Math.floor(diffMin / 60)
  if (diffHr < 24) return `${diffHr}小时前`
  const diffDay = Math.floor(diffHr / 24)
  if (diffDay < 7) return `${diffDay}天前`
  const d = new Date(ts)
  return `${d.getMonth() + 1}月${d.getDate()}日`
}

function formatNextRunHint(ts: number | null | undefined): string | null {
  if (!ts) return null
  const diffMs = ts - Date.now()
  if (diffMs <= 0) return '即将执行'
  const mins = Math.round(diffMs / 60_000)
  if (mins < 60) return `${Math.max(1, mins)}分钟后`
  const hrs = Math.floor(mins / 60)
  if (hrs < 24) return `${hrs}小时后`
  return null
}

function formatRoutineSubtitle(item: CompanionRoutineItem): string {
  if (!item.enabled || item.status === 'paused') return '已暂停'
  if (item.status === 'error') {
    return item.schedule_label ? `上次异常 · ${item.schedule_label}` : '上次执行异常'
  }
  const nextHint = formatNextRunHint(item.next_run_at)
  if (nextHint) {
    return item.schedule_label ? `${item.schedule_label} · ${nextHint}` : `下次 ${nextHint}`
  }
  if (item.last_run_at && Date.now() - item.last_run_at < 24 * 3600_000) {
    return `${formatRelativePast(item.last_run_at)}执行 · ${item.schedule_label}`
  }
  return item.schedule_label || '运行中'
}

function renderOutputIcon(item: CompanionOutputItem) {
  if (item.kind === 'briefing') return <Newspaper size={15} />
  if (item.kind === 'project_memory') return <BookOpen size={15} />
  const ext = (item.ext || '').toLowerCase()
  if (ext === '.xlsx' || ext === '.xls' || ext === '.csv') return <FileSpreadsheet size={15} />
  if (ext === '.png' || ext === '.jpg' || ext === '.jpeg' || ext === '.webp' || ext === '.gif') {
    return <Image size={15} />
  }
  return <FileText size={15} />
}

export function CompanionActivitySections({
  routines,
  outputs,
  isMobile,
  onCloseMobile,
  onOpenCron,
  onOpenBriefings,
  onOpenBriefingIssue,
  onOpenVault,
  onEditProject,
}: Props) {
  const [routinesExpanded, setRoutinesExpanded] = useState(false)
  const [outputsExpanded, setOutputsExpanded] = useState(false)

  const visibleRoutines = routinesExpanded ? routines : routines.slice(0, DEFAULT_VISIBLE)
  const visibleOutputs = outputsExpanded ? outputs : outputs.slice(0, DEFAULT_VISIBLE)

  const handleRoutineClick = (item: CompanionRoutineItem) => {
    if (isMobile) onCloseMobile()
    if (item.source === 'briefings') {
      onOpenBriefings()
    } else {
      onOpenCron()
    }
  }

  const handleOutputClick = (item: CompanionOutputItem) => {
    if (isMobile) onCloseMobile()
    if (item.kind === 'briefing' && item.issue_id) {
      onOpenBriefingIssue(item.issue_id)
      return
    }
    if (item.kind === 'project_memory' && item.project_id) {
      onEditProject(item.project_id)
      return
    }
    if (item.kind === 'artifact' && item.url) {
      window.open(item.url, '_blank', 'noopener,noreferrer')
      return
    }
    onOpenVault()
  }

  return (
    <>
      {/* Section 1: Donut's scheduled routines & briefing plans */}
      <section data-testid="companion-routines-section">
        <div className="flex items-center justify-between mb-1.5 px-1">
          <span className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
            近期活动
          </span>
          <button
            type="button"
            onClick={() => {
              if (isMobile) onCloseMobile()
              onOpenCron()
            }}
            className="text-[11.5px] px-1.5 py-0.5 rounded-md sidebar-row cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            管理
          </button>
        </div>

        {routines.length === 0 ? (
          <div
            className="px-2.5 py-2.5 text-[12.5px]"
            style={{ color: 'var(--text-muted)' }}
          >
            暂无定时或简报计划
          </div>
        ) : (
          <div className="space-y-0.5">
            {visibleRoutines.map((item) => {
              const paused = !item.enabled || item.status === 'paused'
              const errored = item.status === 'error'
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleRoutineClick(item)}
                  title={item.last_error || `${item.name} · ${formatRoutineSubtitle(item)}`}
                  className="w-full flex items-start gap-2.5 px-2.5 py-2 rounded-xl text-left sidebar-row pressable cursor-pointer"
                >
                  <span
                    className="mt-0.5 shrink-0"
                    style={{
                      color: errored ? 'var(--danger)' : 'var(--text-muted)',
                      opacity: paused ? 0.55 : 1,
                    }}
                  >
                    {errored ? (
                      <AlertCircle size={15} />
                    ) : item.source === 'briefings' ? (
                      <Newspaper size={15} />
                    ) : (
                      <Clock size={15} />
                    )}
                  </span>
                  <div className="flex-1 min-w-0">
                    <div
                      className="text-[13.5px] font-medium leading-snug truncate"
                      style={{
                        color: paused ? 'var(--text-secondary)' : 'var(--text-primary)',
                      }}
                    >
                      {item.name}
                    </div>
                    <div
                      className="text-[12px] mt-0.5 truncate"
                      style={{
                        color: errored ? 'var(--danger)' : 'var(--text-muted)',
                      }}
                    >
                      {formatRoutineSubtitle(item)}
                    </div>
                  </div>
                </button>
              )
            })}

            {routines.length > DEFAULT_VISIBLE && (
              <button
                type="button"
                onClick={() => setRoutinesExpanded((v) => !v)}
                className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl text-[12.5px] sidebar-row cursor-pointer"
                style={{ color: 'var(--text-muted)' }}
              >
                {routinesExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                <span>
                  {routinesExpanded
                    ? '收起'
                    : `显示更多 (${routines.length - DEFAULT_VISIBLE})`}
                </span>
              </button>
            )}
          </div>
        )}
      </section>

      {/* Section 2: Tangible deliverables (briefings, vault artifacts, project memory) */}
      <section data-testid="companion-outputs-section">
        <div className="flex items-center justify-between mb-1.5 px-1">
          <span className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
            输出内容
          </span>
          <button
            type="button"
            onClick={() => {
              if (isMobile) onCloseMobile()
              onOpenVault()
            }}
            className="text-[11.5px] px-1.5 py-0.5 rounded-md sidebar-row cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            文件库
          </button>
        </div>

        {outputs.length === 0 ? (
          <div
            className="px-2.5 py-2.5 text-[12.5px]"
            style={{ color: 'var(--text-muted)' }}
          >
            暂无简报或生成文档
          </div>
        ) : (
          <div className="space-y-0.5">
            {visibleOutputs.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => handleOutputClick(item)}
                title={item.title}
                className="w-full flex items-start gap-2.5 px-2.5 py-2 rounded-xl text-left sidebar-row pressable cursor-pointer"
              >
                <span className="mt-0.5 shrink-0" style={{ color: 'var(--text-muted)' }}>
                  {renderOutputIcon(item)}
                </span>
                <div className="flex-1 min-w-0">
                  <div
                    className="text-[13.5px] font-medium leading-snug truncate"
                    style={{ color: 'var(--text-primary)' }}
                  >
                    {item.title}
                  </div>
                  <div className="text-[12px] mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
                    {item.subtitle} · {formatRelativePast(item.at)}
                  </div>
                </div>
              </button>
            ))}

            {outputs.length > DEFAULT_VISIBLE && (
              <button
                type="button"
                onClick={() => setOutputsExpanded((v) => !v)}
                className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded-xl text-[12.5px] sidebar-row cursor-pointer"
                style={{ color: 'var(--text-muted)' }}
              >
                {outputsExpanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                <span>
                  {outputsExpanded
                    ? '收起'
                    : `显示更多 (${outputs.length - DEFAULT_VISIBLE})`}
                </span>
              </button>
            )}
          </div>
        )}
      </section>
    </>
  )
}
