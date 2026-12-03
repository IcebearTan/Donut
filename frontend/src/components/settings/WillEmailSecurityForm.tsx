import { useState } from 'react'
import { Loader2, Mail } from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import { InlineErrorBanner } from './SettingsPrimitives'

interface Props {
  user: UserProfile
  onUserUpdated: (user: UserProfile) => void
  onToast?: (msg: string) => void
}

/**
 * Will-only login email binding / update form embedded inside "管理账户安全信息".
 */
export function WillEmailSecurityForm({ user, onUserUpdated, onToast }: Props) {
  const [email, setEmail] = useState(user.email || '')
  const [currentPassword, setCurrentPassword] = useState('')
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')

  const trimmed = email.trim().toLowerCase()
  const changed = trimmed !== (user.email || '').trim().toLowerCase()
  const canSubmit = Boolean(trimmed && changed && currentPassword && !saving)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!canSubmit) return
    setSaving(true)
    setErr('')
    try {
      const res = await api.updateEmail(trimmed, currentPassword)
      onUserUpdated(res.user)
      setEmail(res.user.email || trimmed)
      setCurrentPassword('')
      onToast?.('登录邮箱已更新')
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : '更新邮箱失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="space-y-3 pb-5"
      style={{ borderBottom: '1px solid var(--border-subtle)' }}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="text-[13.5px] font-medium">登录邮箱</div>
        <span className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
          {user.email ? `当前：${user.email}` : '尚未绑定'}
        </span>
      </div>

      <InlineErrorBanner message={err} />

      <div className="space-y-2.5 max-w-md">
        <input
          type="email"
          value={email}
          onChange={(e) => {
            setEmail(e.target.value)
            if (err) setErr('')
          }}
          placeholder="输入常用邮箱（绑定后可用于邮箱登录）"
          autoComplete="email"
          className="w-full px-3.5 py-2 rounded-xl text-sm outline-none portal-field"
        />

        {changed && trimmed && (
          <input
            type="password"
            value={currentPassword}
            onChange={(e) => {
              setCurrentPassword(e.target.value)
              if (err) setErr('')
            }}
            placeholder="输入当前登录密码以确认修改"
            autoComplete="current-password"
            className="w-full px-3.5 py-2 rounded-xl text-sm outline-none portal-field"
          />
        )}

        <button
          type="submit"
          disabled={!canSubmit}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-40"
          style={{
            background: canSubmit ? 'var(--accent)' : 'var(--bg-elevated)',
            color: canSubmit ? 'var(--accent-contrast)' : 'var(--text-primary)',
            border: '1px solid var(--border-subtle)',
          }}
        >
          {saving ? <Loader2 size={13} className="animate-spin" /> : <Mail size={13} />}
          <span>{user.email ? '更新邮箱' : '绑定邮箱'}</span>
        </button>
      </div>
    </form>
  )
}
