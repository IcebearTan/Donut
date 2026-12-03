import type { ActivityDayItem } from '../../api/client'

export type HeatmapMetric = 'score' | 'turns' | 'tasks'

export const WEEKDAY_LABELS = ['一', '二', '三', '四', '五', '六', '日'] as const

export const MONTH_LABELS = [
  '1月', '2月', '3月', '4月', '5月', '6月',
  '7月', '8月', '9月', '10月', '11月', '12月',
] as const

/** Minimum floor cutoffs [L1_max, L2_max, L3_max] so casual chat days never saturate to L4. */
const METRIC_FLOOR_CUTOFFS: Record<HeatmapMetric, [number, number, number]> = {
  score: [10, 28, 60],
  turns: [4, 12, 26],
  tasks: [5, 16, 36],
}

export const METRIC_UNITS: Record<HeatmapMetric, string> = {
  score: '活跃分',
  turns: '轮对话',
  tasks: '次任务',
}

export function getMetricValue(day: ActivityDayItem | undefined, metric: HeatmapMetric): number {
  if (!day) return 0
  return metric === 'score' ? day.score : metric === 'turns' ? day.turns : day.tasks
}

function percentile(sorted: number[], p: number): number {
  if (sorted.length === 0) return 0
  const idx = Math.min(sorted.length - 1, Math.max(0, Math.floor((sorted.length - 1) * p)))
  return sorted[idx]
}

/**
 * Computes adaptive 4-level thresholds [t1, t2, t3] combining sensible floors with the user's
 * own annual distribution (P35 / P68 / P90), ensuring clear visual contrast across quiet,
 * regular, busy, and peak days.
 */
export function computeCutoffs(
  days: Record<string, ActivityDayItem> | undefined,
  metric: HeatmapMetric,
): [number, number, number] {
  const [f1, f2, f3] = METRIC_FLOOR_CUTOFFS[metric]
  if (!days) return [f1, f2, f3]

  const values = Object.values(days)
    .map((d) => getMetricValue(d, metric))
    .filter((v) => v > 0)
    .sort((a, b) => a - b)

  if (values.length < 4) return [f1, f2, f3]

  const t1 = Math.max(f1, Math.round(percentile(values, 0.35)))
  const t2 = Math.max(f2, t1 + 2, Math.round(percentile(values, 0.68)))
  const t3 = Math.max(f3, t2 + 4, Math.round(percentile(values, 0.9)))
  return [t1, t2, t3]
}

export function resolveLevel(
  val: number,
  [t1, t2, t3]: [number, number, number],
): 0 | 1 | 2 | 3 | 4 {
  if (val <= 0) return 0
  if (val <= t1) return 1
  if (val <= t2) return 2
  if (val <= t3) return 3
  return 4
}

export interface MonthCell {
  key: string
  date: string | null
  day: number | null
}

/** Builds a Monday-first 7-column calendar cell list for `(year, month)` where `month` is 1..12. */
export function buildMonthCells(year: number, month: number): MonthCell[] {
  const first = new Date(Date.UTC(year, month - 1, 1))
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate()
  const leadBlanks = (first.getUTCDay() + 6) % 7
  const cells: MonthCell[] = []

  for (let i = 0; i < leadBlanks; i++) {
    cells.push({ key: `blank-${year}-${month}-${i}`, date: null, day: null })
  }

  const mm = String(month).padStart(2, '0')
  for (let d = 1; d <= daysInMonth; d++) {
    const iso = `${year}-${mm}-${String(d).padStart(2, '0')}`
    cells.push({ key: iso, date: iso, day: d })
  }

  return cells
}

export function formatChineseDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  if (!y || !m || !d) return iso
  return `${y}年${m}月${d}日`
}
