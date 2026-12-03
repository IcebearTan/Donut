import { useState } from 'react'
import { Check, Eye, EyeOff, KeyRound, Loader2, LogOut, RotateCcw, Save } from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import { InlineErrorBanner, SectionHeader, SettingsCard } from './SettingsPrimitives'

const USER_EMOJIS = ['🐻', '🐰', '🐱', '🐶', '🦊', '🐼', '🐨', '🦄', '🌙', '☀️', '🍀', '⭐']

interface Props {
  user: UserProfile
  onUserUpdated: (user: UserProfile) => void
  onToast?: (msg: string) => void
  onLogout: () => void
}

function PasswordInput({
  id,
  value,
  placeholder,
  autoComplete,
  onChange,
}: {
  id: string
  value: string
  placeholder: string
  autoComplete: string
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
        autoComplete={autoComplete}
        className="w-full pl-3.5 pr-10 py-2 bg-transparent text-sm outline-none"
        style={{ color: 'var(--text-primary)' }}
      />
      <button
        type="button"
        onClick={() => setVisible((v) => !v)}
        aria-label={visible ? '隐藏暗号' : '显示暗号'}
        className="absolute right-2 p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
        style={{ color: 'var(--text-muted)' }}
      >
        {visible ? <EyeOff size={14} /> : <Eye size={14} />}
      </button>
    </div>
  )
}

