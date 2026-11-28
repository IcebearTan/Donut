import type { BriefingCadence, BriefingLength, BriefingStream, BriefingTone } from '../../../api/client'

export const CADENCE_LABELS: Record<BriefingCadence, string> = {
  daily: '日报',
  weekly: '周报',
  monthly: '月报',
  yearly: '年报',
  custom: '自定义',
}

export const TONE_OPTIONS: Array<{ id: BriefingTone; label: string; desc: string }> = [
  { id: 'warm', label: '温柔陪伴', desc: '自然克制，像老友在书桌旁汇报' },
  { id: 'crisp', label: '极简干练', desc: '高密度要点，直击关键信息' },
  { id: 'editorial', label: '杂志专栏', desc: '有温度与洞察，适合周/月/年复盘' },
]

export const LENGTH_OPTIONS: Array<{ id: BriefingLength; label: string; desc: string }> = [
  { id: 'concise', label: '一屏速览', desc: '约 250–450 字，晨间 30 秒读完' },
  { id: 'detailed', label: '详尽深读', desc: '约 600–1100 字，含趋势与建议' },
]

export const WEEKDAY_NAMES = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

export function formatStreamSchedule(stream: Pick<BriefingStream, 'cadence' | 'schedule_time' | 'weekday' | 'monthday' | 'month' | 'cron_expr'>): string {
  const t = stream.schedule_time || '08:30'
  switch (stream.cadence) {
    case 'daily':
      return `每天 ${t}`
    case 'weekly':
      return `每${WEEKDAY_NAMES[stream.weekday] || '周日'} ${t}`
    case 'monthly':
      return `每月 ${stream.monthday || 1} 日 ${t}`
    case 'yearly':
      return `每年 ${stream.month || 12} 月 ${stream.monthday || 31} 日 ${t}`
    default:
      return stream.cron_expr || t
  }
}

export function formatIssueDate(ts: number): string {
  const d = new Date(ts)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return `${d.getMonth() + 1}月${d.getDate()}日 ${hh}:${mm}`
}
