import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  FolderArchive,
  Gauge,
  MessageSquare,
  Save,
  Sparkles,
  StickyNote,
  X,
} from 'lucide-react'
import { api, type AdminUserDetailResponse, type AdminUserItem } from '../../api/client'
import { BACK_PRIORITY, useBackHandler } from '../../utils/nativeBridge'
import { WillUserSecurityCard } from './WillUserSecurityCard'
import { formatBytes, formatDateTime, formatRelativeTime, formatTokens } from './willAdminFormat'

interface Props {
  userId: string | null
  currentAdminId: string
  globalTurnsLimit: number
  globalTokensLimit: number
  onClose: () => void
  onUpdated: () => void
  onToast?: (msg: string) => void
}

type QuotaMode = 'global' | 'custom' | 'unlimited'

function inferQuotaMode(u: AdminUserItem): QuotaMode {
  if (u.daily_turns_limit === -1 && u.daily_tokens_limit === -1) return 'unlimited'
  if (u.daily_turns_limit !== null || u.daily_tokens_limit !== null) return 'custom'
  return 'global'
}

export function WillUserDetailDrawer({
  userId,
  currentAdminId,
  globalTurnsLimit,
  globalTokensLimit,
  onClose,
  onUpdated,
  onToast,
}: Props) {
  const [detail, setDetail] = useState<AdminUserDetailResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [quotaMode, setQuotaMode] = useState<QuotaMode>('global')
  const [turnsDraft, setTurnsDraft] = useState('')
  const [tokensDraft, setTokensDraft] = useState('')
  const [noteDraft, setNoteDraft] = useState('')
  const [savingMeta, setSavingMeta] = useState(false)

  useBackHandler(Boolean(userId), () => {
    onClose()
    return true
  }, BACK_PRIORITY.MODAL)

  const loadDetail = useCallback(async (uid: string) => {
    setLoading(true)
    try {
      const res = await api.getAdminUserDetail(uid)
      setDetail(res)
      const u = res.user
      setQuotaMode(inferQuotaMode(u))
      setTurnsDraft(u.daily_turns_limit && u.daily_turns_limit > 0 ? String(u.daily_turns_limit) : String(globalTurnsLimit))
      setTokensDraft(u.daily_tokens_limit && u.daily_tokens_limit > 0 ? String(u.daily_tokens_limit) : String(globalTokensLimit))
      setNoteDraft(u.admin_note || '')
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '加载用户详情失败')
      onClose()
    } finally {
      setLoading(false)
    }
  }, [globalTokensLimit, globalTurnsLimit, onClose, onToast])

  useEffect(() => {
    if (!userId) {
      setDetail(null)
      return
    }
    void loadDetail(userId)
  }, [userId, loadDetail])

  useEffect(() => {
    if (!userId) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [userId, onClose])

  if (!userId) return null

  const u = detail?.user
  const maxDayTokens = Math.max(1, ...(detail?.daily_series.map((d) => d.tokens) ?? [1]))

  async function saveQuotaAndNote() {
    if (!u || savingMeta) return
    setSavingMeta(true)
    try {
      let daily_turns_limit: number | null = null
      let daily_tokens_limit: number | null = null
      if (quotaMode === 'unlimited') {
        daily_turns_limit = -1
        daily_tokens_limit = -1
      } else if (quotaMode === 'custom') {
        const t = Math.max(1, parseInt(turnsDraft, 10) || globalTurnsLimit)
        const tok = Math.max(1000, parseInt(tokensDraft, 10) || globalTokensLimit)
        daily_turns_limit = t
        daily_tokens_limit = tok
      }
      await api.updateAdminUser(u.id, {
        daily_turns_limit,
        daily_tokens_limit,
        admin_note: noteDraft.trim(),
      })
      onToast?.('已保存配额与备注设置')
      await loadDetail(u.id)
      onUpdated()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '保存失败')
    } finally {
      setSavingMeta(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      style={{ background: 'rgba(15, 23, 20, 0.42)', backdropFilter: 'blur(3px)' }}
      onClick={onClose}
    >
      <aside
        className="w-full max-w-lg h-full flex flex-col overflow-hidden animate-msg-in"
        style={{
          background: 'var(--bg-surface)',
          borderLeft: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-card)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div
          className="flex items-center justify-between gap-3 px-5 py-4 shrink-0"
          style={{ borderBottom: '1px solid var(--border-subtle)' }}
        >
          <div className="min-w-0">
            <h3 className="text-[15.5px] font-semibold truncate">
              {u ? u.display_name : '加载用户详情…'}
            </h3>
            {u && (
              <p className="text-[12px] truncate" style={{ color: 'var(--text-muted)' }}>
                UID {u.id} · {u.email || '未绑定邮箱'}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg cursor-pointer"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
            aria-label="关闭详情"
          >
            <X size={16} />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
          {loading || !u || !detail ? (
            <div className="py-16 text-center text-[13px]" style={{ color: 'var(--text-muted)' }}>
              正在读取用户数据…
            </div>
          ) : (
            <>
              {/* Metadata Snapshot */}
              <div className="grid grid-cols-3 gap-2.5">
                <div className="rounded-xl p-3" style={{ background: 'var(--bg-elevated)' }}>
                  <div className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    <MessageSquare size={12} /> 会话 / 消息
                  </div>
                  <div className="text-[14px] font-semibold mt-1">
                    {u.sessions_count} / {detail.messages_count}
                  </div>
                </div>
                <div className="rounded-xl p-3" style={{ background: 'var(--bg-elevated)' }}>
                  <div className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    <FolderArchive size={12} /> 文件仓元数据
                  </div>
                  <div className="text-[14px] font-semibold mt-1">
                    {detail.vault_files_count} 个 · {formatBytes(detail.vault_bytes)}
                  </div>
                </div>
                <div className="rounded-xl p-3" style={{ background: 'var(--bg-elevated)' }}>
                  <div className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    <Activity size={12} /> 最近活跃
                  </div>
                  <div className="text-[14px] font-semibold mt-1">
                    {formatRelativeTime(u.last_active_at)}
                  </div>
                </div>
              </div>

              <div className="text-[11.5px] flex flex-wrap gap-x-4 gap-y-1" style={{ color: 'var(--text-muted)' }}>
                <span>注册时间：{formatDateTime(u.created_at)}</span>
                <span>项目数：{u.projects_count}</span>
                {u.beta_affiliation && <span>来源院系：{u.beta_affiliation}</span>}
              </div>

              {/* 7-day usage mini bar chart */}
              <div
                className="rounded-xl p-3.5 space-y-2.5"
                style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
              >
                <div className="flex items-center justify-between text-[12px]">
                  <span className="font-semibold flex items-center gap-1.5">
                    <Sparkles size={13} style={{ color: 'var(--accent)' }} />
                    近 7 日消耗趋势
                  </span>
                  <span style={{ color: 'var(--text-muted)' }}>
                    累计 {u.week_turns} 轮 · {formatTokens(u.week_tokens)} tokens
                  </span>
                </div>
                <div className="grid grid-cols-7 gap-2 items-end h-24 pt-2">
                  {detail.daily_series.map((pt) => {
                    const pct = pt.tokens > 0 ? Math.max(10, Math.round((pt.tokens / maxDayTokens) * 100)) : 4
                    return (
                      <div key={pt.date} className="flex flex-col items-center gap-1 h-full justify-end">
                        <div className="text-[10px]" style={{ color: 'var(--text-muted)' }}>
                          {pt.turns > 0 ? `${pt.turns}` : ''}
                        </div>
                        <div
                          title={`${pt.date}: ${pt.turns} 轮 / ${pt.tokens.toLocaleString()} tokens`}
                          className="w-full rounded-t-md transition-all"
                          style={{
                            height: `${pct}%`,
                            background: pt.tokens > 0 ? 'var(--accent)' : 'var(--border-subtle)',
                            opacity: pt.tokens > 0 ? 0.85 : 0.45,
                          }}
                        />
                        <div className="text-[10px]" style={{ color: 'var(--text-muted)' }}>
                          {pt.date.slice(5)}
                        </div>
                      </div>
                    )
                  })}
                </div>
              </div>

              {/* Per-user Quota & Admin Note */}
              <div
                className="rounded-xl p-3.5 space-y-3"
                style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
              >
                <div className="flex items-center justify-between">
                  <span className="text-[12.5px] font-semibold flex items-center gap-1.5">
                    <Gauge size={14} style={{ color: 'var(--accent)' }} />
                    每日配额策略
                  </span>
                  <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    {u.role === 'admin' ? '管理员默认不限' : `全局默认 ${globalTurnsLimit} 轮 / ${formatTokens(globalTokensLimit)}`}
                  </span>
                </div>

                {u.role !== 'admin' && (
                  <>
                    <div className="grid grid-cols-3 gap-1.5">
                      {(
                        [
                          { id: 'global', label: '跟随全局' },
                          { id: 'custom', label: '自定义上限' },
                          { id: 'unlimited', label: 'VIP 无限' },
                        ] as const
                      ).map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          onClick={() => setQuotaMode(opt.id)}
                          className="py-1.5 rounded-lg text-[12px] font-medium cursor-pointer"
                          style={{
                            background: quotaMode === opt.id ? 'var(--accent)' : 'var(--bg-surface)',
                            color: quotaMode === opt.id ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                          }}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>

                    {quotaMode === 'custom' && (
                      <div className="grid grid-cols-2 gap-2.5">
                        <label className="space-y-1 text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>
                          每日轮次上限
                          <input
                            type="number"
                            min={1}
                            max={100000}
                            value={turnsDraft}
                            onChange={(e) => setTurnsDraft(e.target.value)}
                            className="w-full px-2.5 py-1.5 rounded-lg text-[12.5px] outline-none"
                            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
                          />
                        </label>
                        <label className="space-y-1 text-[11.5px]" style={{ color: 'var(--text-secondary)' }}>
                          每日 Tokens 上限
                          <input
                            type="number"
                            min={1000}
                            max={100000000}
                            step={10000}
                            value={tokensDraft}
                            onChange={(e) => setTokensDraft(e.target.value)}
                            className="w-full px-2.5 py-1.5 rounded-lg text-[12.5px] outline-none"
                            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
                          />
                        </label>
                      </div>
                    )}
                  </>
                )}

                <div className="space-y-1">
                  <label className="text-[12px] font-medium flex items-center gap-1" style={{ color: 'var(--text-secondary)' }}>
                    <StickyNote size={12} /> 管理员备注（仅管理员可见）
                  </label>
                  <input
                    value={noteDraft}
                    onChange={(e) => setNoteDraft(e.target.value)}
                    maxLength={240}
                    placeholder="例如：生科院博士 / 种子反馈积极 / 投资人体验号"
                    className="w-full px-2.5 py-1.5 rounded-lg text-[12.5px] outline-none"
                    style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
                  />
                </div>

                <button
                  type="button"
                  disabled={savingMeta}
                  onClick={saveQuotaAndNote}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-[12.5px] font-medium cursor-pointer disabled:opacity-50"
                  style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
                >
                  <Save size={13} />
                  {savingMeta ? '保存中…' : '保存配额与备注'}
                </button>
              </div>

              <WillUserSecurityCard
                key={u.id + ':' + u.status + ':' + u.role}
                user={u}
                currentAdminId={currentAdminId}
                onChanged={() => {
                  void loadDetail(u.id)
                  onUpdated()
                }}
                onDeleted={() => {
                  onClose()
                  onUpdated()
                }}
                onToast={onToast}
              />
            </>
          )}
        </div>
      </aside>
    </div>
  )
}
