import { useEffect, useMemo, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Code2, Eye, Loader2, Plus, Sparkles } from 'lucide-react'
import { api, type PersonaPreset, type UserProfile } from '../../api/client'
import { EDITION_CONFIG } from '../../edition'
import { AssistantAvatar, BrandAssistantAvatar } from '../BrandAssistantAvatar'
import { SlidingTabs } from '../ui/SlidingTabs'
import { InlineErrorBanner, SettingsCard, StickySaveBar } from './SettingsPrimitives'

interface Snapshot {
  assistantName: string
  soulMd: string
  userMd: string
}

interface Props {
  user: UserProfile
  onUserUpdated: (user: UserProfile) => void
  onToast?: (msg: string) => void
}

function normalizeSoulBody(md: string): string {
  return md.replace(/^#\s+.+$/m, '').replace(/\s+/g, ' ').trim()
}

export function AssistantPersonaSection({ user, onUserUpdated, onToast }: Props) {
  const defaultName = EDITION_CONFIG.brandName
  const [assistantName, setAssistantName] = useState(user.assistant_name || defaultName)
  const [assistantAvatarUrl, setAssistantAvatarUrl] = useState(user.assistant_avatar_url || '')
  const [uploadingAvatar, setUploadingAvatar] = useState(false)
  const [soulMd, setSoulMd] = useState('')
  const [userMd, setUserMd] = useState('')
  const [presets, setPresets] = useState<PersonaPreset[]>([])
  const [appliedPresetId, setAppliedPresetId] = useState<string | null>(null)
  const [initial, setInitial] = useState<Snapshot>({
    assistantName: user.assistant_name || defaultName,
    soulMd: '',
    userMd: '',
  })
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')
  const [soulMode, setSoulMode] = useState<'edit' | 'preview'>('edit')
  const [userMode, setUserMode] = useState<'edit' | 'preview'>('edit')
  const avatarInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    setAssistantAvatarUrl(user.assistant_avatar_url || '')
  }, [user.assistant_avatar_url])

  useEffect(() => {
    let alive = true
    api
      .getPersona()
      .then((res) => {
        if (!alive) return
        const snap: Snapshot = {
          assistantName: res.assistant_name || defaultName,
          soulMd: res.soul_md || '',
          userMd: res.user_md || '',
        }
        setAssistantName(snap.assistantName)
        setAssistantAvatarUrl(res.assistant_avatar_url || user.assistant_avatar_url || '')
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
  }, [defaultName, user.assistant_avatar_url])

  // Determine the active personality preset: explicit pick -> matched SOUL.md -> default first preset ("利落实用" / "清醒学长")
  const activePresetId = useMemo(() => {
    if (appliedPresetId) return appliedPresetId
    if (presets.length === 0) return null
    const norm = normalizeSoulBody(soulMd)
    if (norm) {
      const matched = presets.find((p) => normalizeSoulBody(p.soul) === norm)
      if (matched) return matched.id
    }
    return presets[0].id
  }, [appliedPresetId, presets, soulMd])

  const dirty =
    !loading &&
    (assistantName !== initial.assistantName ||
      soulMd !== initial.soulMd ||
      userMd !== initial.userMd)

  function handleReset() {
    setAssistantName(initial.assistantName)
    setSoulMd(initial.soulMd)
    setUserMd(initial.userMd)
    setAppliedPresetId(null)
    setErr('')
  }

  function applyPreset(preset: PersonaPreset) {
    const cleanName = assistantName.trim() || defaultName
    setSoulMd(preset.soul.replace(/^#\s+.+$/m, `# ${cleanName}`))
    setAppliedPresetId(preset.id)
    setSoulMode('edit')
    setErr('')
    onToast?.(`已切换「${preset.label}」模板，记得点击保存`)
  }

  async function handleAvatarUpload(file: File | undefined) {
    if (!file || uploadingAvatar) return
    setUploadingAvatar(true)
    setErr('')
    try {
      const res = await api.uploadAvatar(file, 'assistant')
      setAssistantAvatarUrl(res.url)
      onUserUpdated(res.user)
      onToast?.('助手头像已更新')
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : '上传头像失败')
    } finally {
      setUploadingAvatar(false)
      if (avatarInputRef.current) avatarInputRef.current.value = ''
    }
  }

  async function handleUseDefaultAvatar() {
    if (!assistantAvatarUrl || uploadingAvatar) return
    setUploadingAvatar(true)
    setErr('')
    try {
      const res = await api.resetAvatar('assistant')
      setAssistantAvatarUrl('')
      onUserUpdated(res.user)
      onToast?.('已恢复默认助手形象')
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : '恢复默认形象失败')
    } finally {
      setUploadingAvatar(false)
    }
  }

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    if (saving || loading) return
    setSaving(true)
    setErr('')
    try {
      const nextName = assistantName.trim() || defaultName
      const res = await api.savePersona({
        assistant_name: nextName,
        assistant_emoji: user.assistant_emoji || '🍩',
        soul_md: soulMd,
        user_md: userMd,
      })
      setInitial({ assistantName: nextName, soulMd, userMd })
      setAssistantName(nextName)
      onUserUpdated(res.user)
      onToast?.('助手人设与长期档案已保存')
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const isDefaultAvatar = !assistantAvatarUrl

  return (
    <form onSubmit={handleSave} className="space-y-5 animate-msg-in min-w-0 max-w-full">
      <InlineErrorBanner message={err} />

      <input
        ref={avatarInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp,image/gif"
        className="hidden"
        onChange={(e) => void handleAvatarUpload(e.target.files?.[0])}
      />

      {/* Redesigned Centered Avatar & Name Card */}
      <SettingsCard className="space-y-5">
        <div className="flex flex-col items-center pt-1">
          {/* Active Assistant Avatar Hero */}
          <div
            className="w-24 h-24 rounded-full flex items-center justify-center"
            style={{
              background: isDefaultAvatar ? 'transparent' : 'var(--bg-elevated)',
              border: isDefaultAvatar ? 'none' : '1px solid var(--border-subtle)',
              boxShadow: isDefaultAvatar ? 'none' : 'var(--shadow-card)',
            }}
          >
            <AssistantAvatar
              avatarUrl={assistantAvatarUrl}
              sizeClass={isDefaultAvatar ? 'w-22 h-22' : 'w-24 h-24'}
              animated
              label={assistantName || defaultName}
            />
          </div>

          {/* Two Circular Style Pickers: Default Animated Emblem + Custom Upload (+) */}
          <div className="mt-4 flex items-center justify-center gap-5">
            <button
              type="button"
              data-testid="assistant-avatar-default-btn"
              disabled={uploadingAvatar}
              onClick={() => void handleUseDefaultAvatar()}
              className="flex flex-col items-center gap-1.5 pressable cursor-pointer disabled:opacity-50"
            >
              <span
                className="w-12 h-12 rounded-full flex items-center justify-center transition-all"
                style={{
                  background: 'var(--bg-elevated)',
                  border: `2px solid ${isDefaultAvatar ? 'var(--accent)' : 'var(--border-subtle)'}`,
                  boxShadow: isDefaultAvatar ? 'var(--shadow-sm)' : 'none',
                }}
              >
                <BrandAssistantAvatar className="w-8 h-8" animated />
              </span>
              <span
                className="text-[11px] font-medium"
                style={{ color: isDefaultAvatar ? 'var(--text-primary)' : 'var(--text-muted)' }}
              >
                默认形象
              </span>
            </button>

            <button
              type="button"
              data-testid="assistant-avatar-upload-btn"
              disabled={uploadingAvatar}
              onClick={() => avatarInputRef.current?.click()}
              className="flex flex-col items-center gap-1.5 pressable cursor-pointer disabled:opacity-50"
            >
              <span
                className="relative w-12 h-12 rounded-full flex items-center justify-center transition-all overflow-hidden"
                style={{
                  background: 'var(--bg-elevated)',
                  border: !isDefaultAvatar
                    ? '2px solid var(--accent)'
                    : '1.5px dashed var(--border-strong)',
                  color: 'var(--text-secondary)',
                }}
              >
                {uploadingAvatar ? (
                  <Loader2 size={18} className="animate-spin" />
                ) : !isDefaultAvatar ? (
                  <>
                    <img
                      src={assistantAvatarUrl}
                      alt="自定义头像"
                      className="w-full h-full object-cover opacity-85"
                    />
                    <span
                      className="absolute inset-0 flex items-center justify-center bg-black/25 text-white"
                      aria-hidden="true"
                    >
                      <Plus size={16} strokeWidth={2.5} />
                    </span>
                  </>
                ) : (
                  <Plus size={19} strokeWidth={2} />
                )}
              </span>
              <span
                className="text-[11px] font-medium"
                style={{ color: !isDefaultAvatar ? 'var(--text-primary)' : 'var(--text-muted)' }}
              >
                自定义
              </span>
            </button>
          </div>
        </div>

        {/* Assistant Name Input */}
        <div className="pt-1">
          <label
            htmlFor="assistant-name-input"
            className="block text-xs font-medium mb-1.5"
            style={{ color: 'var(--text-secondary)' }}
          >
            助手名称
          </label>
          <input
            id="assistant-name-input"
            value={assistantName}
            onChange={(e) => setAssistantName(e.target.value)}
            maxLength={24}
            placeholder={defaultName}
            className="w-full px-3.5 py-2.5 rounded-xl text-sm outline-none portal-field"
          />
        </div>
      </SettingsCard>

      {/* Personality Presets (with default active highlight) */}
      {presets.length > 0 && (
        <SettingsCard
          title="性格模板"
          description="一键填充 SOUL.md 的初始骨架，套用后可继续在下方自由微调"
        >
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            {presets.map((p) => {
              const isSelected = activePresetId === p.id
              return (
                <button
                  key={p.id}
                  type="button"
                  data-testid={`persona-preset-${p.id}`}
                  data-active={isSelected ? 'true' : 'false'}
                  onClick={() => applyPreset(p)}
                  className="relative text-left p-3.5 rounded-xl sidebar-row pressable cursor-pointer transition-all"
                  style={{
                    background: isSelected ? 'var(--bg-surface)' : 'var(--bg-sidebar)',
                    border: `1.5px solid ${isSelected ? 'var(--accent)' : 'var(--border-subtle)'}`,
                    boxShadow: isSelected ? 'var(--shadow-sm)' : 'none',
                  }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[13.5px] font-semibold flex items-center gap-1.5 min-w-0">
                      <Sparkles
                        size={13}
                        className="shrink-0"
                        style={{ color: isSelected ? 'var(--text-primary)' : 'var(--text-muted)' }}
                      />
                      <span className="truncate">{p.label}</span>
                    </span>
                    {isSelected && (
                      <span
                        className="w-5 h-5 rounded-full flex items-center justify-center shrink-0"
                        style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
                      >
                        <Check size={11} strokeWidth={2.7} />
                      </span>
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

      {/* Markdown Studio: SOUL.md & USER.md (overflow-safe) */}
      <SettingsCard
        title="核心人设与偏好档案"
        description="支持 Markdown 语法，可随时切换预览查看助手读取到的结构化指令"
        className="min-w-0 overflow-hidden"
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

        <div className="pt-2 min-w-0" style={{ borderTop: '1px solid var(--border-subtle)' }}>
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
    <div className="space-y-2 min-w-0 max-w-full">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <label className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
          {label}
        </label>
        <div className="flex items-center gap-2">
          <span className="text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
            {value.length} 字
          </span>
          <SlidingTabs<'edit' | 'preview'>
            rounded="lg"
            size="xs"
            className="!p-0.5"
            buttonClassName="!px-2 !py-0.5 !gap-1"
            value={mode}
            onChange={onModeChange}
            items={[
              { id: 'edit', label: '编辑', icon: <Code2 size={11} /> },
              { id: 'preview', label: '预览', icon: <Eye size={11} /> },
            ]}
          />
        </div>
      </div>

      {mode === 'edit' ? (
        <textarea
          rows={rows}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={disabled}
          placeholder={placeholder}
          className="w-full max-w-full p-3.5 rounded-xl text-[13px] leading-relaxed outline-none resize-y font-mono portal-field whitespace-pre-wrap break-words"
        />
      ) : (
        <div
          className="min-h-[140px] max-w-full min-w-0 p-4 rounded-xl md-body text-[13.5px] overflow-x-hidden"
          style={{
            background: 'var(--bg-elevated)',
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
