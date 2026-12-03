import { useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Monitor,
  Moon,
  Sun,
  UserPlus,
} from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import type { ThemePreference } from '../../utils/theme'
import { WillLogoStage } from './WillLogoStage'

interface Props {
  themePreference: ThemePreference
  onSetTheme: (pref: ThemePreference) => void
  onLoggedIn: (user: UserProfile) => void
}

const THEME_OPTIONS: Array<{ id: ThemePreference; label: string; icon: typeof Sun }> = [
  { id: 'light', label: '浅色', icon: Sun },
  { id: 'system', label: '跟随系统', icon: Monitor },
  { id: 'dark', label: '深色', icon: Moon },
]

export function WillAuthView({ themePreference, onSetTheme, onLoggedIn }: Props) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [inviteCode, setInviteCode] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [capsLockOn, setCapsLockOn] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const passwordRef = useRef<HTMLInputElement>(null)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim() || !password || loading) return
    if (mode === 'register' && password.length < 8) {
      setError('密码长度至少需要 8 位')
      return
    }
    setError('')
    setLoading(true)
    try {
      const res =
        mode === 'register'
          ? await api.register(name.trim(), password, inviteCode.trim())
          : await api.login(name.trim(), password)
      onLoggedIn(res.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : '验证未通过，请重试')
      passwordRef.current?.select()
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      data-testid="login-page"
      className="min-h-full grid grid-cols-1 lg:grid-cols-[1.12fr_0.88fr]"
      style={{ background: 'var(--bg-page)' }}
    >
      <div className="hidden lg:flex">
        <WillLogoStage />
      </div>

      <main className="flex flex-col justify-between p-6 sm:p-10 lg:p-12">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5 lg:hidden">
            <img src="/brand/symbol.svg" alt="Will" className="w-7 h-7" />
            <span className="text-[15px] font-semibold tracking-tight">Will</span>
          </div>
          <div className="hidden lg:block" />
          <div
            className="inline-flex items-center p-1 rounded-full"
            style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
          >
            {THEME_OPTIONS.map((opt) => {
              const Icon = opt.icon
              const active = themePreference === opt.id
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => onSetTheme(opt.id)}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium cursor-pointer transition-colors"
                  style={{
                    background: active ? 'var(--bg-surface)' : 'transparent',
                    color: active ? 'var(--text-primary)' : 'var(--text-muted)',
                    boxShadow: active ? 'var(--shadow-sm)' : 'none',
                  }}
                >
                  <Icon size={12} />
                  <span>{opt.label}</span>
                </button>
              )
            })}
          </div>
        </div>

        <div className="w-full max-w-[390px] mx-auto my-8 space-y-6">
          <div className="lg:hidden py-2">
            <WillLogoStage hideChrome />
          </div>

          <div className="space-y-1.5">
            <h1 className="text-2xl font-semibold tracking-tight" style={{ color: 'var(--text-primary)' }}>
              {mode === 'login' ? '回到你的 Will 空间' : '开通个人 Will 空间'}
            </h1>
            <p className="text-sm" style={{ color: 'var(--text-muted)' }}>
              {mode === 'login'
                ? '独立隔离的个人学习对话、项目驾驶舱与知识文件仓'
                : '输入内测邀请码，自动创建你的独立 AI 助手与沙箱空间'}
            </p>
          </div>

          <div
            className="grid grid-cols-2 p-1 rounded-2xl text-xs font-medium"
            style={{ background: 'var(--bg-elevated)' }}
          >
            <button
              type="button"
              onClick={() => {
                setMode('login')
                setError('')
              }}
              className="py-2 rounded-xl cursor-pointer transition-all"
              style={{
                background: mode === 'login' ? 'var(--bg-surface)' : 'transparent',
                color: mode === 'login' ? 'var(--text-primary)' : 'var(--text-muted)',
                boxShadow: mode === 'login' ? 'var(--shadow-sm)' : 'none',
              }}
            >
              账号登录
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register')
                setError('')
              }}
              className="py-2 rounded-xl cursor-pointer transition-all inline-flex items-center justify-center gap-1.5"
              style={{
                background: mode === 'register' ? 'var(--bg-surface)' : 'transparent',
                color: mode === 'register' ? 'var(--text-primary)' : 'var(--text-muted)',
                boxShadow: mode === 'register' ? 'var(--shadow-sm)' : 'none',
              }}
            >
              <UserPlus size={13} />
              <span>邀请码注册</span>
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                用户名 / 称呼
              </label>
              <input
                type="text"
                autoComplete="username"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={mode === 'register' ? '如：张三 或 zhangsan' : '输入你的用户名'}
                className="portal-field w-full px-3.5 py-2.5 rounded-2xl text-sm outline-none"
                required
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                密码
              </label>
              <div className="relative">
                <input
                  ref={passwordRef}
                  type={showPassword ? 'text' : 'password'}
                  autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  onKeyUp={(e) => setCapsLockOn(e.getModifierState('CapsLock'))}
                  placeholder={mode === 'register' ? '至少 8 位密码' : '输入登录密码'}
                  className="portal-field w-full px-3.5 py-2.5 pr-10 rounded-2xl text-sm outline-none"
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
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  内测邀请码
                </label>
                <div className="relative">
                  <KeyRound
                    size={14}
                    className="absolute left-3.5 top-1/2 -translate-y-1/2"
                    style={{ color: 'var(--text-muted)' }}
                  />
                  <input
                    type="text"
                    value={inviteCode}
                    onChange={(e) => setInviteCode(e.target.value)}
                    placeholder="向学院试点负责人获取"
                    className="portal-field w-full pl-9 pr-3.5 py-2.5 rounded-2xl text-sm outline-none"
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
              disabled={loading || !name.trim() || !password}
              className="w-full py-2.5 px-4 rounded-2xl text-sm font-medium inline-flex items-center justify-center gap-2 pressable cursor-pointer disabled:opacity-50"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              {loading ? <Loader2 size={16} className="animate-spin" /> : null}
              <span>{mode === 'register' ? '创建我的空间' : '进入空间'}</span>
              {!loading && <ArrowRight size={15} />}
            </button>
          </form>
        </div>

        <p className="text-center text-[11px]" style={{ color: 'var(--text-muted)' }}>
          校内私有部署 · 数据按账号严格物理隔离
        </p>
      </main>
    </div>
  )
}
