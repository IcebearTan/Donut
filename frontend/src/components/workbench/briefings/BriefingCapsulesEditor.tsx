import { Plus, Sparkles, X } from 'lucide-react'
import type { BriefingCapsuleSlot, BriefingCapsuleSource } from '../../../api/client'

const MAX_CAPSULES = 4

const PRESET_SLOTS: Array<{ source: BriefingCapsuleSource; label: string; hint: string }> = [
  { source: 'focus', label: '今日焦点', hint: '' },
  { source: 'ledger', label: '近期消费', hint: '' },
  { source: 'pomodoro', label: '番茄专注', hint: '' },
  { source: 'prev_briefings', label: '汇总期数', hint: '' },
  { source: 'sources', label: '信源上新', hint: '' },
  { source: 'ai', label: '自定义指标', hint: '例如：简短天气+温度，或 2~6 字本期关键词' },
]

const SOURCE_BADGE: Record<BriefingCapsuleSource, string> = {
  focus: '站内 · 焦点',
  ledger: '站内 · 记账',
  pomodoro: '站内 · 番茄',
  prev_briefings: '站内 · 往期',
  sources: '站内 · 信源',
  ai: 'AI 提炼',
}

interface Props {
  slots: BriefingCapsuleSlot[]
  maxCapsules?: number
  onChange: (next: BriefingCapsuleSlot[]) => void
}

/**
 * Compact bounded capsule slot editor (strictly capped at 4 per stream).
 * Supports both deterministic 0-token local metrics and Agent/AI-extracted custom capsules.
 */
export function BriefingCapsulesEditor({ slots, maxCapsules = MAX_CAPSULES, onChange }: Props) {
  const cap = Math.max(1, Math.min(MAX_CAPSULES, maxCapsules))
  const atCap = slots.length >= cap

  function addPreset(source: BriefingCapsuleSource, label: string, hint: string) {
    if (slots.length >= cap) return
    const next: BriefingCapsuleSlot = {
      id: `${source}-${Date.now().toString(36).slice(-4)}`,
      label,
      source,
      hint,
    }
    onChange([...slots, next])
  }

  function updateSlot(index: number, patch: Partial<BriefingCapsuleSlot>) {
    onChange(slots.map((s, i) => (i === index ? { ...s, ...patch } : s)))
  }

  function removeSlot(index: number) {
    onChange(slots.filter((_, i) => i !== index))
  }

  return (
    <div
      className="p-3 rounded-2xl space-y-2.5"
      style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <div className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
            卡片速览胶囊（{slots.length}/{cap}）
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            每份刊物最多 {cap} 颗，保持卡片清爽；也可直接让 Donut 帮你自由配置
          </div>
        </div>
        {atCap && (
          <span
            className="px-2 py-0.5 rounded-full text-[10.5px] font-medium shrink-0"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
          >
            已达上限
          </span>
        )}
      </div>

      {slots.length > 0 && (
        <div className="space-y-2">
          {slots.map((slot, idx) => {
            const isAi = slot.source === 'ai'
            return (
              <div
                key={`${slot.id}-${idx}`}
                className="p-2.5 rounded-xl space-y-1.5"
                style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
              >
                <div className="flex items-center gap-2">
                  <span
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[10.5px] font-medium shrink-0"
                    style={{
                      background: isAi ? 'var(--accent)' : 'var(--bg-elevated)',
                      color: isAi ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                    }}
                  >
                    {isAi && <Sparkles size={10} />}
                    <span>{SOURCE_BADGE[slot.source] || 'AI 提炼'}</span>
                  </span>
                  <input
                    type="text"
                    maxLength={16}
                    value={slot.label}
                    onChange={(e) => updateSlot(idx, { label: e.target.value })}
                    placeholder="胶囊名称（如 上海天气）"
                    className="flex-1 min-w-0 px-2 py-1 rounded-lg text-xs outline-none"
                    style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                  />
                  <button
                    type="button"
                    onClick={() => removeSlot(idx)}
                    title="移除该胶囊"
                    className="p-1 rounded-lg sidebar-row cursor-pointer shrink-0"
                    style={{ color: 'var(--text-muted)' }}
                  >
                    <X size={13} />
                  </button>
                </div>
                {isAi && (
                  <input
                    type="text"
                    maxLength={80}
                    value={slot.hint}
                    onChange={(e) => updateSlot(idx, { hint: e.target.value })}
                    placeholder="告诉 Donut 这颗胶囊提炼什么（如：今日温度与天气，不超过 10 字）"
                    className="w-full px-2.5 py-1 rounded-lg text-[11.5px] outline-none"
                    style={{
                      background: 'var(--bg-sidebar)',
                      border: '1px solid var(--border-subtle)',
                      color: 'var(--text-secondary)',
                    }}
                  />
                )}
              </div>
            )
          })}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 pt-0.5">
        {PRESET_SLOTS.map((p) => {
          const dupLocal = p.source !== 'ai' && slots.some((s) => s.source === p.source)
          const disabled = atCap || dupLocal
          return (
            <button
              key={p.source}
              type="button"
              disabled={disabled}
              onClick={() => addPreset(p.source, p.source === 'ai' ? '上海天气' : p.label, p.hint)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] sidebar-row pressable cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-secondary)',
              }}
            >
              <Plus size={10} />
              <span>{p.source === 'ai' ? '自定义 AI 胶囊' : p.label}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
