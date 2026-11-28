import { useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  Check,
  Compass,
  Eye,
  EyeOff,
  FolderArchive,
  LayoutGrid,
  Loader2,
  Monitor,
  Moon,
  ShieldCheck,
  Sparkles,
  Sun,
} from 'lucide-react'
import { api, type LoginHintUser, type UserProfile } from '../api/client'
import type { ThemePreference } from '../utils/theme'

interface Props {
  themePreference: ThemePreference
  onSetTheme: (pref: ThemePreference) => void
  onLoggedIn: (user: UserProfile) => void
}

const CAPABILITIES = [
  {
    icon: Compass,
    title: '主对话与项目记忆',
    desc: '长期陪伴对话与结构化项目知识沉淀',
  },
  {
    icon: LayoutGrid,
    title: '模块化个人工作台',
    desc: '今日焦点、定时任务与按需扩展的私人微应用',
  },
  {
    icon: FolderArchive,
    title: '隔离文件仓',
    desc: '独立归档文档、账单凭证与助手产出物',
  },
  {
    icon: Sparkles,
    title: '共享像素小岛',
    desc: '在工作间隙随时登岛休憩与留信互动',
  },
] as const

const THEME_OPTIONS: Array<{ id: ThemePreference; label: string; icon: typeof Sun }> = [
  { id: 'light', label: '浅色', icon: Sun },
  { id: 'system', label: '跟随系统', icon: Monitor },
  { id: 'dark', label: '深色', icon: Moon },
]

function getTimeGreeting(): string {
  const h = new Date().getHours()
  if (h < 6) return '夜深了'
  if (h < 11) return '早安'
  if (h < 14) return '午安'
  if (h < 18) return '下午好'
  return '晚上好'
}