export function AccountSecuritySection({ user, onUserUpdated, onToast, onLogout }: Props) {
  const [displayName, setDisplayName] = useState(user.display_name)
  const [avatarEmoji, setAvatarEmoji] = useState(user.avatar_emoji || '🐻')
  const [savingProfile, setSavingProfile] = useState(false)
  const [profileErr, setProfileErr] = useState('')

  const [curPw, setCurPw] = useState('')
  const [newPw, setNewPw] = useState('')
  const [confirmPw, setConfirmPw] = useState('')
  const [savingPw, setSavingPw] = useState(false)
  const [pwErr, setPwErr] = useState('')

  const profileDirty =
    displayName.trim() !== user.display_name || avatarEmoji !== (user.avatar_emoji || '🐻')

  const pwLengthOk = newPw.length >= 8
  const pwMatchOk = confirmPw.length > 0 && newPw === confirmPw
  const canSubmitPw = Boolean(curPw && pwLengthOk && pwMatchOk && !savingPw)

  function resetProfile() {
    setDisplayName(user.display_name)
    setAvatarEmoji(user.avatar_emoji || '🐻')
    setProfileErr('')
  }

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault()
    if (!displayName.trim() || !profileDirty || savingProfile) return
    setSavingProfile(true)
    setProfileErr('')
    try {
      const res = await api.updateProfile({
        display_name: displayName.trim(),
        avatar_emoji: avatarEmoji,
      })
      onUserUpdated(res.user)
      setDisplayName(res.user.display_name)
      setAvatarEmoji(res.user.avatar_emoji || avatarEmoji)
      onToast?.('个人资料已更新')
    } catch (e2) {
      setProfileErr(e2 instanceof Error ? e2.message : '保存资料失败')
    } finally {
      setSavingProfile(false)
    }
  }

  async function handleSavePassword(e: React.FormEvent) {
    e.preventDefault()
    if (!curPw || !newPw) return
    if (newPw.length < 8) {
      setPwErr('新暗号至少需要 8 位')
      return
    }
    if (newPw !== confirmPw) {
      setPwErr('两次输入的新暗号不一致')
      return
    }
    setSavingPw(true)
    setPwErr('')
    try {
      await api.changePassword(curPw, newPw)
      setCurPw('')
      setNewPw('')
      setConfirmPw('')
      onToast?.('登录暗号已更新')
    } catch (e2) {
      setPwErr(e2 instanceof Error ? e2.message : '修改暗号失败')
    } finally {
      setSavingPw(false)
    }
  }

  return (
    <div className="space-y-5 animate-msg-in">
      <div className="hidden lg:block">
        <SectionHeader
          title="账号与安全"
          description="管理你的登录身份卡片、个人头像与访问暗号"
        />
      </div>

      {/* Profile Identity Card */}
      <form onSubmit={handleSaveProfile}>
        <SettingsCard
          title="个人资料"
          description="修改你在登录成员卡片与侧边栏底部显示的称呼和头像"
        >
          <InlineErrorBanner message={profileErr} />

          <div>
            <label className="block text-xs font-medium mb-2" style={{ color: 'var(--text-secondary)' }}>
              我的头像
            </label>
            <div className="flex flex-wrap gap-2">
              {USER_EMOJIS.map((em) => {
                const selected = avatarEmoji === em
                return (
                  <button
                    key={em}
                    type="button"
                    onClick={() => setAvatarEmoji(em)}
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

          <div className="max-w-md">
            <label
              htmlFor="account-display-name"
              className="block text-xs font-medium mb-1.5"
              style={{ color: 'var(--text-secondary)' }}
            >
              我的称呼
            </label>
            <input
              id="account-display-name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              maxLength={24}
              placeholder="输入你的称呼"
              className="w-full px-3.5 py-2 rounded-xl text-sm outline-none portal-field"
            />
          </div>

          <div
            className="pt-3.5 flex items-center justify-between gap-3 flex-wrap"
            style={{ borderTop: '1px solid var(--border-subtle)' }}
          >
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              {profileDirty ? '头像或称呼已修改，保存后同步更新' : '当前资料已是最新状态'}
            </span>
            <div className="flex items-center gap-2 ml-auto">
              {profileDirty && (
                <button
                  type="button"
                  disabled={savingProfile}
                  onClick={resetProfile}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium sidebar-row pressable cursor-pointer"
                  style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                >
                  <RotateCcw size={13} />
                  <span>还原</span>
                </button>
              )}
              <button
                type="submit"
                disabled={!profileDirty || !displayName.trim() || savingProfile}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-40"
                style={{
                  background: 'var(--accent)',
                  color: 'var(--accent-contrast)',
                }}
              >
                {savingProfile ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
                <span>保存资料</span>
              </button>
            </div>
          </div>
        </SettingsCard>
      </form>

      {/* Password Security Card */}
      <form onSubmit={handleSavePassword}>
        <SettingsCard
          title="修改登录暗号"
          description="用于保护你的独立工作区、私人对话记录与隔离文件仓"
        >
          <InlineErrorBanner message={pwErr} />

          <div className="space-y-3 max-w-md">
            <div>
              <label htmlFor="cur-pw" className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
                当前暗号
              </label>
              <PasswordInput
                id="cur-pw"
                value={curPw}
                placeholder="输入当前登录暗号"
                autoComplete="current-password"
                onChange={(v) => {
                  setCurPw(v)
                  if (pwErr) setPwErr('')
                }}
              />
            </div>

            <div>
              <label htmlFor="new-pw" className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
                新暗号
              </label>
              <PasswordInput
                id="new-pw"
                value={newPw}
                placeholder="输入新暗号（至少 8 位）"
                autoComplete="new-password"
                onChange={(v) => {
                  setNewPw(v)
                  if (pwErr) setPwErr('')
                }}
              />
            </div>

            <div>
              <label htmlFor="confirm-pw" className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
                确认新暗号
              </label>
              <PasswordInput
                id="confirm-pw"
                value={confirmPw}
                placeholder="再次输入新暗号以确认"
                autoComplete="new-password"
                onChange={(v) => {
                  setConfirmPw(v)
                  if (pwErr) setPwErr('')
                }}
              />
            </div>

            {/* Live validation hints */}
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
                disabled={!canSubmitPw}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-40"
                style={{
                  background: canSubmitPw ? 'var(--accent)' : 'var(--bg-elevated)',
                  color: canSubmitPw ? 'var(--accent-contrast)' : 'var(--text-primary)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                {savingPw ? <Loader2 size={13} className="animate-spin" /> : <KeyRound size={13} />}
                <span>更新暗号</span>
              </button>
            </div>
          </div>
        </SettingsCard>
      </form>

      {/* Sign Out Zone */}
      <SettingsCard tone="danger">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="text-sm font-semibold">退出当前账号</div>
            <p className="text-xs mt-1" style={{ color: 'var(--text-muted)' }}>
              仅清除当前设备的登录态，不会删除云端对话、记忆或文件仓内容
            </p>
          </div>
          <button
            type="button"
            onClick={onLogout}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer shrink-0 self-start sm:self-auto"
            style={{
              background: 'color-mix(in srgb, var(--danger) 10%, var(--bg-surface))',
              border: '1px solid color-mix(in srgb, var(--danger) 30%, transparent)',
              color: 'var(--danger)',
            }}
          >
            <LogOut size={13} />
            <span>退出登录</span>
          </button>
        </div>
      </SettingsCard>
    </div>
  )
}
