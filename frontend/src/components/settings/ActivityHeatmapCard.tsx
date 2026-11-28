import { useEffect, useMemo, useRef, useState } from 'react'
import { Loader2 } from 'lucide-react'
import type { ActivityDayItem, AnnualActivityResponse } from '../../api/client'

const MONTH_LABELS = ['1月', '2月', '3月', '4月', '5月', '6月', '7月', '8月', '9月', '10月', '11月', '12月']

type HeatmapMetric = 'score' | 'turns' | 'tasks'

interface CalendarCell {
  date: string
  inYear: boolean
}

function buildYearWeeks(year: number): {
  weeks: CalendarCell[][]
  monthStarts: Array<{ weekIdx: number; label: string }>
} {
  const jan1 = new Date(Date.UTC(year, 0, 1))
  const dec31 = new Date(Date.UTC(year, 11, 31))
  const jan1Dow = (jan1.getUTCDay() + 6) % 7
  const start = new Date(jan1)
  start.setUTCDate(start.getUTCDate() - jan1Dow)

  const dec31Dow = (dec31.getUTCDay() + 6) % 7
  const end = new Date(dec31)
  end.setUTCDate(end.getUTCDate() + (6 - dec31Dow))

  const weeks: CalendarCell[][] = []
  const monthStarts: Array<{ weekIdx: number; label: string }> = []
  const seenMonths = new Set<number>()

  const cur = new Date(start)
  let weekIdx = 0
  while (cur <= end) {
    const week: CalendarCell[] = []
    for (let d = 0; d < 7; d++) {
      const y = cur.getUTCFullYear()
      const m = cur.getUTCMonth()
      const dom = cur.getUTCDate()
      const inYear = y === year
      const iso = `${y}-${String(m + 1).padStart(2, '0')}-${String(dom).padStart(2, '0')}`
      if (inYear && dom <= 7 && !seenMonths.has(m)) {
        seenMonths.add(m)
        monthStarts.push({ weekIdx, label: MONTH_LABELS[m] })
      }
      week.push({ date: iso, inYear })
      cur.setUTCDate(cur.getUTCDate() + 1)
    }
    weeks.push(week)
    weekIdx++
  }

  return { weeks, monthStarts }
}

function metricLevel(day: ActivityDayItem | undefined, metric: HeatmapMetric): 0 | 1 | 2 | 3 | 4 {
  if (!day) return 0
  const val = metric === 'score' ? day.score : metric === 'turns' ? day.turns : day.tasks
  if (val <= 0) return 0
  if (val <= 2) return 1
  if (val <= 6) return 2
  if (val <= 14) return 3
  return 4
}

function formatChineseDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return iso
  return `${y}年${m}月${d}日`
}

interface Props {
  activity: AnnualActivityResponse | null
  loading: boolean
  onSelectYear: (year: number) => void
}

