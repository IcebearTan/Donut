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
  ShieldCheck,
  Sun,
  User,
} from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import { SlidingTabs } from '../../components/ui/SlidingTabs'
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
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [capsLockOn, setCapsLockOn] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const passwordRef = useRef<HTMLInputElement>(null)

  const canSubmit =
    !loading &&
    Boolean(name.trim()) &&
    Boolean(password) &&
    (mode === 'login' || (Boolean(email.trim()) && Boolean(inviteCode.trim())))

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!canSubmit) return
    if (mode === 'register' && password.length < 8) {
      setError('密码长度至少需要 8 位')
      return
    }
    setError('')
    setLoading(true)
    try {
      const res =
        mode === 'register'
          ? await api.register(name.trim(), password, inviteCode.trim(), email.trim())
          : await api.login(name.trim(), password)
      onLoggedIn(res.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : '验证未通过，请检查账号和密码')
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
              ? '输入用户名或已绑定邮箱登录个人工作台'
              : '凭内测邀请码创建独立隔离的个人空间'}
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
            }}
            items={[
              { id: 'login', label: '账号登录' },
              { id: 'register', label: '邀请码注册' },
            ]}
          />

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label
                htmlFor="will-auth-identity"
                className="block text-xs font-medium"
                style={{ color: 'var(--text-secondary)' }}
              >
                {mode === 'register' ? '用户名 / 昵称' : '用户名或邮箱'}
              </label>
              <div className="relative">
                <User
                  size={15}
                  className="absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none"
                  style={{ color: 'var(--text-muted)' }}
                />
                <input
                  id="will-auth-identity"
                  type="text"
                  autoComplete="username"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={mode === 'register' ? '如：张三 或 zhangsan' : '输入用户名或已绑定邮箱'}
                  className="portal-field w-full h-11 pl-10 pr-3.5 rounded-2xl text-sm outline-none"
                  required
                />
              </div>
            </div>

            {mode === 'register' && (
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
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="用于登录与找回，如 name@mail2.sysu.edu.cn"
                    className="portal-field w-full h-11 pl-10 pr-3.5 rounded-2xl text-sm outline-none"
                    required
                  />
                </div>
              </div>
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
                <p className="text-[11px]" style={{ color: 'var(--notion-amber-text)' }}>
                  检测到 CapsLock 大写锁定已开启
                </p>
              )}
            </div>

            {mode === 'register' && (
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
                    placeholder="向试点负责人获取邀请码"
                    className="portal-field w-full h-11 pl-10 pr-3.5 rounded-2xl text-sm outline-none"
                    required
                  />
                </div>
              </div>
            )}

            {error && (
              <div
                className="flex items-start gap-2 px-3.5 py-2.5 rounded-2xl text-xs"
                style={{ background: 'var(--notion-rose-bg)', color: 'var(--danger)' }}
              >
                <AlertCircle size={14} className="shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={!canSubmit}
              className="w-full h-11 px-4 rounded-2xl text-sm font-medium inline-flex items-center justify-center gap-2 pressable cursor-pointer disabled:opacity-50"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              {loading ? <Loader2 size={16} className="animate-spin" /> : null}
              <span>{mode === 'register' ? '创建空间' : '登录'}</span>
              {!loading && <ArrowRight size={15} />}
            </button>
          </form>
        </div>
      </main>

      <footer className="flex flex-col items-center gap-2 text-center">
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
          <ShieldCheck size={12} />
          <span>校内私有部署 · 账号数据独立隔离</span>
        </div>
      </footer>
    </div>
  )
}
