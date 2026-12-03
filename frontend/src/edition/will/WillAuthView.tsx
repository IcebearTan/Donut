import { useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Lock,
  Mail,
  Monitor,
  Moon,
  Send,
  ShieldCheck,
  Sun,
  User,
} from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import { SlidingTabs } from '../../components/ui/SlidingTabs'
import { useEmailCodeCountdown } from '../../hooks/useEmailCodeCountdown'
import type { ThemePreference } from '../../utils/theme'

interface Props {
  themePreference: ThemePreference
  onSetTheme: (pref: ThemePreference) => void
  onLoggedIn: (user: UserProfile) => void
}

const THEME_OPTIONS: Array<{ id: ThemePreference; label: string; icon: typeof Sun }> = [
  { id: 'light', label: '浅色', icon: Sun },
  { id: 'system', label: '系统', icon: Monitor },
  { id: 'dark', label: '深色', icon: Moon },
]

export function WillAuthView({ themePreference, onSetTheme, onLoggedIn }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [emailCode, setEmailCode] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [capsLockOn, setCapsLockOn] = useState(false)
  const [sendingCode, setSendingCode] = useState(false)
  const [codeHint, setCodeHint] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const passwordRef = useRef<HTMLInputElement>(null)
  const { countdown, startCountdown } = useEmailCodeCountdown()

  const trimmedEmail = email.trim().toLowerCase()
  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)
  const canSendCode = Boolean(mode === 'register' && emailValid && !sendingCode && countdown === 0)

  const canSubmit =
    !loading &&
    emailValid &&
    Boolean(password) &&
    (mode === 'login' ||
      (emailCode.trim().length === 6 &&
        Boolean(name.trim()) &&
        Boolean(confirmPassword) &&
        Boolean(inviteCode.trim())))

  async function handleSendCode() {
    if (!canSendCode) return
    setSendingCode(true)
    setError('')
    setCodeHint('')
    try {
      const res = await api.sendEmailCode('register', trimmedEmail)
      startCountdown(res.cooldown_seconds || 60)
      setCodeHint(`验证码已发送至 ${res.email}，10 分钟内有效`)
    } catch (err) {
      setError(err instanceof Error ? err.message : '发送验证码失败')
    } finally {
      setSendingCode(false)
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!canSubmit) return
    if (mode === 'register') {
      if (password.length < 8) {
        setError('密码长度至少需要 8 位')
        return
      }
      if (password !== confirmPassword) {
        setError('两次输入的密码不一致')
        return
      }
    }
    setError('')
    setLoading(true)
    try {
      const res =
        mode === 'register'
          ? await api.register(
              name.trim(),
              password,
              inviteCode.trim(),
              trimmedEmail,
              emailCode.trim(),
            )
          : await api.login(trimmedEmail, password)
      onLoggedIn(res.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : '验证未通过，请检查邮箱和密码')
      passwordRef.current?.select()
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      data-testid="login-page"
      className="will-auth-backdrop min-h-[100dvh] flex flex-col justify-between px-5 sm:px-8"
      style={{
        paddingTop: 'max(18px, env(safe-area-inset-top))',
        paddingBottom: 'max(22px, env(safe-area-inset-bottom))',
      }}
    >
      <header className="w-full max-w-[960px] mx-auto flex items-center justify-between">
        <div className="flex items-center gap-2.5 select-none">
          <img src="/brand/symbol.svg" alt="Will" className="w-7 h-7" />
          <span
            className="text-[15px] font-semibold tracking-tight"
            style={{ color: 'var(--text-primary)' }}
          >
            Will
          </span>
        </div>

        <SlidingTabs
          role="radiogroup"
          ariaLabel="界面主题"
          rounded="full"
          size="xs"
          bordered
          value={themePreference}
          onChange={onSetTheme}
          items={THEME_OPTIONS.map((opt) => {
            const Icon = opt.icon
            return { id: opt.id, label: opt.label, icon: <Icon size={12} /> }
          })}
        />
      </header>

      <main className="w-full max-w-[400px] mx-auto my-8 sm:my-10">
        <div className="flex flex-col items-center text-center mb-7">
          <div
            className="w-14 h-14 rounded-[18px] flex items-center justify-center mb-4"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              boxShadow: '0 8px 24px -12px rgba(24, 38, 30, 0.16)',
            }}
          >
            <img src="/brand/symbol.svg" alt="Will" className="w-9 h-9" />
          </div>
          <h1
            className="text-[22px] sm:text-2xl font-semibold tracking-tight"
            style={{ color: 'var(--text-primary)' }}
          >
            {mode === 'login' ? '欢迎回到 Will' : '开通你的 Will 空间'}
          </h1>
          <p className="mt-1.5 text-[13px]" style={{ color: 'var(--text-muted)' }}>
            {mode === 'login'
              ? '使用已注册邮箱登录个人工作台'
              : '验证邮箱并凭邀请码创建独立个人空间'}
          </p>
        </div>

        <div
          className="rounded-[24px] p-6 sm:p-7 space-y-5"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            boxShadow: '0 16px 40px -24px rgba(24, 38, 30, 0.18)',
          }}
        >
          <SlidingTabs<'login' | 'register'>
            layout="grid"
            rounded="2xl"
            size="sm"
            buttonClassName="py-2"
            value={mode}
            onChange={(next) => {
              setMode(next)
              setError('')
              setCodeHint('')
            }}
            items={[
              { id: 'login', label: '邮箱登录' },
              { id: 'register', label: '邀请码注册' },
            ]}
          />

          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div className="space-y-1.5">
              <label
                htmlFor="will-auth-email"
                className="block text-xs font-medium"
                style={{ color: 'var(--text-secondary)' }}
              >
                邮箱
              </label>
              <div className="relative">
                <Mail
                  size={15}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                  style={{ color: 'var(--text-muted)' }}
                />
                <input
                  id="will-auth-email"
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value)
                    if (error) setError('')
                  }}
                  placeholder="如 name@mail2.sysu.edu.cn"
                  className="portal-field w-full h-11 pl-10 pr-3.5 rounded-2xl text-sm outline-none"
                  required
                />
              </div>
            </div>

            {mode === 'register' && (
              <>
                <div className="space-y-1.5">
                  <label
                    htmlFor="will-auth-email-code"
                    className="block text-xs font-medium"
                    style={{ color: 'var(--text-secondary)' }}
                  >
                    邮箱验证码
                  </label>
                  <div className="flex items-center gap-2">
                    <input
                      id="will-auth-email-code"
                      type="text"
                      inputMode="numeric"
                      maxLength={6}
                      value={emailCode}
                      onChange={(e) => {
                        setEmailCode(e.target.value.replace(/\D/g, '').slice(0, 6))
                        if (error) setError('')
                      }}
                      placeholder="输入 6 位验证码"
                      autoComplete="one-time-code"
                      className="portal-field flex-1 min-w-0 h-11 px-3.5 rounded-2xl text-sm outline-none tabular-nums tracking-wider"
                      required
                    />
                    <button
                      type="button"
                      disabled={!canSendCode}
                      onClick={() => void handleSendCode()}
                      className="h-11 px-3.5 rounded-2xl text-xs font-medium inline-flex items-center justify-center gap-1.5 pressable cursor-pointer shrink-0 disabled:opacity-45"
                      style={{
                        background: 'var(--bg-elevated)',
                        color: 'var(--text-primary)',
                        border: '1px solid var(--border-subtle)',
                      }}
                    >
                      {sendingCode ? <Loader2 size={13} className="animate-spin" /> : <Send size={12} />}
                      <span className="tabular-nums">
                        {countdown > 0 ? `${countdown}s` : '获取验证码'}
                      </span>
                    </button>
                  </div>
                  {codeHint && !error && (
                    <p className="text-[11px] flex items-center gap-1" style={{ color: 'var(--success)' }}>
                      <ShieldCheck size={12} />
                      <span>{codeHint}</span>
                    </p>
                  )}
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="will-auth-nickname"
                    className="block text-xs font-medium"
                    style={{ color: 'var(--text-secondary)' }}
                  >
                    昵称（仅用于展示）
                  </label>
                  <div className="relative">
                    <User
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                      style={{ color: 'var(--text-muted)' }}
                    />
                    <input
                      id="will-auth-nickname"
                      type="text"
                      autoComplete="nickname"
                      maxLength={24}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="设置你的展示昵称，如：小王"
                      className="portal-field w-full h-11 pl-10 pr-3.5 rounded-2xl text-sm outline-none"
                      required
                    />
                  </div>
                </div>
              </>
            )}

            <div className="space-y-1.5">
              <label
                htmlFor="will-auth-password"
                className="block text-xs font-medium"
                style={{ color: 'var(--text-secondary)' }}
              >
                密码
              </label>
              <div className="relative">
                <Lock
                  size={15}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                  style={{ color: 'var(--text-muted)' }}
                />
                <input
                  id="will-auth-password"
                  ref={passwordRef}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onKeyUp={(e) => setCapsLockOn(e.getModifierState('CapsLock'))}
                  placeholder={mode === 'register' ? '设置至少 8 位密码' : '输入登录密码'}
                  className="portal-field w-full h-11 pl-10 pr-10 rounded-2xl text-sm outline-none"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 p-1 cursor-pointer"
                  style={{ color: 'var(--text-muted)' }}
                  aria-label="切换密码可见性"
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
              {capsLockOn && (
                <p className="text-[11px]" style={{ color: 'var(--accent-warm, #d97706)' }}>
                  大写锁定已开启
                </p>
              )}
            </div>

            {mode === 'register' && (
              <>
                <div className="space-y-1.5">
                  <label
                    htmlFor="will-auth-confirm-password"
                    className="block text-xs font-medium"
                    style={{ color: 'var(--text-secondary)' }}
                  >
                    确认密码
                  </label>
                  <div className="relative">
                    <Lock
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                      style={{ color: 'var(--text-muted)' }}
                    />
                    <input
                      id="will-auth-confirm-password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      placeholder="再次输入密码以确认"
                      className="portal-field w-full h-11 pl-10 pr-3.5 rounded-2xl text-sm outline-none"
                      required
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label
                    htmlFor="will-auth-invite"
                    className="block text-xs font-medium"
                    style={{ color: 'var(--text-secondary)' }}
                  >
                    内测邀请码
                  </label>
                  <div className="relative">
                    <KeyRound
                      size={15}
                      className="absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                      style={{ color: 'var(--text-muted)' }}
                    />
                    <input
                      id="will-auth-invite"
                      type="text"
                      value={inviteCode}
                      onChange={(e) => setInviteCode(e.target.value)}
                      placeholder="输入校园内测邀请码"
                      className="portal-field w-full h-11 pl-10 pr-3.5 rounded-2xl text-sm outline-none"
                      required
                    />
                  </div>
                </div>
              </>
            )}

            {error && (
              <div
                className="flex items-start gap-2 rounded-2xl px-3.5 py-2.5 text-xs"
                style={{
                  background: 'color-mix(in srgb, var(--danger) 10%, transparent)',
                  color: 'var(--danger)',
                }}
              >
                <AlertCircle size={14} className="shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={!canSubmit}
              data-testid="login-submit-btn"
              className="w-full h-11 rounded-2xl text-sm font-medium inline-flex items-center justify-center gap-2 pressable cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed mt-1"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
              }}
            >
              {loading ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <>
                  <span>{mode === 'login' ? '进入 Will' : '验证并创建空间'}</span>
                  <ArrowRight size={15} />
                </>
              )}
            </button>
          </form>
        </div>
      </main>

      <footer className="w-full max-w-[960px] mx-auto flex flex-col items-center gap-2 text-center">
        <a
          href="https://ameii-will.top"
          target="_blank"
          rel="noreferrer"
          className="text-xs font-medium hover:underline transition-opacity opacity-85 hover:opacity-100"
          style={{ color: 'var(--accent)' }}
        >
          还没有邀请码？前往 Will 官网申请内测或下载客户端 →
        </a>
        <div
          className="flex items-center justify-center gap-1.5 text-[11px]"
          style={{ color: 'var(--text-muted)' }}
        >
          <ShieldCheck size={12} style={{ color: 'var(--accent)' }} />
          <span>校内私有部署 · 账号数据独立隔离</span>
        </div>
      </footer>
    </div>
  )
}
