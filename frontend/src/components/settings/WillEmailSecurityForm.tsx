import { useState } from 'react'
import { Loader2, Mail, Send, ShieldCheck } from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import { useEmailCodeCountdown } from '../../hooks/useEmailCodeCountdown'
import { InlineErrorBanner } from './SettingsPrimitives'

interface Props {
  user: UserProfile
  onUserUpdated: (user: UserProfile) => void
  onToast?: (msg: string) => void
}

/**
 * Will-only login email binding / rebinding form using 6-digit email verification code.
 */
export function WillEmailSecurityForm({ user, onUserUpdated, onToast }: Props) {
  const [email, setEmail] = useState(user.email || '')
  const [code, setCode] = useState('')
  const [sendingCode, setSendingCode] = useState(false)
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')
  const [info, setInfo] = useState('')
  const { countdown, startCountdown, resetCountdown } = useEmailCodeCountdown()

  const trimmed = email.trim().toLowerCase()
  const currentLower = (user.email || '').trim().toLowerCase()
  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)
  const changed = Boolean(trimmed) && trimmed !== currentLower
  const canSendCode = Boolean(emailValid && changed && !sendingCode && countdown === 0)
  const canSubmit = Boolean(emailValid && changed && code.trim().length === 6 && !saving)

  async function handleSendCode() {
    if (!canSendCode) return
    setSendingCode(true)
    setErr('')
    setInfo('')
    try {
      const res = await api.sendEmailCode('change_email', trimmed)
      startCountdown(res.cooldown_seconds || 60)
      setInfo(`验证码已发送至 ${res.email}，10 分钟内有效`)
      onToast?.('验证码已发送，请查收邮箱')
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : '发送验证码失败')
    } finally {
      setSendingCode(false)
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!canSubmit) return
    setSaving(true)
    setErr('')
    try {
      const res = await api.updateEmail(trimmed, code.trim())
      onUserUpdated(res.user)
      setEmail(res.user.email || trimmed)
      setCode('')
      setInfo('')
      resetCountdown()
      onToast?.(user.email ? '登录邮箱已换绑' : '登录邮箱已绑定')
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
      {info && !err && (
        <div
          className="px-3 py-2 rounded-xl text-xs flex items-center gap-1.5"
          style={{
            background: 'color-mix(in srgb, var(--success) 10%, var(--bg-surface))',
            color: 'var(--success)',
            border: '1px solid color-mix(in srgb, var(--success) 24%, transparent)',
          }}
        >
          <ShieldCheck size={13} className="shrink-0" />
          <span>{info}</span>
        </div>
      )}

      <div className="space-y-2.5 max-w-md">
        <input
          type="email"
          value={email}
          onChange={(e) => {
            setEmail(e.target.value)
            if (err) setErr('')
            if (info) setInfo('')
          }}
          placeholder="输入新登录邮箱（如 name@mail2.sysu.edu.cn）"
          autoComplete="email"
          className="w-full px-3.5 py-2 rounded-xl text-sm outline-none portal-field"
        />

        {changed && (
          <div className="flex items-center gap-2">
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              value={code}
              onChange={(e) => {
                setCode(e.target.value.replace(/\D/g, '').slice(0, 6))
                if (err) setErr('')
              }}
              placeholder="输入 6 位邮箱验证码"
              autoComplete="one-time-code"
              className="flex-1 min-w-0 px-3.5 py-2 rounded-xl text-sm outline-none portal-field tabular-nums tracking-wider"
            />
            <button
              type="button"
              disabled={!canSendCode}
              onClick={() => void handleSendCode()}
              className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium pressable cursor-pointer shrink-0 disabled:opacity-45"
              style={{
                background: 'var(--bg-elevated)',
                color: 'var(--text-primary)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              {sendingCode ? <Loader2 size={13} className="animate-spin" /> : <Send size={12} />}
              <span className="tabular-nums">
                {countdown > 0 ? `${countdown}s 后重发` : '获取验证码'}
              </span>
            </button>
          </div>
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
          <span>{user.email ? '验证并换绑邮箱' : '验证并绑定邮箱'}</span>
        </button>
      </div>
    </form>
  )
}
