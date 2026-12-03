import { useMemo } from 'react'
import type { ActivityDayItem } from '../../api/client'
import {
  MONTH_LABELS,
  buildMonthCells,
  getMetricValue,
  resolveLevel,
  type HeatmapMetric,
} from './activityHelpers'

interface Props {
  year: number
  today: string
  days: Record<string, ActivityDayItem> | undefined
  metric: HeatmapMetric
  cutoffs: [number, number, number]
  selectedDate: string
  onSelectDate: (iso: string) => void
  onOpenMonth: (month: number) => void
}

/**
 * One-screen 12-month annual heatmap matrix (3x4 on mobile, 4x3 on desktop).
 * Zero horizontal scrolling on any viewport width: every cell scales automatically inside CSS Grid.
 */
export function AnnualMiniHeatmap({
  year,
  today,
  days,
  metric,
  cutoffs,
  selectedDate,
  onSelectDate,
  onOpenMonth,
}: Props) {
  const months = useMemo(
    () =>
      MONTH_LABELS.map((label, idx) => ({
        month: idx + 1,
        label,
        cells: buildMonthCells(year, idx + 1),
      })),
    [year],
  )

  return (
    <div
      data-testid="annual-mini-heatmap"
      className="grid grid-cols-3 sm:grid-cols-4 gap-x-3 gap-y-3.5"
    >
      {months.map(({ month, label, cells }) => (
        <div key={month} className="space-y-1.5 min-w-0">
          <button
            type="button"
            onClick={() => onOpenMonth(month)}
            title={`查看 ${year} 年 ${label}`}
            className="text-[11px] font-medium tracking-tight hover:underline cursor-pointer block leading-none"
            style={{ color: 'var(--text-secondary)' }}
          >
            {label}
          </button>

          <div className="grid grid-cols-7 gap-[2.5px]">
            {cells.map((cell) => {
              if (!cell.date) {
                return <span key={cell.key} className="w-full aspect-square" aria-hidden="true" />
              }

              const info = days?.[cell.date]
              const val = getMetricValue(info, metric)
              const lvl = resolveLevel(val, cutoffs)
              const isSelected = selectedDate === cell.date
              const isToday = today === cell.date

              const boxShadow = isSelected
                ? '0 0 0 1px var(--bg-surface), 0 0 0 2.25px var(--text-primary)'
                : isToday
                  ? 'inset 0 0 0 1.25px color-mix(in srgb, var(--text-primary) 55%, transparent)'
                  : 'inset 0 0 0 0.5px color-mix(in srgb, var(--text-primary) 6%, transparent)'

              return (
                <button
                  key={cell.key}
                  type="button"
                  onClick={() => onSelectDate(cell.date!)}
                  title={`${cell.date} · 对话 ${info?.turns || 0} 轮 · 任务 ${info?.tasks || 0} 次`}
                  aria-label={`${cell.date}`}
                  className={`w-full aspect-square rounded-[2.5px] cursor-pointer transition-shadow duration-150 ${
                    isSelected ? 'relative z-10' : ''
                  }`}
                  style={{
                    background: `var(--heat-${lvl})`,
                    boxShadow,
                  }}
                />
              )
            })}
          </div>
        </div>
      ))}
    </div>
  )
}
