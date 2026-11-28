import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Code2, Eye, ShieldCheck, Sparkles } from 'lucide-react'
import { api, type PersonaPreset, type UserProfile } from '../../api/client'
import { InlineErrorBanner, SectionHeader, SettingsCard, StickySaveBar } from './SettingsPrimitives'

const ASSISTANT_EMOJIS = ['🍩', '🐻', '🐱', '🐰', '🦊', '🍓', '🍑', '✨', '🌙', '🌿', '☕', '🫶']

interface Snapshot {
  assistantName: string
  assistantEmoji: string
  soulMd: string
  userMd: string
}

interface Props {
  user: UserProfile
  onUserUpdated: (user: UserProfile) => void
  onToast?: (msg: string) => void
}

export function AssistantPersonaSection({ user, onUserUpdated, onToast }: Props) {
  const [assistantName, setAssistantName] = useState(user.assistant_name || 'Donut')
  const [assistantEmoji, setAssistantEmoji] = useState(user.assistant_emoji || '🍩')
  const [soulMd, setSoulMd] = useState('')
  const [userMd, setUserMd] = useState('')
  const [presets, setPresets] = useState<PersonaPreset[]>([])
  const [appliedPresetId, setAppliedPresetId] = useState<string | null>(null)
  const [initial, setInitial] = useState<Snapshot>({
    assistantName: user.assistant_name || 'Donut',
    assistantEmoji: user.assistant_emoji || '🍩',
    soulMd: '',
    userMd: '',
  })
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')
  const [soulMode, setSoulMode] = useState<'edit' | 'preview'>('edit')
  const [userMode, setUserMode] = useState<'edit' | 'preview'>('edit')

  useEffect(() => {
    let alive = true
    api
      .getPersona()
      .then((res) => {
        if (!alive) return
        const snap: Snapshot = {
          assistantName: res.assistant_name || 'Donut',
          assistantEmoji: res.assistant_emoji || '🍩',
          soulMd: res.soul_md || '',
          userMd: res.user_md || '',
        }
        setAssistantName(snap.assistantName)
        setAssistantEmoji(snap.assistantEmoji)
        setSoulMd(snap.soulMd)
        setUserMd(snap.userMd)
        setInitial(snap)
        setPresets(res.presets || [])
      })
      .catch(() => {})
      .finally(() => alive && setLoading(false))
    return () => {
      alive = false
    }
  }, [])

  const dirty =
    !loading &&
    (assistantName !== initial.assistantName ||
      assistantEmoji !== initial.assistantEmoji ||
      soulMd !== initial.soulMd ||
      userMd !== initial.userMd)

  function handleReset() {
    setAssistantName(initial.assistantName)
    setAssistantEmoji(initial.assistantEmoji)
    setSoulMd(initial.soulMd)
    setUserMd(initial.userMd)
    setAppliedPresetId(null)
    setErr('')
  }

  function applyPreset(preset: PersonaPreset) {
    const cleanName = assistantName.trim() || 'Donut'
    setSoulMd(preset.soul.replace(/^#\s+.+$/m, `# ${cleanName}`))
    setAppliedPresetId(preset.id)
    setSoulMode('edit')
    setErr('')
    onToast?.(`已套用「${preset.label}」模板，别忘了保存`)
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    if (saving || loading) return
    setSaving(true)
    setErr('')
    try {
      const nextName = assistantName.trim() || 'Donut'
      const nextEmoji = assistantEmoji.trim() || '🍩'
      const res = await api.savePersona({
        assistant_name: nextName,
        assistant_emoji: nextEmoji,
        soul_md: soulMd,
        user_md: userMd,
      })
      setInitial({
        assistantName: nextName,
        assistantEmoji: nextEmoji,
        soulMd,
        userMd,
      })
      setAssistantName(nextName)
      setAssistantEmoji(nextEmoji)
      onUserUpdated(res.user)
      onToast?.('助手人设与长期档案已保存，下一轮对话立即生效')
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSave} className="space-y-5 animate-msg-in">
      <SectionHeader
        title="助手人设与长期档案"
        description={`仅作用于 ${user.display_name} 的专属助手，与另一半的人设、长期记忆和技能完全独立隔离`}
      />

      <InlineErrorBanner message={err} />

      {/* Identity & Avatar Card */}
      <SettingsCard
        title="形象与称呼"
        description="定制侧边栏、对话气泡与状态栏中展示的助手形象"
      >
        <div
          className="flex items-center gap-4 p-4 rounded-xl"
          style={{
            background: 'var(--bg-sidebar)',
            border: '1px solid var(--border-subtle)',
          }}
        >
          <div
            className="w-13 h-13 rounded-2xl flex items-center justify-center text-3xl shrink-0"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            {assistantEmoji || '🍩'}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[15px] font-semibold truncate">{assistantName || 'Donut'}</div>
            <div className="flex items-center gap-1.5 text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
              <ShieldCheck size={12} className="shrink-0" />
              <span className="truncate">专属隔离人设 · 修改后下一轮生效</span>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
              助手名字
            </label>
            <input
              value={assistantName}
              onChange={(e) => setAssistantName(e.target.value)}
              maxLength={24}
              placeholder="Donut"
              className="w-full px-3.5 py-2 rounded-xl text-sm outline-none portal-field"
            />
          </div>
          <div>
            <label className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
              自定义头像 Emoji
            </label>
            <input
              value={assistantEmoji}
              onChange={(e) => setAssistantEmoji(e.target.value)}
              maxLength={8}
              placeholder="🍩"
              className="w-full px-3.5 py-2 rounded-xl text-sm outline-none portal-field"
            />
          </div>
        </div>

        <div>
          <div className="text-xs font-medium mb-2" style={{ color: 'var(--text-secondary)' }}>
            快捷选择形象
          </div>
          <div className="flex flex-wrap gap-2">
            {ASSISTANT_EMOJIS.map((em) => {
              const selected = assistantEmoji === em
              return (
                <button
                  key={em}
                  type="button"
                  onClick={() => setAssistantEmoji(em)}
                  className="w-10 h-10 rounded-xl text-lg flex items-center justify-center pressable cursor-pointer transition-all"
                  style={{
                    background: selected ? 'var(--bg-surface)' : 'var(--bg-sidebar)',
                    border: `1.5px solid ${selected ? 'var(--accent)' : 'var(--border-subtle)'}`,
                    boxShadow: selected ? 'var(--shadow-sm)' : 'none',
                  }}
                >
                  {em}
                </button>
              )
            })}
          </div>
        </div>
      </SettingsCard>

      {/* Personality Presets */}
      {presets.length > 0 && (
        <SettingsCard
          title="性格模板"
          description="一键填充 SOUL.md 的初始骨架，套用后可继续在下方自由微调"
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            {presets.map((p) => {
              const isApplied = appliedPresetId === p.id
              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => applyPreset(p)}
                  className="relative text-left p-3.5 rounded-xl sidebar-row pressable cursor-pointer transition-all"
                  style={{
                    background: isApplied ? 'var(--bg-surface)' : 'var(--bg-sidebar)',
                    border: `1.5px solid ${isApplied ? 'var(--accent)' : 'var(--border-subtle)'}`,
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13.5px] font-semibold flex items-center gap-1.5">
                      <Sparkles size={13} style={{ color: 'var(--text-muted)' }} />
                      <span>{p.label}</span>
                    </span>
                    {isApplied && (
                      <Check size={13} style={{ color: 'var(--text-primary)' }} />
                    )}
                  </div>
                  <div className="text-xs mt-1.5 leading-relaxed" style={{ color: 'var(--text-muted)' }}>
                    {p.desc}
                  </div>
                </button>
              )
            })}
          </div>
        </SettingsCard>
      )}

      {/* Markdown Studio: SOUL.md & USER.md */}
      <SettingsCard
        title="核心人设与偏好档案"
        description="支持 Markdown 语法，可随时切换预览查看助手读取到的结构化指令"
      >
        <MarkdownEditorField
          label="核心人设与沟通风格（SOUL.md）"
          value={soulMd}
          mode={soulMode}
          rows={9}
          disabled={loading}
          placeholder="描述你希望助手如何称呼你、语气节奏、思考方式和雷区…"
          onModeChange={setSoulMode}
          onChange={setSoulMd}
        />

        <div className="pt-2" style={{ borderTop: '1px solid var(--border-subtle)' }}>
          <MarkdownEditorField
            label="关于我的长期偏好档案（USER.md）"
            value={userMd}
            mode={userMode}
            rows={6}
            disabled={loading}
            placeholder="例如：你的专业方向、作息习惯、喜欢的输出结构、常用工具等…"
            onModeChange={setUserMode}
            onChange={setUserMd}
          />
        </div>
      </SettingsCard>

      <StickySaveBar
        visible={dirty}
        saving={saving}
        label="助手人设或偏好档案有未保存的更改"
        saveLabel="保存人设"
        saveTestId="save-persona-btn"
        onReset={handleReset}
      />
    </form>
  )
}

function MarkdownEditorField({
  label,
  value,
  mode,
  rows,
  disabled,
  placeholder,
  onModeChange,
  onChange,
}: {
  label: string
  value: string
  mode: 'edit' | 'preview'
  rows: number
  disabled: boolean
  placeholder: string
  onModeChange: (m: 'edit' | 'preview') => void
  onChange: (val: string) => void
}) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <label className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
          {label}
        </label>
        <div className="flex items-center gap-2">
          <span className="text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
            {value.length} 字
          </span>
          <div
            className="inline-flex p-0.5 rounded-lg text-[11px]"
            style={{ background: 'var(--bg-elevated)' }}
          >
            <button
              type="button"
              onClick={() => onModeChange('edit')}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md cursor-pointer transition-colors"
              style={{
                background: mode === 'edit' ? 'var(--bg-surface)' : 'transparent',
                color: mode === 'edit' ? 'var(--text-primary)' : 'var(--text-muted)',
              }}
            >
              <Code2 size={11} />
              <span>编辑</span>
            </button>
            <button
              type="button"
              onClick={() => onModeChange('preview')}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md cursor-pointer transition-colors"
              style={{
                background: mode === 'preview' ? 'var(--bg-surface)' : 'transparent',
                color: mode === 'preview' ? 'var(--text-primary)' : 'var(--text-muted)',
              }}
            >
              <Eye size={11} />
              <span>预览</span>
            </button>
          </div>
        </div>
      </div>

      {mode === 'edit' ? (
        <textarea
          rows={rows}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={disabled}
          placeholder={placeholder}
          className="w-full p-3.5 rounded-xl text-[13px] leading-relaxed outline-none resize-y font-mono portal-field"
        />
      ) : (
        <div
          className="min-h-[140px] p-4 rounded-xl md-body text-[13.5px]"
          style={{
            background: 'var(--bg-sidebar)',
            border: '1px solid var(--border-subtle)',
          }}
        >
          {value.trim() ? (
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{value}</ReactMarkdown>
          ) : (
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              暂无内容
            </span>
          )}
        </div>
      )}
    </div>
  )
}
