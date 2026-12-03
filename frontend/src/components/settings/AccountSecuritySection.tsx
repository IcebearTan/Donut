import { useRef, useState } from 'react'
import {
  Camera,
  Check,
  Copy,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  LogOut,
  RotateCcw,
  Save,
} from 'lucide-react'
import { api, type UserProfile } from '../../api/client'
import { IS_WILL } from '../../edition'
import { UserAvatar } from '../BrandAssistantAvatar'
import { InlineErrorBanner, SettingsCard } from './SettingsPrimitives'
import { WillEmailSecurityForm } from './WillEmailSecurityForm'
import { WillPasswordSecurityForm } from './WillPasswordSecurityForm'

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
        aria-label={visible ? '隐藏密码' : '显示密码'}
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
  const [uploadingAvatar, setUploadingAvatar] = useState(false)
  const [savingProfile, setSavingProfile] = useState(false)
  const [profileErr, setProfileErr] = useState('')
  const [copiedUid, setCopiedUid] = useState(false)
  const avatarInputRef = useRef<HTMLInputElement>(null)

  const [curPw, setCurPw] = useState('')
  const [newPw, setNewPw] = useState('')
  const [confirmPw, setConfirmPw] = useState('')
  const [savingPw, setSavingPw] = useState(false)
  const [pwErr, setPwErr] = useState('')

  const secretLabel = IS_WILL ? '密码' : '暗号'
  const profileDirty = displayName.trim() !== user.display_name
  const pwLengthOk = newPw.length >= 8
  const pwMatchOk = confirmPw.length > 0 && newPw === confirmPw
  const canSubmitPw = Boolean(curPw && pwLengthOk && pwMatchOk && !savingPw)

  async function handleCopyUid() {
    try {
      await navigator.clipboard.writeText(user.id)
      setCopiedUid(true)
      onToast?.('已复制用户 UID')
      window.setTimeout(() => setCopiedUid(false), 1800)
    } catch {
      onToast?.('复制失败，请长按手动复制')
    }
  }

  async function handleUploadAvatar(file: File | undefined) {
    if (!file || uploadingAvatar) return
    setUploadingAvatar(true)
    setProfileErr('')
    try {
      const res = await api.uploadAvatar(file, 'user')
      onUserUpdated(res.user)
      onToast?.('个人头像已更新')
    } catch (e2) {
      setProfileErr(e2 instanceof Error ? e2.message : '上传头像失败')
    } finally {
      setUploadingAvatar(false)
      if (avatarInputRef.current) avatarInputRef.current.value = ''
    }
  }

  async function handleResetAvatar() {
    if (!user.avatar_url || uploadingAvatar) return
    setUploadingAvatar(true)
    setProfileErr('')
    try {
      const res = await api.resetAvatar('user')
      onUserUpdated(res.user)
      onToast?.('已恢复默认头像')
    } catch (e2) {
      setProfileErr(e2 instanceof Error ? e2.message : '恢复头像失败')
    } finally {
      setUploadingAvatar(false)
    }
  }

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault()
    if (!displayName.trim() || !profileDirty || savingProfile) return
    setSavingProfile(true)
    setProfileErr('')
    try {
      const res = await api.updateProfile({ display_name: displayName.trim() })
      onUserUpdated(res.user)
      setDisplayName(res.user.display_name)
      onToast?.('昵称已更新')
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
      setPwErr(`新${secretLabel}至少需要 8 位`)
      return
    }
    if (newPw !== confirmPw) {
      setPwErr(`两次输入的新${secretLabel}不一致`)
      return
    }
    setSavingPw(true)
    setPwErr('')
    try {
      await api.changePassword({ current_password: curPw, new_password: newPw })
      setCurPw('')
      setNewPw('')
      setConfirmPw('')
      onToast?.(`登录${secretLabel}已更新`)
    } catch (e2) {
      setPwErr(e2 instanceof Error ? e2.message : `修改${secretLabel}失败`)
    } finally {
      setSavingPw(false)
    }
  }

  return (
    <div className="space-y-5 animate-msg-in" data-testid="account-security-section">
      <input
        ref={avatarInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp,image/gif"
        className="hidden"
        onChange={(e) => void handleUploadAvatar(e.target.files?.[0])}
      />

      {/* Card 1: Redesigned Profile Card (Formal Avatar Upload + Read-Only UID + Nickname) */}
      <form onSubmit={handleSaveProfile}>
        <SettingsCard title="个人资料">
          <InlineErrorBanner message={profileErr} />

          {/* Centered Avatar Uploader */}
          <div className="flex flex-col items-center py-1 gap-2">
            <button
              type="button"
              data-testid="user-avatar-upload-btn"
              disabled={uploadingAvatar}
              onClick={() => avatarInputRef.current?.click()}
              className="relative group rounded-full pressable cursor-pointer disabled:opacity-60"
              aria-label="更换头像"
            >
              <UserAvatar
                user={user}
                sizeClass="w-20 h-20"
                textClass="text-4xl"
                style={{
                  background: 'var(--bg-elevated)',
                  border: '1px solid var(--border-subtle)',
                  boxShadow: 'var(--shadow-sm)',
                }}
              />
              <span
                className="absolute -bottom-0.5 -right-0.5 w-7 h-7 rounded-full flex items-center justify-center"
                style={{
                  background: 'var(--accent)',
                  color: 'var(--accent-contrast)',
                  border: '2px solid var(--bg-surface)',
                }}
              >
                {uploadingAvatar ? (
                  <Loader2 size={13} className="animate-spin" />
                ) : (
                  <Camera size={13} />
                )}
              </span>
            </button>

            <div className="flex items-center gap-3 text-xs">
              <button
                type="button"
                disabled={uploadingAvatar}
                onClick={() => avatarInputRef.current?.click()}
                className="font-medium hover:underline cursor-pointer"
                style={{ color: 'var(--text-secondary)' }}
              >
                {uploadingAvatar ? '正在上传…' : '上传头像'}
              </button>
              {user.avatar_url && (
                <button
                  type="button"
                  disabled={uploadingAvatar}
                  onClick={() => void handleResetAvatar()}
                  className="hover:underline cursor-pointer"
                  style={{ color: 'var(--text-muted)' }}
                >
                  恢复默认
                </button>
              )}
            </div>
          </div>

          {/* Read-only UID + Editable Nickname */}
          <div className="space-y-3.5 max-w-md">
            <div>
              <label className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
                用户 UID
              </label>
              <div
                className="flex items-center justify-between gap-2 px-3.5 py-2 rounded-xl"
                style={{
                  background: 'var(--bg-elevated)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <span
                  data-testid="account-uid-value"
                  className="text-[13.5px] font-mono truncate select-all"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  {user.id}
                </span>
                <button
                  type="button"
                  onClick={() => void handleCopyUid()}
                  aria-label="复制 UID"
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] sidebar-row pressable cursor-pointer shrink-0"
                  style={{ color: copiedUid ? 'var(--success)' : 'var(--text-muted)' }}
                >
                  {copiedUid ? <Check size={12} /> : <Copy size={12} />}
                  <span>{copiedUid ? '已复制' : '复制'}</span>
                </button>
              </div>
            </div>

            <div>
              <label
                htmlFor="account-display-name"
                className="block text-xs font-medium mb-1.5"
                style={{ color: 'var(--text-secondary)' }}
              >
                昵称
              </label>
              <input
                id="account-display-name"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                maxLength={24}
                placeholder="输入你的昵称"
                className="w-full px-3.5 py-2 rounded-xl text-sm outline-none portal-field"
              />
            </div>
          </div>

          {profileDirty && (
            <div
              className="pt-3.5 flex items-center justify-end gap-2"
              style={{ borderTop: '1px solid var(--border-subtle)' }}
            >
              <button
                type="button"
                disabled={savingProfile}
                onClick={() => {
                  setDisplayName(user.display_name)
                  setProfileErr('')
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium sidebar-row pressable cursor-pointer"
                style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
              >
                <RotateCcw size={13} />
                <span>还原</span>
              </button>
              <button
                type="submit"
                disabled={!displayName.trim() || savingProfile}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-40"
                style={{
                  background: 'var(--accent)',
                  color: 'var(--accent-contrast)',
                }}
              >
                {savingProfile ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} />}
                <span>保存昵称</span>
              </button>
            </div>
          )}
        </SettingsCard>
      </form>

      {/* Card 2: Account Security Management (Will: Email-code verified; Donut: Passphrase only) */}
      <SettingsCard title="管理账户安全信息">
        {IS_WILL ? (
          <>
            <WillEmailSecurityForm user={user} onUserUpdated={onUserUpdated} onToast={onToast} />
            <WillPasswordSecurityForm user={user} onToast={onToast} />
          </>
        ) : (
        <form onSubmit={handleSavePassword} className="space-y-3">
          <InlineErrorBanner message={pwErr} />

          <div className="space-y-3 max-w-md">
            <div>
              <label htmlFor="cur-pw" className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
                当前{secretLabel}
              </label>
              <PasswordInput
                id="cur-pw"
                value={curPw}
                placeholder={`输入当前登录${secretLabel}`}
                autoComplete="current-password"
                onChange={(v) => {
                  setCurPw(v)
                  if (pwErr) setPwErr('')
                }}
              />
            </div>

            <div>
              <label htmlFor="new-pw" className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
                新{secretLabel}
              </label>
              <PasswordInput
                id="new-pw"
                value={newPw}
                placeholder={`输入新${secretLabel}（至少 8 位）`}
                autoComplete="new-password"
                onChange={(v) => {
                  setNewPw(v)
                  if (pwErr) setPwErr('')
                }}
              />
            </div>

            <div>
              <label htmlFor="confirm-pw" className="block text-xs font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
                确认新{secretLabel}
              </label>
              <PasswordInput
                id="confirm-pw"
                value={confirmPw}
                placeholder={`再次输入新${secretLabel}以确认`}
                autoComplete="new-password"
                onChange={(v) => {
                  setConfirmPw(v)
                  if (pwErr) setPwErr('')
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
                disabled={!canSubmitPw}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-40"
                style={{
                  background: canSubmitPw ? 'var(--accent)' : 'var(--bg-elevated)',
                  color: canSubmitPw ? 'var(--accent-contrast)' : 'var(--text-primary)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                {savingPw ? <Loader2 size={13} className="animate-spin" /> : <KeyRound size={13} />}
                <span>更新{secretLabel}</span>
              </button>
            </div>
          </div>
        </form>
        )}
      </SettingsCard>

      {/* Card 3: Sign Out Zone (untouched) */}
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
