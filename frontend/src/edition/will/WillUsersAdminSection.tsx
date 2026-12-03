import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ChevronRight,
  Cpu,
  Megaphone,
  RefreshCw,
  Search,
  Shield,
  Users,
} from 'lucide-react'
import { api, type AdminUserItem, type AdminUsersListResponse } from '../../api/client'
import { SlidingTabs } from '../../components/ui/SlidingTabs'
import { WillBroadcastModal } from './WillBroadcastModal'
import { WillUserDetailDrawer } from './WillUserDetailDrawer'
import { formatRelativeTime, formatTokens } from './willAdminFormat'

interface Props {
  currentAdminId: string
  onToast?: (msg: string) => void
}

type UserFilter = 'all' | 'today_active' | 'quota_warn' | 'disabled' | 'admin'
type SortKey = 'today_tokens' | 'week_tokens' | 'last_active' | 'created_at'

function quotaPercent(u: AdminUserItem): number {
  if (u.quota_state === 'unlimited') return 0
  const turnPct = u.effective_turns_limit > 0 ? (u.today_turns / u.effective_turns_limit) * 100 : 0
  const tokPct = u.effective_tokens_limit > 0 ? (u.today_tokens / u.effective_tokens_limit) * 100 : 0
  return Math.min(100, Math.round(Math.max(turnPct, tokPct)))
}