export function LoginView({ themePreference, onSetTheme, onLoggedIn }: Props) {
  const [hints, setHints] = useState<LoginHintUser[]>([])
  const [name, setName] = useState('')
  const [manualIdentity, setManualIdentity] = useState(false)
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [capsLockOn, setCapsLockOn] = useState(false)
  const [error, setError] = useState('')
  const [shakeKey, setShakeKey] = useState(0)
  const [loading, setLoading] = useState(false)

  const passwordRef = useRef<HTMLInputElement>(null)
  const identityRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    api
      .getLoginHints()
      .then((res) => {
        setHints(res.users)
        if (res.users.length > 0) {
          setName(res.users[0].display_name)
        } else {
          setManualIdentity(true)
        }
      })
      .catch(() => setManualIdentity(true))
  }, [])

  function selectHintUser(displayName: string) {
    setName(displayName)
    setManualIdentity(false)
    setError('')
    window.requestAnimationFrame(() => passwordRef.current?.focus())
  }

  function toggleManualIdentity() {
    setManualIdentity((prev) => {
      const next = !prev
      if (next) {
        window.requestAnimationFrame(() => identityRef.current?.focus())
      } else if (hints.length > 0 && !hints.some((u) => u.display_name === name)) {
        setName(hints[0].display_name)
      }
      return next
    })
  }

  function handlePasswordKeyEvent(e: React.KeyboardEvent<HTMLInputElement>) {
    setCapsLockOn(e.getModifierState('CapsLock'))
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim() || !password || loading) return
    setError('')
    setLoading(true)
    try {
      const res = await api.login(name.trim(), password)
      onLoggedIn(res.user)
    } catch (err) {
      setError(err instanceof Error ? err.message : '暗号验证未通过，请重试')
      setShakeKey((k) => k + 1)
      passwordRef.current?.select()
    } finally {
      setLoading(false)
    }
  }

  const showIdentityField = manualIdentity || hints.length === 0
  const greeting = getTimeGreeting()

  return (
    <div
      data-testid="login-page"
      className="min-h-full grid grid-cols-1 lg:grid-cols-[1.12fr_0.88fr]"
      style={{ background: 'var(--bg-page)' }}
    >
      {/* Left Editorial Brand Canvas (Desktop) */}
      <aside
        className="hidden lg:flex flex-col justify-between p-12 xl:p-16 login-brand-canvas relative overflow-hidden"
        style={{ borderRight: '1px solid var(--border-subtle)' }}
      >
        <div className="flex items-center gap-3">
          <img
            src="/icons/icon-192.png"
            alt="Donut"
            className="w-9 h-9 rounded-xl object-cover"
            style={{
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-sm)',
            }}
          />
          <div className="flex items-center gap-2.5">
            <span className="text-[16px] font-semibold tracking-tight">Donut</span>
            <span
              className="px-2 py-0.5 rounded-full text-[11px] font-medium"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-muted)',
              }}
            >
              私密双人空间
            </span>
          </div>
        </div>

        <div className="max-w-md space-y-8 my-auto py-8 animate-msg-in">
          <div className="space-y-3">
            <p className="text-xs font-medium tracking-wider uppercase" style={{ color: 'var(--text-muted)' }}>
              {greeting} · 欢迎回来
            </p>
            <h1 className="text-3xl xl:text-[34px] font-semibold tracking-tight leading-[1.24]">
              安静、独立、长记性的
              <br />
              私人陪伴与工作空间
            </h1>
            <p className="text-[14px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
              每人拥有完全隔离的长期记忆、技能库与文件仓，并在同一片生活岛屿中随时重逢。
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3">
            {CAPABILITIES.map(({ icon: Icon, title, desc }) => (
              <div
                key={title}
                className="flex items-start gap-3.5 p-3.5 rounded-2xl"
                style={{
                  background: 'color-mix(in srgb, var(--bg-surface) 78%, transparent)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <span
                  className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0 mt-0.5"
                  style={{
                    background: 'var(--bg-elevated)',
                    color: 'var(--text-primary)',
                  }}
                >
                  <Icon size={15} />
                </span>
                <div className="min-w-0">
                  <div className="text-[13.5px] font-medium leading-snug">{title}</div>
                  <div className="text-xs mt-0.5 leading-relaxed" style={{ color: 'var(--text-muted)' }}>
                    {desc}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2 text-xs" style={{ color: 'var(--text-muted)' }}>
          <ShieldCheck size={14} className="shrink-0 opacity-80" />
          <span>独立数据隔离 · 仅限受邀成员凭暗号访问</span>
        </div>
      </aside>

      {/* Right Focused Auth Surface */}
      <main className="relative flex flex-col justify-between min-h-full px-5 sm:px-10 py-6 sm:py-8">
        {/* Top bar: Mobile Brand + Theme Segmented Switch */}
        <div className="flex items-center justify-between gap-3">
          <div className="flex lg:hidden items-center gap-2.5">
            <img
              src="/icons/icon-192.png"
              alt="Donut"
              className="w-8 h-8 rounded-xl object-cover"
              style={{ border: '1px solid var(--border-subtle)' }}
            />
            <span className="text-[15px] font-semibold tracking-tight">Donut</span>
          </div>
          <div className="hidden lg:block" />

          <div
            role="radiogroup"
            aria-label="界面主题"
            className="inline-flex items-center p-0.5 rounded-full"
            style={{
              background: 'var(--bg-elevated)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            {THEME_OPTIONS.map(({ id, label, icon: Icon }) => {
              const active = themePreference === id
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={active}
                  title={label}
                  data-testid={`login-theme-${id}`}
                  onClick={() => onSetTheme(id)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full text-xs font-medium transition-all pressable cursor-pointer"
                  style={{
                    background: active ? 'var(--bg-surface)' : 'transparent',
                    color: active ? 'var(--text-primary)' : 'var(--text-muted)',
                    boxShadow: active ? 'var(--shadow-sm)' : 'none',
                  }}
                >
                  <Icon size={13} />
                  <span className="hidden sm:inline">{label}</span>
                </button>
              )
            })}
          </div>
        </div>

        {/* Centered Form Column */}
        <div className="w-full max-w-[380px] mx-auto my-auto py-8 animate-modal-in">
          <div className="mb-7">
            <p className="text-xs font-medium lg:hidden mb-1.5" style={{ color: 'var(--text-muted)' }}>
              {greeting} · 私密双人空间
            </p>
            <h2 className="text-2xl font-semibold tracking-tight">进入你的空间</h2>
            <p className="text-[13.5px] mt-1.5" style={{ color: 'var(--text-muted)' }}>
              选择你的身份并输入暗号以继续
            </p>
          </div>

          {/* Identity Selector Cards */}
          {hints.length > 0 && (
            <div className="mb-5">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  成员身份
                </span>
                <button
                  type="button"
                  onClick={toggleManualIdentity}
                  className="text-[11.5px] cursor-pointer hover:underline"
                  style={{ color: 'var(--text-muted)' }}
                >
                  {manualIdentity ? '收起手动输入' : '手动输入身份'}
                </button>
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                {hints.map((u) => {
                  const selected = !manualIdentity && name === u.display_name
                  return (
                    <button
                      key={u.id}
                      type="button"
                      data-testid={`login-hint-${u.id}`}
                      onClick={() => selectHintUser(u.display_name)}
                      className="relative flex items-center gap-3 p-3 rounded-2xl text-left transition-all pressable cursor-pointer"
                      style={{
                        background: selected ? 'var(--bg-surface)' : 'var(--bg-sidebar)',
                        border: `1.5px solid ${selected ? 'var(--accent)' : 'var(--border-subtle)'}`,
                        boxShadow: selected ? 'var(--shadow-card)' : 'none',
                      }}
                    >
                      <span
                        className="w-9 h-9 rounded-full flex items-center justify-center text-lg shrink-0"
                        style={{
                          background: 'var(--bg-elevated)',
                          border: '1px solid var(--border-subtle)',
                        }}
                      >
                        {u.avatar_emoji}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-[14px] font-semibold truncate">{u.display_name}</span>
                        <span className="block text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                          {selected ? '已选择' : '点击切换'}
                        </span>
                      </span>
                      {selected && (
                        <span
                          className="absolute top-2 right-2 w-4 h-4 rounded-full flex items-center justify-center"
                          style={{
                            background: 'var(--accent)',
                            color: 'var(--accent-contrast)',
                          }}
                        >
                          <Check size={10} strokeWidth={2.75} />
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {showIdentityField && (
              <div className="animate-msg-in">
                <label
                  htmlFor="login-identity"
                  className="block text-xs font-medium mb-1.5"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  身份名称
                </label>
                <input
                  ref={identityRef}
                  id="login-identity"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="输入成员称呼"
                  autoComplete="username"
                  className="w-full px-3.5 py-2.5 rounded-xl text-sm outline-none portal-field"
                />
              </div>
            )}

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label
                  htmlFor="login-password"
                  className="text-xs font-medium"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  登录暗号
                </label>
                {capsLockOn && (
                  <span className="text-[11px]" style={{ color: 'var(--danger)' }}>
                    大写锁定已开启
                  </span>
                )}
              </div>
              <div className="relative flex items-center rounded-xl portal-field">
                <input
                  ref={passwordRef}
                  id="login-password"
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value)
                    if (error) setError('')
                  }}
                  onKeyUp={handlePasswordKeyEvent}
                  onKeyDown={handlePasswordKeyEvent}
                  placeholder={name ? `为 ${name} 输入暗号` : '输入登录暗号'}
                  autoComplete="current-password"
                  autoFocus
                  className="w-full pl-3.5 pr-10 py-2.5 bg-transparent text-sm outline-none"
                  style={{ color: 'var(--text-primary)' }}
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? '隐藏暗号' : '显示暗号'}
                  title={showPassword ? '隐藏暗号' : '显示暗号'}
                  className="absolute right-2 p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
                  style={{ color: 'var(--text-muted)' }}
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </div>

            {error && (
              <div
                key={shakeKey}
                role="alert"
                className="flex items-center gap-2 px-3.5 py-2.5 rounded-xl text-xs font-medium animate-shake"
                style={{
                  background: 'color-mix(in srgb, var(--danger) 9%, var(--bg-surface))',
                  border: '1px solid color-mix(in srgb, var(--danger) 28%, transparent)',
                  color: 'var(--danger)',
                }}
              >
                <AlertCircle size={14} className="shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              data-testid="login-submit-btn"
              disabled={loading || !name.trim() || !password}
              className="w-full py-2.5 px-4 rounded-xl text-sm font-medium inline-flex items-center justify-center gap-2 transition-opacity disabled:opacity-40 pressable cursor-pointer mt-1"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
                boxShadow: 'var(--shadow-sm)',
              }}
            >
              {loading ? (
                <>
                  <Loader2 size={15} className="animate-spin" />
                  <span>正在验证…</span>
                </>
              ) : (
                <>
                  <span>进入空间</span>
                  <ArrowRight size={15} />
                </>
              )}
            </button>
          </form>
        </div>

        {/* Footer */}
        <footer className="flex items-center justify-center lg:justify-between text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
          <span className="lg:hidden inline-flex items-center gap-1.5">
            <ShieldCheck size={12} />
            <span>独立数据隔离 · 私密访问</span>
          </span>
          <span className="hidden lg:inline">Donut Personal Workspace</span>
          <span className="hidden lg:inline">Private Portal</span>
        </footer>
      </main>
    </div>
  )
}
