import { useState } from 'react'
import { Check, Loader2, Trash2, X } from 'lucide-react'
import type {
  BriefingCadence,
  BriefingLength,
  BriefingSectionCatalogItem,
  BriefingStream,
  BriefingTemplate,
  BriefingTone,
} from '../../../api/client'
import { BriefingCapsulesEditor } from './BriefingCapsulesEditor'
import { BriefingSourcesPicker } from './BriefingSourcesPicker'
import { CADENCE_LABELS, LENGTH_OPTIONS, TONE_OPTIONS, WEEKDAY_NAMES } from './briefingsMeta'
import { BACK_PRIORITY, useBackHandler } from '../../../utils/nativeBridge'

export type BriefingStreamDraft = Omit<
  BriefingStream,
  'cron_expr' | 'cron_job_id' | 'created_at' | 'updated_at'
> & { cron_expr?: string }

interface Props {
  initial: BriefingStream | null
  preset?: BriefingTemplate | null
  defaultCity: string
  sectionCatalog: BriefingSectionCatalogItem[]
  templates: BriefingTemplate[]
  saving: boolean
  onSave: (draft: BriefingStreamDraft, isEdit: boolean) => Promise<void>
  onDelete?: (streamId: string) => Promise<void>
  onClose: () => void
}

function buildInitialDraft(
  initial: BriefingStream | null,
  preset: BriefingTemplate | null | undefined,
  catalog: BriefingSectionCatalogItem[],
): BriefingStreamDraft {
  const src = initial || preset
  const secMap = new Map<string, boolean>()
  for (const s of src?.sections || []) secMap.set(s.id, Boolean(s.enabled))
  const sections = catalog.map((c) => ({
    id: c.id,
    enabled: secMap.has(c.id) ? Boolean(secMap.get(c.id)) : c.id === 'focus' || c.id === 'ledger',
  }))
  return {
    id: initial ? initial.id : preset?.id || '',
    name: src?.name || '新简报刊物',
    cadence: (src?.cadence as BriefingCadence) || 'weekly',
    enabled: initial ? initial.enabled : true,
    schedule_time: src?.schedule_time || '08:30',
    weekday: src?.weekday ?? 0,
    monthday: src?.monthday ?? 1,
    month: src?.month ?? 12,
    cron_expr: initial?.cron_expr || '',
    sections,
    metrics_config: src?.metrics_config || {
      max_count: 4,
      slots: [
        { id: 'focus', label: '今日焦点', source: 'focus', hint: '' },
        { id: 'ledger', label: '近期消费', source: 'ledger', hint: '' },
        { id: 'pomodoro', label: '番茄专注', source: 'pomodoro', hint: '' },
      ],
    },
    source_ids: initial?.source_ids || [],
    skip_if_empty: Boolean(initial?.skip_if_empty),
    weather_city: initial?.weather_city || '',
    news_topics: initial?.news_topics || [],
    custom_prompt: initial?.custom_prompt || '',
    tone: (src?.tone as BriefingTone) || 'warm',
    length: (src?.length as BriefingLength) || 'concise',
    deliver_chat_card: src?.deliver_chat_card ?? true,
    deliver_banner: src?.deliver_banner ?? true,
  }
}