export function WillUsersAdminSection({ currentAdminId, onToast }: Props) {
  const [filter, setFilter] = useState<UserFilter>('all')
  const [sort, setSort] = useState<SortKey>('today_tokens')
  const [query, setQuery] = useState('')
  const [data, setData] = useState<AdminUsersListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [broadcastOpen, setBroadcastOpen] = useState(false)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.listAdminUsers({ status: filter, q: query.trim() || undefined, sort })
      setData(res)
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '加载用户列表失败')
    } finally {
      setLoading(false)
    }
  }, [filter, query, sort, onToast])

  useEffect(() => {
    const t = window.setTimeout(() => void load(), query ? 200 : 0)
    return () => window.clearTimeout(t)
  }, [load, query])

  const s = data?.summary

  return (
    <div className="space-y-5 animate-msg-in" data-testid="will-users-admin">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-[17px] font-semibold tracking-tight">用户管理与算力概览</h2>
          <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            实时查看注册用户活跃度、每日配额、自定义额度、账号启停与全员站内公告（不读取私人对话与文件内容）
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setBroadcastOpen(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-[12.5px] font-medium cursor-pointer"
            style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
          >
            <Megaphone size={14} />
            全员公告
          </button>
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-[12.5px] font-medium cursor-pointer"
            style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)', color: 'var(--text-secondary)' }}
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            刷新
          </button>
        </div>
      </div>

      {/* 4 KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="rounded-2xl p-3.5" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}>
          <div className="flex items-center justify-between text-[12px]" style={{ color: 'var(--text-muted)' }}>
            <span>总注册用户</span>
            <Users size={14} style={{ color: 'var(--notion-emerald-text)' }} />
          </div>
          <div className="text-[22px] font-semibold mt-1">{s ? s.total_users : '—'}</div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            近 7 日新增 +{s?.new_7d_count ?? 0} · 管理员 {s?.admin_count ?? 0}
          </div>
        </div>

        <div className="rounded-2xl p-3.5" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}>
          <div className="flex items-center justify-between text-[12px]" style={{ color: 'var(--text-muted)' }}>
            <span>活跃用户 (DAU / WAU)</span>
            <Activity size={14} style={{ color: 'var(--notion-blue-text)' }} />
          </div>
          <div className="text-[22px] font-semibold mt-1">
            {s ? `${s.dau} / ${s.wau}` : '—'}
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            今日活跃 / 近 7 日活跃
          </div>
        </div>

        <div className="rounded-2xl p-3.5" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}>
          <div className="flex items-center justify-between text-[12px]" style={{ color: 'var(--text-muted)' }}>
            <span>今日全站消耗</span>
            <Cpu size={14} style={{ color: 'var(--notion-purple-text)' }} />
          </div>
          <div className="text-[22px] font-semibold mt-1">
            {s ? formatTokens(s.today_tokens) : '—'}
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            共 {s?.today_turns ?? 0} 轮对话
          </div>
        </div>

        <div className="rounded-2xl p-3.5" style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}>
          <div className="flex items-center justify-between text-[12px]" style={{ color: 'var(--text-muted)' }}>
            <span>配额告警 / 已停用</span>
            <AlertTriangle size={14} style={{ color: 'var(--notion-amber-text)' }} />
          </div>
          <div className="text-[22px] font-semibold mt-1">
            {s ? `${s.quota_warn_count} / ${s.disabled_count}` : '—'}
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            全局默认 {s ? `${s.global_turns_limit} 轮 / ${formatTokens(s.global_tokens_limit)}` : '—'}
          </div>
        </div>
      </div>

      {/* Filter & Search Bar */}
      <div className="flex flex-wrap items-center gap-2.5">
        <SlidingTabs<UserFilter>
          value={filter}
          onChange={setFilter}
          items={[
            { id: 'all', label: `全部${s ? ` (${s.total_users})` : ''}` },
            { id: 'today_active', label: `今日活跃${s ? ` (${s.dau})` : ''}` },
            { id: 'quota_warn', label: `高消耗${s ? ` (${s.quota_warn_count})` : ''}` },
            { id: 'disabled', label: `已停用${s ? ` (${s.disabled_count})` : ''}` },
            { id: 'admin', label: '管理员' },
          ]}
        />

        <div className="flex-1 min-w-[200px] relative">
          <Search
            size={14}
            className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
            style={{ color: 'var(--text-muted)' }}
          />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索昵称、UID、邮箱、院系或备注…"
            className="w-full pl-8 pr-3 py-1.5 rounded-xl text-[12.5px] outline-none"
            style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-primary)' }}
          />
        </div>

        <select
          value={sort}
          onChange={(e) => setSort(e.target.value as SortKey)}
          className="px-2.5 py-1.5 rounded-xl text-[12.5px] outline-none cursor-pointer"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', color: 'var(--text-secondary)' }}
          aria-label="排序方式"
        >
          <option value="today_tokens">按今日消耗</option>
          <option value="week_tokens">按近 7 日消耗</option>
          <option value="last_active">按最近活跃</option>
          <option value="created_at">按注册时间</option>
        </select>
      </div>

      {/* Users List */}
      <div
        className="rounded-2xl overflow-hidden"
        style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
      >
        {loading && !data ? (
          <div className="py-12 text-center text-[13px]" style={{ color: 'var(--text-muted)' }}>
            正在加载用户列表…
          </div>
        ) : !data?.users.length ? (
          <div className="py-12 text-center text-[13px]" style={{ color: 'var(--text-muted)' }}>
            暂无符合条件的用户
          </div>
        ) : (
          <div className="divide-y" style={{ borderColor: 'var(--border-subtle)' }}>
            {data.users.map((u) => {
              const pct = quotaPercent(u)
              const barColor =
                u.quota_state === 'exceeded'
                  ? 'var(--danger)'
                  : u.quota_state === 'warn'
                    ? 'var(--notion-amber-text)'
                    : 'var(--accent)'
              return (
                <button
                  key={u.id}
                  type="button"
                  onClick={() => setSelectedId(u.id)}
                  className="w-full text-left px-4 py-3.5 flex flex-col sm:flex-row sm:items-center gap-3 hover:opacity-95 transition-colors cursor-pointer"
                  style={{
                    background: 'transparent',
                    opacity: u.status === 'disabled' ? 0.68 : 1,
                  }}
                >
                  <div className="flex items-center gap-3 min-w-0 flex-1">
                    <div
                      className="w-9 h-9 rounded-full shrink-0 flex items-center justify-center text-[16px] overflow-hidden"
                      style={{ background: 'var(--bg-elevated)', border: '1px solid var(--border-subtle)' }}
                    >
                      {u.avatar_url ? (
                        <img src={u.avatar_url} alt="" className="w-full h-full object-cover" />
                      ) : (
                        <span>{u.avatar_emoji || '🌱'}</span>
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[13.5px] font-semibold truncate">{u.display_name}</span>
                        <span className="text-[11px] font-mono px-1.5 py-0.5 rounded" style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}>
                          {u.id}
                        </span>
                        {u.role === 'admin' && (
                          <span className="inline-flex items-center gap-0.5 text-[10.5px] px-1.5 py-0.5 rounded font-medium" style={{ background: 'var(--notion-purple-bg)', color: 'var(--notion-purple-text)' }}>
                            <Shield size={10} /> 管理员
                          </span>
                        )}
                        {u.status === 'disabled' && (
                          <span className="text-[10.5px] px-1.5 py-0.5 rounded font-medium" style={{ background: 'var(--notion-rose-bg)', color: 'var(--notion-rose-text)' }}>
                            已停用
                          </span>
                        )}
                        {u.daily_turns_limit === -1 && u.role !== 'admin' && (
                          <span className="text-[10.5px] px-1.5 py-0.5 rounded font-medium" style={{ background: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)' }}>
                            VIP 无限
                          </span>
                        )}
                        {u.beta_affiliation && (
                          <span className="text-[10.5px] px-1.5 py-0.5 rounded" style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}>
                            {u.beta_affiliation}
                          </span>
                        )}
                      </div>
                      <div className="text-[11.5px] mt-0.5 truncate" style={{ color: 'var(--text-muted)' }}>
                        {u.email || '未绑定邮箱'}
                        {u.admin_note ? ` · 备注：${u.admin_note}` : ''}
                      </div>
                    </div>
                  </div>

                  {/* Usage & Activity column */}
                  <div className="flex items-center gap-4 sm:w-[270px] shrink-0 justify-between">
                    <div className="flex-1 min-w-0 space-y-1">
                      <div className="flex items-center justify-between text-[11.5px]">
                        <span style={{ color: 'var(--text-secondary)' }}>
                          今日 {u.today_turns} 轮 · {formatTokens(u.today_tokens)}
                        </span>
                        <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                          7日 {formatTokens(u.week_tokens)}
                        </span>
                      </div>
                      <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--bg-elevated)' }}>
                        <div
                          className="h-full rounded-full transition-all"
                          style={{ width: `${u.quota_state === 'unlimited' ? 0 : pct}%`, background: barColor }}
                        />
                      </div>
                      <div className="flex items-center justify-between text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        <span>{u.sessions_count} 会话 · {u.projects_count} 项目</span>
                        <span>{formatRelativeTime(u.last_active_at)}</span>
                      </div>
                    </div>
                    <ChevronRight size={15} className="shrink-0 opacity-50" />
                  </div>
                </button>
              )
            })}
          </div>
        )}
      </div>

      <WillUserDetailDrawer
        userId={selectedId}
        currentAdminId={currentAdminId}
        globalTurnsLimit={s?.global_turns_limit ?? 120}
        globalTokensLimit={s?.global_tokens_limit ?? 300_000}
        onClose={() => setSelectedId(null)}
        onUpdated={() => void load()}
        onToast={onToast}
      />

      <WillBroadcastModal
        open={broadcastOpen}
        activeCount={s?.active_count ?? 0}
        onClose={() => setBroadcastOpen(false)}
        onToast={onToast}
      />
    </div>
  )
}
