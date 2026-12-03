import { CalendarDays, Flame, MessageSquare, Wrench, type LucideIcon } from 'lucide-react'
import type { AnnualActivityResponse } from '../../api/client'
import { ActivityHeatmapCard } from './ActivityHeatmapCard'
import { SectionHeader } from './SettingsPrimitives'

interface Props {
  activity: AnnualActivityResponse | null
  loadingActivity: boolean
  onSelectYear: (year: number) => void
}

interface KpiItem {
  label: string
  value: number
  suffix: string
  icon: LucideIcon
  highlightColor?: string
}

export function ProfileOverviewSection({
  activity,
  loadingActivity,
  onSelectYear,
}: Props) {
  const summary = activity?.summary

  const kpis: KpiItem[] = [
    {
      label: '对话轮次',
      value: summary?.year_turns ?? 0,
      suffix: '轮',
      icon: MessageSquare,
    },
    {
      label: '处理任务',
      value: summary?.year_tasks ?? 0,
      suffix: '次',
      icon: Wrench,
    },
    {
      label: '年度活跃',
      value: summary?.active_days ?? 0,
      suffix: '天',
      icon: CalendarDays,
    },
    {
      label: '当前连续',
      value: summary?.current_streak ?? 0,
      suffix: `天 · 最长 ${summary?.longest_streak ?? 0}`,
      icon: Flame,
      highlightColor: 'var(--streak-flame)',
    },
  ]

  return (
    <div className="space-y-4 animate-msg-in" data-testid="active-calendar-section">
      <div className="hidden lg:block">
        <SectionHeader
          title="活跃日历"
          description="按月回顾每日对话与任务活跃度，一键切换一屏年度热力视图"
        />
      </div>

      {/* Monthly Active Calendar + One-Screen Annual Heatmap */}
      <ActivityHeatmapCard
        activity={activity}
        loading={loadingActivity}
        onSelectYear={onSelectYear}
      />

      {/* Four Compact KPI Cards Below the Calendar */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {kpis.map(({ label, value, suffix, icon: Icon, highlightColor }) => (
          <div
            key={label}
            className="p-4 rounded-2xl"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <div
              className="flex items-center gap-1.5 text-xs font-medium"
              style={{ color: highlightColor || 'var(--text-muted)' }}
            >
              <Icon size={13.5} className="shrink-0" />
              <span className="truncate">{label}</span>
            </div>
            <div className="mt-2 flex items-baseline gap-1 tabular-nums">
              <span className="text-2xl font-semibold tracking-tight">{value}</span>
              <span className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
                {suffix}
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