export function BriefingStreamModal({
  initial,
  preset,
  defaultCity,
  sectionCatalog,
  templates,
  saving,
  onSave,
  onDelete,
  onClose,
}: Props) {
  const isEdit = Boolean(initial)
  const [draft, setDraft] = useState<BriefingStreamDraft>(() =>
    buildInitialDraft(initial, preset, sectionCatalog),
  )
  const [topicsInput, setTopicsInput] = useState(() => (initial?.news_topics || []).join('，'))
  const [confirmDelete, setConfirmDelete] = useState(false)
  useBackHandler(true, () => {
    if (confirmDelete) {
      setConfirmDelete(false)
      return true
    }
    if (!saving) onClose()
    return true
  }, BACK_PRIORITY.MODAL)

  const enabledSecSet = new Set(draft.sections.filter((s) => s.enabled).map((s) => s.id))

  function toggleSection(id: string) {
    setDraft((prev) => ({
      ...prev,
      sections: prev.sections.map((s) => (s.id === id ? { ...s, enabled: !s.enabled } : s)),
    }))
  }

  function applyTemplate(tpl: BriefingTemplate) {
    setDraft(buildInitialDraft(null, tpl, sectionCatalog))
    setTopicsInput('')
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (saving || !draft.name.trim()) return
    const topics = topicsInput
      .split(/[,，、\n]+/)
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 8)
    await onSave({ ...draft, name: draft.name.trim(), news_topics: topics }, isEdit)
  }

  return (
    <div
      data-testid="briefing-stream-modal"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/45 animate-backdrop-in"
      onClick={() => !saving && onClose()}
    >
      <form
        onSubmit={handleSubmit}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl max-h-[90vh] flex flex-col rounded-3xl p-5 sm:p-6 space-y-4 animate-modal-in"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-md)',
        }}
      >
        <div className="flex items-start justify-between gap-3 shrink-0">
          <div>
            <h3 className="text-[16px] font-semibold tracking-tight">
              {isEdit ? `配置「${initial?.name}」` : '新建简报刊物'}
            </h3>
            <p className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
              勾选需要的板块与出刊周期，保存后自动同步底层定时任务
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-xl sidebar-row cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto chat-scroll space-y-4 pr-0.5">
          {!isEdit && (
            <div className="space-y-1.5">
              <div className="text-[11.5px] font-medium" style={{ color: 'var(--text-muted)' }}>
                快速套用模板
              </div>
              <div className="flex flex-wrap gap-1.5">
                {templates.map((tpl) => (
                  <button
                    key={tpl.id}
                    type="button"
                    onClick={() => applyTemplate(tpl)}
                    className="px-2.5 py-1 rounded-full text-xs sidebar-row pressable cursor-pointer"
                    style={{
                      background: draft.cadence === tpl.cadence && draft.name === tpl.name ? 'var(--accent)' : 'var(--bg-elevated)',
                      color: draft.cadence === tpl.cadence && draft.name === tpl.name ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                    }}
                  >
                    {tpl.name}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="space-y-1 block">
              <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                刊物名称
              </span>
              <input
                type="text"
                required
                maxLength={32}
                value={draft.name}
                onChange={(e) => setDraft((p) => ({ ...p, name: e.target.value }))}
                placeholder="例如：每日简报 / AI 周报"
                className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              />
            </label>

            <label className="space-y-1 block">
              <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                出刊周期
              </span>
              <select
                value={draft.cadence}
                onChange={(e) => setDraft((p) => ({ ...p, cadence: e.target.value as BriefingCadence }))}
                className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              >
                {(['daily', 'weekly', 'monthly', 'yearly', 'custom'] as BriefingCadence[]).map((c) => (
                  <option key={c} value={c}>
                    {CADENCE_LABELS[c]}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {draft.cadence !== 'custom' ? (
              <label className="space-y-1 block">
                <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  触发时间（北京时间）
                </span>
                <input
                  type="time"
                  value={draft.schedule_time}
                  onChange={(e) => setDraft((p) => ({ ...p, schedule_time: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                />
              </label>
            ) : (
              <label className="space-y-1 block col-span-2 sm:col-span-3">
                <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  自定义 Cron 表达式（5 段，默认 Asia/Shanghai）
                </span>
                <input
                  type="text"
                  required
                  value={draft.cron_expr || ''}
                  onChange={(e) => setDraft((p) => ({ ...p, cron_expr: e.target.value }))}
                  placeholder="例如：0 18 * * 5（每周五 18:00）"
                  className="w-full px-3 py-2 rounded-xl text-sm font-mono outline-none"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                />
              </label>
            )}

            {draft.cadence === 'weekly' && (
              <label className="space-y-1 block">
                <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  每周几
                </span>
                <select
                  value={draft.weekday}
                  onChange={(e) => setDraft((p) => ({ ...p, weekday: Number(e.target.value) }))}
                  className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                >
                  {WEEKDAY_NAMES.map((w, idx) => (
                    <option key={w} value={idx}>
                      {w}
                    </option>
                  ))}
                </select>
              </label>
            )}

            {(draft.cadence === 'monthly' || draft.cadence === 'yearly') && (
              <label className="space-y-1 block">
                <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  几号
                </span>
                <input
                  type="number"
                  min={1}
                  max={draft.cadence === 'monthly' ? 28 : 31}
                  value={draft.monthday}
                  onChange={(e) => setDraft((p) => ({ ...p, monthday: Number(e.target.value) || 1 }))}
                  className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                />
              </label>
            )}

            {draft.cadence === 'yearly' && (
              <label className="space-y-1 block">
                <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  几月
                </span>
                <input
                  type="number"
                  min={1}
                  max={12}
                  value={draft.month}
                  onChange={(e) => setDraft((p) => ({ ...p, month: Number(e.target.value) || 12 }))}
                  className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                  style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
                />
              </label>
            )}
          </div>

          <div className="space-y-2">
            <div className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
              播报内容板块（按需勾选）
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {sectionCatalog.map((sec) => {
                const on = enabledSecSet.has(sec.id)
                return (
                  <button
                    key={sec.id}
                    type="button"
                    onClick={() => toggleSection(sec.id)}
                    className="flex items-start gap-2.5 p-2.5 rounded-2xl text-left pressable cursor-pointer transition-colors"
                    style={{
                      background: on ? 'var(--bg-elevated)' : 'var(--bg-sidebar)',
                      border: `1px solid ${on ? 'var(--border-strong)' : 'var(--border-subtle)'}`,
                    }}
                  >
                    <span
                      className="mt-0.5 w-4 h-4 rounded-md flex items-center justify-center shrink-0"
                      style={{
                        background: on ? 'var(--accent)' : 'transparent',
                        color: on ? 'var(--accent-contrast)' : 'transparent',
                        border: on ? 'none' : '1px solid var(--border-strong)',
                      }}
                    >
                      <Check size={11} strokeWidth={3} />
                    </span>
                    <span className="min-w-0">
                      <span className="block text-xs font-medium">{sec.label}</span>
                      <span className="block text-[11px] mt-0.5 leading-snug" style={{ color: 'var(--text-muted)' }}>
                        {sec.desc}
                      </span>
                    </span>
                  </button>
                )
              })}
            </div>
          </div>

          {enabledSecSet.has('weather') && (
            <label className="space-y-1 block">
              <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                天气城市（留空则使用默认城市：{defaultCity}）
              </span>
              <input
                type="text"
                maxLength={24}
                value={draft.weather_city}
                onChange={(e) => setDraft((p) => ({ ...p, weather_city: e.target.value }))}
                placeholder={defaultCity}
                className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              />
            </label>
          )}

          {enabledSecSet.has('news_topics') && (
            <label className="space-y-1 block">
              <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                关注话题关键词（逗号分隔，最多 8 个）
              </span>
              <input
                type="text"
                value={topicsInput}
                onChange={(e) => setTopicsInput(e.target.value)}
                placeholder="例如：AI 前沿，设计趋势，科技财经"
                className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              />
            </label>
          )}

          {enabledSecSet.has('sources') && (
            <BriefingSourcesPicker
              selectedIds={draft.source_ids || []}
              skipIfEmpty={Boolean(draft.skip_if_empty)}
              onChangeSelected={(source_ids) => setDraft((p) => ({ ...p, source_ids }))}
              onChangeSkipIfEmpty={(skip_if_empty) => setDraft((p) => ({ ...p, skip_if_empty }))}
            />
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="space-y-1 block">
              <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                写作风格
              </span>
              <select
                value={draft.tone}
                onChange={(e) => setDraft((p) => ({ ...p, tone: e.target.value as BriefingTone }))}
                className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              >
                {TONE_OPTIONS.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label} — {t.desc}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 block">
              <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                篇幅偏好
              </span>
              <select
                value={draft.length}
                onChange={(e) => setDraft((p) => ({ ...p, length: e.target.value as BriefingLength }))}
                className="w-full px-3 py-2 rounded-xl text-sm outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              >
                {LENGTH_OPTIONS.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.label} — {l.desc}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <BriefingCapsulesEditor
            slots={draft.metrics_config?.slots || []}
            maxCapsules={draft.metrics_config?.max_count || 4}
            onChange={(slots) =>
              setDraft((p) => ({
                ...p,
                metrics_config: { max_count: p.metrics_config?.max_count || 4, slots },
              }))
            }
          />

          <label className="space-y-1 block">
            <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
              额外定制指令（可选）
            </span>
            <textarea
              rows={2}
              maxLength={600}
              value={draft.custom_prompt}
              onChange={(e) => setDraft((p) => ({ ...p, custom_prompt: e.target.value }))}
              placeholder="例如：结尾给一句轻松的今日建议；周报里帮我挑出下周最该减负的一件事"
              className="w-full px-3 py-2 rounded-xl text-sm outline-none resize-none"
              style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
            />
          </label>

          <div
            className="p-3 rounded-2xl space-y-2"
            style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
          >
            <div className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
              送达方式（可按刊物独立开关）
            </div>
            <label className="flex items-center justify-between gap-2 text-xs cursor-pointer">
              <span>在主对话生成轻量折叠简报卡片（不占模型上下文，直接能追问）</span>
              <input
                type="checkbox"
                checked={draft.deliver_chat_card}
                onChange={(e) => setDraft((p) => ({ ...p, deliver_chat_card: e.target.checked }))}
              />
            </label>
            <label className="flex items-center justify-between gap-2 text-xs cursor-pointer">
              <span>右上角弹出 macOS 侧向提醒气泡（离线不丢，点击滑出全文）</span>
              <input
                type="checkbox"
                checked={draft.deliver_banner}
                onChange={(e) => setDraft((p) => ({ ...p, deliver_banner: e.target.checked }))}
              />
            </label>
          </div>
        </div>

        <div
          className="flex items-center justify-between gap-2 pt-3 shrink-0"
          style={{ borderTop: '1px solid var(--border-subtle)' }}
        >
          <div>
            {isEdit && onDelete && initial && (
              confirmDelete ? (
                <div className="inline-flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void onDelete(initial.id)}
                    className="px-3 py-1.5 rounded-full text-xs font-medium cursor-pointer"
                    style={{ background: 'var(--danger)', color: '#fff' }}
                  >
                    确认删除刊物
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDelete(false)}
                    className="px-2.5 py-1.5 rounded-full text-xs cursor-pointer"
                    style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                  >
                    取消
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => setConfirmDelete(true)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-full text-xs sidebar-row cursor-pointer"
                  style={{ color: 'var(--danger)' }}
                >
                  <Trash2 size={13} />
                  <span>删除刊物</span>
                </button>
              )
            )}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={saving}
              onClick={onClose}
              className="px-4 py-2 rounded-full text-xs font-medium cursor-pointer"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
            >
              取消
            </button>
            <button
              type="submit"
              disabled={saving || !draft.name.trim()}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-medium pressable cursor-pointer disabled:opacity-40"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              {saving && <Loader2 size={13} className="animate-spin" />}
              <span>{isEdit ? '保存并同步定时' : '创建并启用'}</span>
            </button>
          </div>
        </div>
      </form>
    </div>
  )
}
