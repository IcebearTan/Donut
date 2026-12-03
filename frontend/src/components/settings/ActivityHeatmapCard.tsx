import { useEffect, useMemo, useState } from 'react'
import { CalendarDays, ChevronLeft, ChevronRight, LayoutGrid, Loader2 } from 'lucide-react'
import type { AnnualActivityResponse } from '../../api/client'
import { SlidingTabs } from '../ui/SlidingTabs'
import { AnnualMiniHeatmap } from './AnnualMiniHeatmap'
import {
  METRIC_UNITS,
  WEEKDAY_LABELS,
  buildMonthCells,
  computeCutoffs,
  formatChineseDate,
  getMetricValue,
  resolveLevel,
  type HeatmapMetric,
} from './activityHelpers'

type CalendarViewMode = 'month' | 'year'

interface Props {
  activity: AnnualActivityResponse | null
  loading: boolean
  onSelectYear: (year: number) => void
}

export function ActivityHeatmapCard({ activity, loading, onSelectYear }: Props) {
  const now = new Date()
  const [viewMode, setViewMode] = useState<CalendarViewMode>('month')
  const [metric, setMetric] = useState<HeatmapMetric>('score')
  const [viewMonth, setViewMonth] = useState<number>(now.getMonth() + 1)
  const [selectedDate, setSelectedDate] = useState('')

  const calYear = activity?.year || now.getFullYear()
  const todayIso =
    activity?.today ||
    `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  const availableYears = activity?.available_years?.length ? activity.available_years : [calYear]
  const minYear = Math.min(...availableYears, calYear)
  const maxYear = Math.max(...availableYears, calYear)

  const monthCells = useMemo(() => buildMonthCells(calYear, viewMonth), [calYear, viewMonth])
  const cutoffs = useMemo(() => computeCutoffs(activity?.days, metric), [activity?.days, metric])

  useEffect(() => {
    if (!activity) return
    setSelectedDate((prev) => (prev && prev.startsWith(`${activity.year}-`) ? prev : activity.today))
    const parts = activity.today.split('-').map(Number)
    if (parts[0] === activity.year && parts[1] >= 1 && parts[1] <= 12) {
      setViewMonth((prev) => prev || parts[1])
    }
  }, [activity])

  const canGoPrev =
    viewMode === 'year' ? calYear > minYear : viewMonth > 1 || calYear > minYear
  const canGoNext =
    viewMode === 'year' ? calYear < maxYear : viewMonth < 12 || calYear < maxYear

  function handlePrev() {
    if (!canGoPrev) return
    if (viewMode === 'year') {
      onSelectYear(calYear - 1)
      return
    }
    if (viewMonth > 1) {
      setViewMonth((m) => m - 1)
    } else if (calYear > minYear) {
      setViewMonth(12)
      onSelectYear(calYear - 1)
    }
  }

  function handleNext() {
    if (!canGoNext) return
    if (viewMode === 'year') {
      onSelectYear(calYear + 1)
      return
    }
    if (viewMonth < 12) {
      setViewMonth((m) => m + 1)
    } else if (calYear < maxYear) {
      setViewMonth(1)
      onSelectYear(calYear + 1)
    }
  }

  const inspectedInfo = selectedDate ? activity?.days[selectedDate] : undefined
  const unit = METRIC_UNITS[metric]
  const legendRanges = [
    `0 ${unit}`,
    `1–${cutoffs[0]} ${unit}`,
    `${cutoffs[0] + 1}–${cutoffs[1]} ${unit}`,
    `${cutoffs[1] + 1}–${cutoffs[2]} ${unit}`,
    `${cutoffs[2] + 1}+ ${unit}`,
  ]

  return (
    <section
      data-testid="annual-heatmap"
      className="rounded-2xl p-4 sm:p-6 space-y-4"
      style={{
        background: 'var(--bg-surface)',
        border: '1px solid var(--border-subtle)',
        boxShadow: 'var(--shadow-card)',
      }}
    >
      {/* Top Bar: Left Month/Year Switcher + Right Metric Tabs */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1 min-w-0">
          <button
            type="button"
            disabled={!canGoPrev}
            onClick={handlePrev}
            aria-label={viewMode === 'year' ? '上一年' : '上个月'}
            className="w-7 h-7 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed shrink-0"
            style={{ color: 'var(--text-secondary)' }}
          >
            <ChevronLeft size={16} />
          </button>
          <span className="text-[14.5px] sm:text-[15.5px] font-semibold tracking-tight tabular-nums whitespace-nowrap select-none">
            {viewMode === 'year' ? `${calYear}年` : `${calYear}年${viewMonth}月`}
          </span>
          <button
            type="button"
            disabled={!canGoNext}
            onClick={handleNext}
            aria-label={viewMode === 'year' ? '下一年' : '下个月'}
            className="w-7 h-7 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed shrink-0"
            style={{ color: 'var(--text-secondary)' }}
          >
            <ChevronRight size={16} />
          </button>
          {loading && <Loader2 size={13} className="animate-spin opacity-55 ml-0.5 shrink-0" />}
        </div>

        <SlidingTabs<HeatmapMetric>
          rounded="xl"
          size="xs"
          className="!p-0.5 shrink-0"
          buttonClassName="!px-2 sm:!px-2.5 !py-1 text-[11.5px]"
          value={metric}
          onChange={setMetric}
          items={[
            { id: 'score', label: '综合' },
            { id: 'turns', label: '对话' },
            { id: 'tasks', label: '任务' },
          ]}
        />
      </div>

      {/* Calendar Body: Monthly Grid (Default) OR One-Screen Annual Mini-Heatmap */}
      {viewMode === 'month' ? (
        <div className="space-y-2" data-testid="monthly-active-calendar">
          <div
            className="grid grid-cols-7 gap-1.5 sm:gap-2 text-center text-[11px] font-medium select-none"
            style={{ color: 'var(--text-muted)' }}
          >
            {WEEKDAY_LABELS.map((wd) => (
              <span key={wd} className="py-0.5">
                {wd}
              </span>
            ))}
          </div>

          <div className="grid grid-cols-7 gap-1.5 sm:gap-2">
            {monthCells.map((cell) => {
              if (!cell.date || cell.day === null) {
                return <div key={cell.key} className="aspect-square max-h-11" aria-hidden="true" />
              }

              const info = activity?.days[cell.date]
              const val = getMetricValue(info, metric)
              const lvl = resolveLevel(val, cutoffs)
              const isSelected = selectedDate === cell.date
              const isToday = todayIso === cell.date

              const cellShadow = isSelected
                ? '0 0 0 1.5px var(--bg-surface), 0 0 0 3px var(--text-primary)'
                : isToday
                  ? 'inset 0 0 0 1.5px color-mix(in srgb, var(--text-primary) 48%, transparent)'
                  : 'inset 0 0 0 0.5px color-mix(in srgb, var(--text-primary) 5%, transparent)'

              return (
                <button
                  key={cell.key}
                  type="button"
                  onClick={() => setSelectedDate(cell.date!)}
                  title={`${cell.date} · 对话 ${info?.turns || 0} 轮 · 任务 ${info?.tasks || 0} 次`}
                  className={`relative w-full aspect-square max-h-11 rounded-xl flex items-center justify-center text-[12.5px] sm:text-[13px] font-medium tabular-nums pressable cursor-pointer transition-shadow duration-150 ${
                    isSelected ? 'z-10' : ''
                  }`}
                  style={{
                    background: `var(--heat-${lvl})`,
                    color: `var(--heat-fg-${lvl})`,
                    boxShadow: cellShadow,
                  }}
                >
                  <span>{cell.day}</span>
                  {isToday && (
                    <span
                      aria-hidden="true"
                      className="absolute bottom-1 w-1 h-1 rounded-full"
                      style={{ background: `var(--heat-fg-${lvl})`, opacity: 0.7 }}
                    />
                  )}
                </button>
              )
            })}
          </div>
        </div>
      ) : (
        <AnnualMiniHeatmap
          year={calYear}
          today={todayIso}
          days={activity?.days}
          metric={metric}
          cutoffs={cutoffs}
          selectedDate={selectedDate}
          onSelectDate={setSelectedDate}
          onOpenMonth={(m) => {
            setViewMonth(m)
            setViewMode('month')
          }}
        />
      )}

      {/* Mode Switch (Month <-> One-Screen Annual) + Heat Legend */}
      <div className="flex items-center justify-between gap-2 pt-0.5">
        <button
          type="button"
          data-testid="calendar-view-toggle"
          onClick={() => setViewMode((m) => (m === 'month' ? 'year' : 'month'))}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px] font-medium sidebar-row pressable cursor-pointer"
          style={{
            background: 'var(--bg-elevated)',
            color: 'var(--text-secondary)',
          }}
        >
          {viewMode === 'month' ? (
            <>
              <LayoutGrid size={12} />
              <span>年度热力</span>
            </>
          ) : (
            <>
              <CalendarDays size={12} />
              <span>返回月历</span>
            </>
          )}
        </button>

        <div
          className="flex items-center gap-1.5 text-[11px] shrink-0 select-none"
          style={{ color: 'var(--text-muted)' }}
        >
          <span>少</span>
          {[0, 1, 2, 3, 4].map((lvl) => (
            <span
              key={lvl}
              title={legendRanges[lvl]}
              className="w-[11px] h-[11px] rounded-[3px] inline-block"
              style={{
                background: `var(--heat-${lvl})`,
                boxShadow: 'inset 0 0 0 0.5px color-mix(in srgb, var(--text-primary) 7%, transparent)',
              }}
            />
          ))}
          <span>多</span>
        </div>
      </div>

      {/* Inspected Day Footer */}
      <div
        className="pt-3 space-y-1.5"
        style={{ borderTop: '1px solid var(--border-subtle)' }}
      >
        <div className="text-[13px] font-medium flex items-center gap-2 flex-wrap">
          <span>{selectedDate ? formatChineseDate(selectedDate) : '选择一天查看'}</span>
          {selectedDate === todayIso && (
            <span
              className="text-[11px] px-2 py-0.5 rounded-full"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
            >
              今天
            </span>
          )}
        </div>
        {inspectedInfo ? (
          <div className="text-xs space-y-1.5" style={{ color: 'var(--text-secondary)' }}>
            <div>
              对话 <strong style={{ color: 'var(--text-primary)' }}>{inspectedInfo.turns}</strong> 轮 · 处理任务{' '}
              <strong style={{ color: 'var(--text-primary)' }}>{inspectedInfo.tasks}</strong> 次
            </div>
            {inspectedInfo.topics.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {inspectedInfo.topics.map((t) => (
                  <span
                    key={t}
                    className="px-2 py-0.5 rounded-md text-[11px]"
                    style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                  >
                    {t}
                  </span>
                ))}
              </div>
            )}
          </div>
        ) : (
          <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
            这一天安静休息，没有对话或任务记录
          </div>
        )}
      </div>
    </section>
  )
}
