import { useState } from 'react'
import { Check, Eye, EyeOff, KeyRound, Loader2, Send, ShieldCheck } from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import { useEmailCodeCountdown } from '../../hooks/useEmailCodeCountdown'
import { InlineErrorBanner } from './SettingsPrimitives'

interface Props {
  user: UserProfile
  onToast?: (msg: string) => void
}

function PasswordField({
  id,
  value,
  placeholder,
  onChange,
}: {
  id: string
  value: string
  placeholder: string
  onChange: (val: string) => void
}) {
  const [visible, setVisible] = useState(false)
  return (
    <div className="relative flex items-center rounded-xl portal-field">
      <input
        id={id}
        type={visible ? 'text' : 'password'}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        autoComplete="new-password"
        className="w-full pl-3.5 pr-10 py-2 bg-transparent text-sm outline-none"
        style={{ color: 'var(--text-primary)' }}
      />
      <button
        type="button"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? '隐藏密码' : '显示密码'}
        className="absolute right-2 p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
        style={{ color: 'var(--text-muted)' }}
      >
        {visible ? <EyeOff size={14} /> : <Eye size={14} />}
      </button>
    </div>
  )
}

/**
 * Will-only password reset/change form verified via 6-digit email code + double new-password confirmation.
 */
export function WillPasswordSecurityForm({ user, onToast }: Props) {
  const [emailCode, setEmailCode] = useState('')
  const [newPw, setNewPw] = useState('')
  const [confirmPw, setConfirmPw] = useState('')
  const [sendingCode, setSendingCode] = useState(false)
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')
  const [info, setInfo] = useState('')
  const { countdown, startCountdown, resetCountdown } = useEmailCodeCountdown()

  const boundEmail = (user.email || '').trim()
  const pwLengthOk = newPw.length >= 8
  const pwMatchOk = confirmPw.length > 0 && newPw === confirmPw
  const canSendCode = Boolean(boundEmail && !sendingCode && countdown === 0)
  const canSubmit = Boolean(
    boundEmail && emailCode.trim().length === 6 && pwLengthOk && pwMatchOk && !saving,
  )

  async function handleSendCode() {
    if (!canSendCode) return
    setSendingCode(true)
    setErr('')
    setInfo('')
    try {
      const res = await api.sendEmailCode('change_password')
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
    if (!boundEmail) {
      setErr('请先在上方绑定登录邮箱后再修改密码')
      return
    }
    if (emailCode.trim().length !== 6) {
      setErr('请输入 6 位邮箱验证码')
      return
    }
    if (newPw.length < 8) {
      setErr('新密码至少需要 8 位')
      return
    }
    if (newPw !== confirmPw) {
      setErr('两次输入的新密码不一致')
      return
    }
    setSaving(true)
    setErr('')
    try {
      await api.changePassword({ email_code: emailCode.trim(), new_password: newPw })
      setEmailCode('')
      setNewPw('')
      setConfirmPw('')
      setInfo('')
      resetCountdown()
      onToast?.('登录密码已更新')
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : '修改密码失败')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="text-[13.5px] font-medium">修改登录密码</div>
        {boundEmail && (
          <span className="text-[11.5px] truncate" style={{ color: 'var(--text-muted)' }}>
            验证邮箱：{boundEmail}
          </span>
        )}
      </div>

      {!boundEmail && (
        <div
          className="px-3 py-2 rounded-xl text-xs"
          style={{
            background: 'var(--bg-elevated)',
            color: 'var(--text-muted)',
          }}
        >
          请先在上方完成邮箱绑定，绑定后可通过邮箱验证码修改登录密码。
        </div>
      )}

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

      <div className="space-y-3 max-w-md">
        <div>
          <label
            htmlFor="will-pw-code"
            className="block text-xs font-medium mb-1.5"
            style={{ color: 'var(--text-secondary)' }}
          >
            邮箱验证码
          </label>
          <div className="flex items-center gap-2">
            <input
              id="will-pw-code"
              type="text"
              inputMode="numeric"
              maxLength={6}
              disabled={!boundEmail}
              value={emailCode}
              onChange={(e) => {
                setEmailCode(e.target.value.replace(/\D/g, '').slice(0, 6))
                if (err) setErr('')
              }}
              placeholder="输入 6 位邮箱验证码"
              autoComplete="one-time-code"
              className="flex-1 min-w-0 px-3.5 py-2 rounded-xl text-sm outline-none portal-field tabular-nums tracking-wider disabled:opacity-50"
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
        </div>

        <div>
          <label
            htmlFor="will-new-pw"
            className="block text-xs font-medium mb-1.5"
            style={{ color: 'var(--text-secondary)' }}
          >
            新密码
          </label>
          <PasswordField
            id="will-new-pw"
            value={newPw}
            placeholder="输入新密码（至少 8 位）"
            onChange={(v) => {
              setNewPw(v)
              if (err) setErr('')
            }}
          />
        </div>

        <div>
          <label
            htmlFor="will-confirm-pw"
            className="block text-xs font-medium mb-1.5"
            style={{ color: 'var(--text-secondary)' }}
          >
            确认新密码
          </label>
          <PasswordField
            id="will-confirm-pw"
            value={confirmPw}
            placeholder="再次输入新密码以确认"
            onChange={(v) => {
              setConfirmPw(v)
              if (err) setErr('')
            }}
          />
        </div>

        {(newPw.length > 0 || confirmPw.length > 0) && (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11.5px] pt-0.5">
            <span
              className="inline-flex items-center gap-1"
              style={{ color: pwLengthOk ? 'var(--success)' : 'var(--text-muted)' }}
            >
              <Check size={12} />
              <span>至少 8 位字符</span>
            </span>
            <span
              className="inline-flex items-center gap-1"
              style={{
                color: pwMatchOk
                  ? 'var(--success)'
                  : confirmPw.length > 0
                    ? 'var(--danger)'
                    : 'var(--text-muted)',
              }}
            >
              <Check size={12} />
              <span>{confirmPw.length > 0 && !pwMatchOk ? '两次输入不一致' : '两次输入一致'}</span>
            </span>
          </div>
        )}

        <div className="pt-1">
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
            {saving ? <Loader2 size={13} className="animate-spin" /> : <KeyRound size={13} />}
            <span>验证并修改密码</span>
          </button>
        </div>
      </div>
    </form>
  )
}
