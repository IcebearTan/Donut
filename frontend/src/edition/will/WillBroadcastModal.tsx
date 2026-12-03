import { useEffect, useState } from 'react'
import { Megaphone, Send, X } from 'lucide-react'
import { api } from '../../api/client'
import { BACK_PRIORITY, useBackHandler } from '../../utils/nativeBridge'

interface Props {
  open: boolean
  activeCount: number
  onClose: () => void
  onToast?: (msg: string) => void
}

const LEVELS: Array<{ id: 'info' | 'success' | 'warning'; label: string }> = [
  { id: 'info', label: '常规公告' },
  { id: 'success', label: '版本更新' },
  { id: 'warning', label: '维护提醒' },
]

export function WillBroadcastModal({ open, activeCount, onClose, onToast }: Props) {
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [level, setLevel] = useState<'info' | 'success' | 'warning'>('info')
  const [includeAdmins, setIncludeAdmins] = useState(true)
  const [sending, setSending] = useState(false)

  useBackHandler(open, () => {
    onClose()
    return true
  }, BACK_PRIORITY.MODAL)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!title.trim() || sending) return
    setSending(true)
    try {
      const res = await api.broadcastAdminNotice({
        title: title.trim(),
        body: body.trim(),
        level,
        include_admins: includeAdmins,
      })
      onToast?.(`已向 ${res.recipients_count} 位活跃用户发送站内公告`)
      setTitle('')
      setBody('')
      onClose()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '发送公告失败')
    } finally {
      setSending(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'rgba(15, 23, 20, 0.45)', backdropFilter: 'blur(4px)' }}
      onClick={onClose}
    >
      <div
        className="w-full max-w-md rounded-2xl p-5 space-y-4 animate-msg-in"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-card)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <div
              className="w-8 h-8 rounded-xl flex items-center justify-center"
              style={{ background: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)' }}
            >
              <Megaphone size={16} />
            </div>
            <div>
              <h3 className="text-[15px] font-semibold">发送全员站内公告</h3>
              <p className="text-[12px]" style={{ color: 'var(--text-muted)' }}>
                将推送给所有正常状态用户（当前约 {activeCount} 人）
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:opacity-80 cursor-pointer"
            style={{ color: 'var(--text-muted)' }}
            aria-label="关闭"
          >
            <X size={16} />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div className="flex gap-1.5">
            {LEVELS.map((item) => {
              const active = level === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setLevel(item.id)}
                  className="flex-1 py-1.5 px-2.5 rounded-lg text-[12px] font-medium cursor-pointer transition-colors"
                  style={{
                    background: active ? 'var(--accent)' : 'var(--bg-elevated)',
                    color: active ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                  }}
                >
                  {item.label}
                </button>
              )
            })}
          </div>

          <div className="space-y-1">
            <label className="text-[12px] font-medium" style={{ color: 'var(--text-secondary)' }}>
              公告标题
            </label>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={80}
              required
              placeholder="例如：Will v1.3.2 升级通知"
              className="w-full px-3 py-2 rounded-xl text-[13px] outline-none"
              style={{
                background: 'var(--bg-elevated)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            />
          </div>

          <div className="space-y-1">
            <label className="text-[12px] font-medium" style={{ color: 'var(--text-secondary)' }}>
              详细说明（可选）
            </label>
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              maxLength={360}
              rows={3}
              placeholder="简短说明更新亮点或维护时间…"
              className="w-full px-3 py-2 rounded-xl text-[13px] outline-none resize-none"
              style={{
                background: 'var(--bg-elevated)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            />
          </div>

          <label className="flex items-center gap-2 text-[12px] cursor-pointer select-none" style={{ color: 'var(--text-secondary)' }}>
            <input
              type="checkbox"
              checked={includeAdmins}
              onChange={(e) => setIncludeAdmins(e.target.checked)}
            />
            同时向管理员账号推送预览
          </label>

          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 rounded-xl text-[13px] font-medium cursor-pointer"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
            >
              取消
            </button>
            <button
              type="submit"
              disabled={!title.trim() || sending}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13px] font-medium cursor-pointer disabled:opacity-50"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              <Send size={14} />
              {sending ? '发送中…' : '立即推送'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
