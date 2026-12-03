import { useState } from 'react'
import {
  Ban,
  Bell,
  Check,
  CheckCircle2,
  Copy,
  KeyRound,
  LogOut,
  Shield,
  Trash2,
} from 'lucide-react'
import { api, type AdminUserItem } from '../../api/client'

interface Props {
  user: AdminUserItem
  currentAdminId: string
  onChanged: () => void
  onDeleted: () => void
  onToast?: (msg: string) => void
}

export function WillUserSecurityCard({
  user,
  currentAdminId,
  onChanged,
  onDeleted,
  onToast,
}: Props) {
  const isSelf = user.id === currentAdminId
  const [busy, setBusy] = useState<string | null>(null)
  const [reason, setReason] = useState(user.disabled_reason || '')
  const [tempPw, setTempPw] = useState<string | null>(null)
  const [copiedPw, setCopiedPw] = useState(false)
  const [noticeTitle, setNoticeTitle] = useState('')
  const [noticeBody, setNoticeBody] = useState('')
  const [showDelete, setShowDelete] = useState(false)
  const [confirmName, setConfirmName] = useState('')

  async function toggleStatus() {
    if (busy || isSelf) return
    const nextStatus = user.status === 'disabled' ? 'active' : 'disabled'
    setBusy('status')
    try {
      await api.updateAdminUser(user.id, {
        status: nextStatus,
        disabled_reason: nextStatus === 'disabled' ? reason.trim() : '',
      })
      onToast?.(nextStatus === 'disabled' ? `已停用 ${user.display_name} 并强制下线` : `已恢复 ${user.display_name} 的账号`)
      onChanged()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '更新状态失败')
    } finally {
      setBusy(null)
    }
  }

  async function toggleRole() {
    if (busy || isSelf) return
    const nextRole = user.role === 'admin' ? 'user' : 'admin'
    setBusy('role')
    try {
      await api.updateAdminUser(user.id, { role: nextRole })
      onToast?.(nextRole === 'admin' ? `已将 ${user.display_name} 设为管理员` : `已取消 ${user.display_name} 的管理员权限`)
      onChanged()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '修改角色失败')
    } finally {
      setBusy(null)
    }
  }

  async function handleForceLogout() {
    if (busy) return
    setBusy('logout')
    try {
      await api.forceLogoutAdminUser(user.id)
      onToast?.(`已强制撤销 ${user.display_name} 的全部登录会话`)
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '强制下线失败')
    } finally {
      setBusy(null)
    }
  }

  async function handleResetPassword() {
    if (busy) return
    setBusy('reset')
    try {
      const res = await api.resetAdminUserPassword(user.id)
      setTempPw(res.temp_password)
      onToast?.(`已为 ${user.display_name} 生成临时密码并撤销旧会话`)
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '重置密码失败')
    } finally {
      setBusy(null)
    }
  }

  async function copyPassword() {
    if (!tempPw) return
    try {
      await navigator.clipboard.writeText(tempPw)
      setCopiedPw(true)
      window.setTimeout(() => setCopiedPw(false), 1800)
    } catch {
      onToast?.('请手动复制临时密码')
    }
  }

  async function handleSendNotice(e: React.FormEvent) {
    e.preventDefault()
    if (busy || !noticeTitle.trim()) return
    setBusy('notify')
    try {
      await api.notifyAdminUser(user.id, {
        title: noticeTitle.trim(),
        body: noticeBody.trim(),
        level: 'info',
      })
      setNoticeTitle('')
      setNoticeBody('')
      onToast?.(`已向 ${user.display_name} 发送站内提醒`)
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '发送提醒失败')
    } finally {
      setBusy(null)
    }
  }

  async function handleDelete() {
    if (busy || confirmName.trim() !== user.display_name) return
    setBusy('delete')
    try {
      await api.deleteAdminUser(user.id, confirmName.trim())
      onToast?.(`已删除账号 ${user.display_name}`)
      onDeleted()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '删除账号失败')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="space-y-4">
      {/* Targeted Notification */}
      <form
        onSubmit={handleSendNotice}
        className="rounded-xl p-3.5 space-y-2.5"
        style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
      >
        <div className="flex items-center gap-1.5 text-[12.5px] font-semibold">
          <Bell size={14} style={{ color: 'var(--accent)' }} />
          定向站内提醒
        </div>
        <input
          value={noticeTitle}
          onChange={(e) => setNoticeTitle(e.target.value)}
          maxLength={80}
          placeholder="提醒标题（例如：已为你提升今日额度）"
          className="w-full px-2.5 py-1.5 rounded-lg text-[12.5px] outline-none"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
        />
        <div className="flex gap-2">
          <input
            value={noticeBody}
            onChange={(e) => setNoticeBody(e.target.value)}
            maxLength={320}
            placeholder="补充说明（可选）"
            className="flex-1 min-w-0 px-2.5 py-1.5 rounded-lg text-[12.5px] outline-none"
            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
          />
          <button
            type="submit"
            disabled={!noticeTitle.trim() || busy !== null}
            className="px-3 py-1.5 rounded-lg text-[12px] font-medium shrink-0 cursor-pointer disabled:opacity-45"
            style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
          >
            发送
          </button>
        </div>
      </form>

      {/* Account Controls */}
      <div
        className="rounded-xl p-3.5 space-y-3"
        style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
      >
        <div className="flex items-center gap-1.5 text-[12.5px] font-semibold">
          <Shield size={14} style={{ color: 'var(--text-secondary)' }} />
          安全与账号管控
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy !== null}
            onClick={handleForceLogout}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-medium cursor-pointer disabled:opacity-45"
            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
          >
            <LogOut size={13} />
            强制全端下线
          </button>
          <button
            type="button"
            disabled={busy !== null}
            onClick={handleResetPassword}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-medium cursor-pointer disabled:opacity-45"
            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
          >
            <KeyRound size={13} />
            生成临时密码
          </button>
          {!isSelf && (
            <button
              type="button"
              disabled={busy !== null}
              onClick={toggleRole}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-medium cursor-pointer disabled:opacity-45"
              style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
            >
              <Shield size={13} />
              {user.role === 'admin' ? '取消管理员' : '设为管理员'}
            </button>
          )}
        </div>

        {tempPw && (
          <div
            className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg text-[12px]"
            style={{ background: 'var(--notion-amber-bg)', color: 'var(--notion-amber-text)' }}
          >
            <span className="truncate font-mono">临时密码：{tempPw}</span>
            <button
              type="button"
              onClick={copyPassword}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded font-medium shrink-0 cursor-pointer"
              style={{ background: 'var(--bg-surface)', color: 'var(--text-primary)' }}
            >
              {copiedPw ? <Check size={12} /> : <Copy size={12} />}
              {copiedPw ? '已复制' : '复制'}
            </button>
          </div>
        )}

        {!isSelf && (
          <div className="pt-2 space-y-2" style={{ borderTop: '1px solid var(--border-subtle)' }}>
            {user.status !== 'disabled' && (
              <input
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                maxLength={160}
                placeholder="停用原因（可选，停用时将展示给用户）"
                className="w-full px-2.5 py-1.5 rounded-lg text-[12px] outline-none"
                style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
              />
            )}
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                disabled={busy !== null}
                onClick={toggleStatus}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-medium cursor-pointer disabled:opacity-45"
                style={{
                  background: user.status === 'disabled' ? 'var(--notion-emerald-bg)' : 'var(--notion-rose-bg)',
                  color: user.status === 'disabled' ? 'var(--notion-emerald-text)' : 'var(--notion-rose-text)',
                }}
              >
                {user.status === 'disabled' ? <CheckCircle2 size={13} /> : <Ban size={13} />}
                {user.status === 'disabled' ? '恢复账号正常使用' : '停用该账号'}
              </button>

              {user.role !== 'admin' && (
                <button
                  type="button"
                  onClick={() => setShowDelete((v) => !v)}
                  className="inline-flex items-center gap-1 text-[12px] cursor-pointer hover:underline"
                  style={{ color: 'var(--danger)' }}
                >
                  <Trash2 size={12} />
                  删除测试账号
                </button>
              )}
            </div>

            {showDelete && user.role !== 'admin' && (
              <div className="pt-2 space-y-2">
                <p className="text-[11.5px]" style={{ color: 'var(--danger)' }}>
                  删除不可撤销，请输入对方昵称「{user.display_name}」确认：
                </p>
                <div className="flex gap-2">
                  <input
                    value={confirmName}
                    onChange={(e) => setConfirmName(e.target.value)}
                    placeholder={user.display_name}
                    className="flex-1 min-w-0 px-2.5 py-1.5 rounded-lg text-[12px] outline-none"
                    style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
                  />
                  <button
                    type="button"
                    disabled={confirmName.trim() !== user.display_name || busy !== null}
                    onClick={handleDelete}
                    className="px-3 py-1.5 rounded-lg text-[12px] font-medium cursor-pointer disabled:opacity-40"
                    style={{ background: 'var(--danger)', color: '#fff' }}
                  >
                    确认删除
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