export function ActivityHeatmapCard({ activity, loading, onSelectYear }: Props) {
  const [metric, setMetric] = useState<HeatmapMetric>('score')
  const [selectedDate, setSelectedDate] = useState('')
  const [hoveredDate, setHoveredDate] = useState<string | null>(null)
  const scrollRef = useRef<HTMLDivElement>(null)

  const calYear = activity?.year || new Date().getFullYear()
  const { weeks, monthStarts } = useMemo(() => buildYearWeeks(calYear), [calYear])

  useEffect(() => {
    if (!activity) return
    setSelectedDate((prev) => (prev && prev.startsWith(`${activity.year}-`) ? prev : activity.today))
  }, [activity])

  useEffect(() => {
    if (!activity || !scrollRef.current) return
    const el = scrollRef.current
    const monthNum = Number(activity.today.split('-')[1] || 12)
    const ratio = Math.max(0, Math.min(1, (monthNum - 2) / 10))
    el.scrollLeft = Math.max(0, (el.scrollWidth - el.clientWidth) * ratio)
  }, [activity])

  const inspectedDate = hoveredDate || selectedDate
  const inspectedInfo = inspectedDate ? activity?.days[inspectedDate] : undefined

  return (
    <section
      data-testid="annual-heatmap"
      className="rounded-2xl p-5 sm:p-6 space-y-4"
      style={{
        background: 'var(--bg-surface)',
        border: '1px solid var(--border-subtle)',
        boxShadow: 'var(--shadow-card)',
      }}
    >
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h3 className="text-[15px] font-semibold tracking-tight flex items-center gap-2">
            <span>{calYear} 年度活跃日历</span>
            {loading && <Loader2 size={13} className="animate-spin opacity-60" />}
          </h3>
          <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
            悬停预览当日记录，点击方格锁定查看对话与任务详情
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <div
            className="inline-flex p-0.5 rounded-xl text-xs"
            style={{ background: 'var(--bg-elevated)' }}
          >
            {(
              [
                ['score', '综合'],
                ['turns', '对话'],
                ['tasks', '任务'],
              ] as const
            ).map(([mId, mLabel]) => (
              <button
                key={mId}
                type="button"
                onClick={() => setMetric(mId)}
                className="px-2.5 py-1 rounded-lg cursor-pointer transition-colors"
                style={{
                  background: metric === mId ? 'var(--bg-surface)' : 'transparent',
                  color: metric === mId ? 'var(--text-primary)' : 'var(--text-muted)',
                  boxShadow: metric === mId ? 'var(--shadow-sm)' : 'none',
                }}
              >
                {mLabel}
              </button>
            ))}
          </div>

          {activity && activity.available_years.length > 1 && (
            <select
              value={calYear}
              onChange={(e) => onSelectYear(Number(e.target.value))}
              className="px-2.5 py-1.5 rounded-xl text-xs outline-none cursor-pointer"
              style={{
                background: 'var(--bg-elevated)',
                color: 'var(--text-primary)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              {activity.available_years.map((yr) => (
                <option key={yr} value={yr}>
                  {yr} 年
                </option>
              ))}
            </select>
          )}
        </div>
      </div>

      {/* Heatmap Grid */}
      <div
        ref={scrollRef}
        className="overflow-x-auto pb-1.5"
        onMouseLeave={() => setHoveredDate(null)}
      >
        <div className="inline-flex flex-col gap-1.5 min-w-max">
          <div className="flex items-center pl-7 relative h-4 text-[11px]" style={{ color: 'var(--text-muted)' }}>
            {monthStarts.map((ms) => (
              <span
                key={`${ms.label}-${ms.weekIdx}`}
                style={{
                  position: 'absolute',
                  left: `${28 + ms.weekIdx * 15}px`,
                }}
              >
                {ms.label}
              </span>
            ))}
          </div>

          <div className="flex gap-2">
            <div
              className="flex flex-col justify-between text-[10.5px] py-0.5 w-5 shrink-0 select-none"
              style={{ color: 'var(--text-muted)' }}
            >
              <span>一</span>
              <span className="opacity-0">二</span>
              <span>三</span>
              <span className="opacity-0">四</span>
              <span>五</span>
              <span className="opacity-0">六</span>
              <span>日</span>
            </div>

            <div className="flex gap-[3px]">
              {weeks.map((week, wIdx) => (
                <div key={wIdx} className="flex flex-col gap-[3px]">
                  {week.map((cell) => {
                    if (!cell.inYear) {
                      return <div key={cell.date} className="w-[12px] h-[12px]" />
                    }
                    const info = activity?.days[cell.date]
                    const lvl = metricLevel(info, metric)
                    const isSelected = selectedDate === cell.date
                    const isToday = activity?.today === cell.date
                    return (
                      <button
                        key={cell.date}
                        type="button"
                        onClick={() => setSelectedDate(cell.date)}
                        onMouseEnter={() => setHoveredDate(cell.date)}
                        title={`${cell.date} · 对话 ${info?.turns || 0} 轮 · 任务 ${info?.tasks || 0} 次`}
                        className="w-[12px] h-[12px] rounded-[3px] cursor-pointer transition-transform hover:scale-125"
                        style={{
                          background: `var(--heat-${lvl})`,
                          outline: isSelected
                            ? '2px solid var(--text-primary)'
                            : isToday
                              ? '1.5px solid var(--text-muted)'
                              : 'none',
                          outlineOffset: '1px',
                        }}
                      />
                    )
                  })}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Inspected Day Footer */}
      <div
        className="pt-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        style={{ borderTop: '1px solid var(--border-subtle)' }}
      >
        <div className="space-y-1 min-w-0">
          <div className="text-[13px] font-medium flex items-center gap-2 flex-wrap">
            <span>{inspectedDate ? formatChineseDate(inspectedDate) : '选择一天查看'}</span>
            {inspectedDate === activity?.today && (
              <span
                className="text-[11px] px-2 py-0.5 rounded-full"
                style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
              >
                今天
              </span>
            )}
            {hoveredDate && hoveredDate !== selectedDate && (
              <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                预览中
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

        <div
          className="flex items-center gap-1.5 text-[11px] shrink-0 select-none"
          style={{ color: 'var(--text-muted)' }}
        >
          <span>少</span>
          {[0, 1, 2, 3, 4].map((lvl) => (
            <span
              key={lvl}
              className="w-[11px] h-[11px] rounded-[3px] inline-block"
              style={{ background: `var(--heat-${lvl})` }}
            />
          ))}
          <span>多</span>
        </div>
      </div>
    </section>
  )
}
