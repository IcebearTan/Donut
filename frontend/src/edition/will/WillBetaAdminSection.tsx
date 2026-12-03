import { useCallback, useEffect, useState } from 'react'
import {
  Check,
  CheckCircle2,
  Clock,
  Copy,
  KeyRound,
  Mail,
  MailCheck,
  MailWarning,
  RefreshCw,
  Search,
  Send,
  Trash2,
  UserCheck,
  XCircle,
} from 'lucide-react'
import { api, type BetaApplicationItem, type BetaApplicationsListResponse } from '../../api/client'
import { SlidingTabs } from '../../components/ui/SlidingTabs'

interface Props {
  onToast?: (msg: string) => void
}

type StatusFilter = 'all' | 'pending' | 'approved' | 'rejected'

const STATUS_META: Record<
  BetaApplicationItem['status'],
  { label: string; bg: string; color: string; icon: typeof Clock }
> = {
  pending: { label: '待审核', bg: 'var(--notion-amber-bg)', color: 'var(--notion-amber-text)', icon: Clock },
  approved: { label: '已通过', bg: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)', icon: CheckCircle2 },
  rejected: { label: '已婉拒', bg: 'var(--notion-rose-bg)', color: 'var(--notion-rose-text)', icon: XCircle },
}

const PLATFORM_LABELS: Record<string, string> = {
  web: 'Web / PWA',
  android: 'Android 客户端',
  ios: 'iOS Safari',
  desktop: '桌面端预约',
}

function formatDateTime(ms: number): string {
  const d = new Date(ms)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

export function WillBetaAdminSection({ onToast }: Props) {
  const [filter, setFilter] = useState<StatusFilter>('pending')
  const [query, setQuery] = useState('')
  const [data, setData] = useState<BetaApplicationsListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [notesDraft, setNotesDraft] = useState<Record<string, string>>({})
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [testEmail, setTestEmail] = useState('')
  const [testingMail, setTestingMail] = useState(false)
  const [resendingId, setResendingId] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await api.listBetaApplications({ status: filter, q: query.trim() || undefined })
      setData(res)
      setNotesDraft((prev) => {
        const next = { ...prev }
        for (const item of res.items) {
          if (next[item.id] === undefined) next[item.id] = item.admin_note || ''
        }
        return next
      })
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '加载内测申请失败')
    } finally {
      setLoading(false)
    }
  }, [filter, query, onToast])

  useEffect(() => {
    const t = window.setTimeout(() => void load(), query ? 220 : 0)
    return () => window.clearTimeout(t)
  }, [load, query])

  async function handleReview(item: BetaApplicationItem, status: BetaApplicationItem['status']) {
    if (busyId) return
    setBusyId(item.id)
    try {
      const draft = (notesDraft[item.id] ?? item.admin_note ?? '').trim()
      const res = await api.reviewBetaApplication(item.id, { status, admin_note: draft })
      if (status === 'approved') {
        onToast?.(
          res.email_queued
            ? `已通过 ${item.name} 的内测申请，欢迎与邀请码邮件正在发送中`
            : `已通过 ${item.name} 的内测申请`,
        )
      } else {
        onToast?.(status === 'rejected' ? '已更新为婉拒' : '已重置为待审核')
      }
      await load()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '操作失败')
    } finally {
      setBusyId(null)
    }
  }

  async function handleResendEmail(item: BetaApplicationItem, kind: 'apply' | 'approve') {
    if (resendingId) return
    setResendingId(`${item.id}:${kind}`)
    try {
      await api.resendBetaEmail(item.id, kind)
      onToast?.(kind === 'approve' ? `已向 ${item.email} 重发通过与邀请码邮件` : `已向 ${item.email} 重发申请问候邮件`)
      await load()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '邮件重发失败')
      await load()
    } finally {
      setResendingId(null)
    }
  }

  async function handleSendTestMail(e: React.FormEvent) {
    e.preventDefault()
    if (!testEmail.trim() || testingMail) return
    setTestingMail(true)
    try {
      await api.sendTestBetaEmail(testEmail.trim())
      onToast?.(`测试邮件已发送至 ${testEmail.trim()}`)
      setTestEmail('')
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '测试邮件发送失败')
    } finally {
      setTestingMail(false)
    }
  }

  async function handleDelete(item: BetaApplicationItem) {
    if (busyId) return
    setBusyId(item.id)
    try {
      await api.deleteBetaApplication(item.id)
      onToast?.('已删除该条申请记录')
      await load()
    } catch (err) {
      onToast?.(err instanceof Error ? err.message : '删除失败')
    } finally {
      setBusyId(null)
    }
  }

  async function copyApprovalReply(item: BetaApplicationItem) {
    const invite = data?.invite_code || '（请在服务器 .env 中确认 WILL_INVITE_CODE）'
    const text =
      `你好 ${item.name}，你的 Will 内测资格申请（回执码 ${item.receipt_code}）已通过！\n` +
      `请访问 https://ameii-will.top:18760 切换到「邀请码注册」，输入内测邀请码：${invite} 即可创建独立个人空间。\n` +
      `Android 客户端与使用指南见官网：https://ameii-will.top:18760/official/`
    try {
      await navigator.clipboard.writeText(text)
      setCopiedId(item.id)
      onToast?.('已复制通过通知与邀请码话术')
      window.setTimeout(() => setCopiedId((cur) => (cur === item.id ? null : cur)), 2000)
    } catch {
      onToast?.('复制失败，请手动选中复制')
    }
  }

  const counts = data?.counts ?? { all: 0, pending: 0, approved: 0, rejected: 0 }

  return (
    <div className="space-y-5 animate-msg-in" data-testid="will-beta-admin-section">
      {/* Header & Current Invite Code Banner */}
      <section
        className="rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4"
        style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', boxShadow: 'var(--shadow-sm)' }}
      >
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <UserCheck size={17} style={{ color: 'var(--accent)' }} />
            <h2 className="text-[16px] font-semibold tracking-tight">内测资格申请管理</h2>
          </div>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            来自官网的内测申请将实时汇总于此。审核通过时会自动向申请人邮箱发送欢迎与邀请码邮件（需配置 SMTP）。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {data?.smtp && (
            <span
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-medium"
              style={
                data.smtp.configured
                  ? { background: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)' }
                  : { background: 'var(--notion-amber-bg)', color: 'var(--notion-amber-text)' }
              }
              title={
                data.smtp.configured
                  ? `SMTP: ${data.smtp.host}:${data.smtp.port} (${data.smtp.from_email})`
                  : '请在服务器 /opt/will/backend/.env 中配置 WILL_SMTP_* 参数启用自动邮件'
              }
            >
              {data.smtp.configured ? <MailCheck size={13} /> : <MailWarning size={13} />}
              <span>{data.smtp.configured ? `自动发信已启用 (${data.smtp.from_email})` : '邮件通知未配置 SMTP'}</span>
            </span>
          )}
          {data?.invite_code && (
            <button
              type="button"
              onClick={() => {
                navigator.clipboard.writeText(data.invite_code).then(
                  () => onToast?.('已复制当前内测邀请码'),
                  () => onToast?.('复制失败'),
                )
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer"
              style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
              title="点击复制当前生效的内测邀请码"
            >
              <KeyRound size={13} />
              <span>当前邀请码：{data.invite_code}</span>
              <Copy size={12} className="opacity-75" />
            </button>
          )}
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="p-2 rounded-xl pressable cursor-pointer"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
            title="刷新列表"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
      </section>

      {/* Quick SMTP Self-Test Bar (only when configured) */}
      {data?.smtp?.configured && (
        <form
          onSubmit={handleSendTestMail}
          className="rounded-2xl px-4 py-3 flex flex-wrap items-center gap-2.5"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
        >
          <span className="text-xs font-medium inline-flex items-center gap-1.5" style={{ color: 'var(--text-secondary)' }}>
            <Send size={13} style={{ color: 'var(--accent)' }} />
            发信连通性测试：
          </span>
          <input
            type="email"
            value={testEmail}
            onChange={(e) => setTestEmail(e.target.value)}
            placeholder="输入你的测试收件邮箱…"
            className="portal-field flex-1 min-w-[200px] max-w-[280px] px-3 py-1.5 rounded-xl text-xs outline-none"
          />
          <button
            type="submit"
            disabled={testingMail || !testEmail.trim()}
            className="px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-50"
            style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
          >
            {testingMail ? '发送中…' : '发送测试邮件'}
          </button>
        </form>
      )}

      {/* Filter Tabs + Search */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SlidingTabs<StatusFilter>
          size="xs"
          rounded="xl"
          bordered
          value={filter}
          onChange={setFilter}
          items={[
            { id: 'pending', label: `待审核 (${counts.pending})` },
            { id: 'approved', label: `已通过 (${counts.approved})` },
            { id: 'rejected', label: `已婉拒 (${counts.rejected})` },
            { id: 'all', label: `全部 (${counts.all})` },
          ]}
        />
        <div className="relative flex-1 min-w-[200px] max-w-[300px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索姓名、邮箱、院系或回执码…"
            className="portal-field w-full pl-8 pr-3 py-1.5 rounded-xl text-xs outline-none"
          />
        </div>
      </div>

      {/* Applications List */}
      {loading && !data ? (
        <div className="py-12 text-center text-xs" style={{ color: 'var(--text-muted)' }}>
          正在加载申请列表…
        </div>
      ) : !data || data.items.length === 0 ? (
        <div
          className="rounded-2xl py-12 px-6 text-center space-y-1.5"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
        >
          <p className="text-sm font-medium">当前筛选下暂无内测申请</p>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            学生或老师在官网提交申请后，会自动推送到你的通知栏并显示在这里。
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {data.items.map((item) => {
            const st = STATUS_META[item.status] || STATUS_META.pending
            const StatusIcon = st.icon
            const busy = busyId === item.id
            return (
              <article
                key={item.id}
                className="rounded-2xl p-4 space-y-3"
                style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)', boxShadow: 'var(--shadow-sm)' }}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-[15px] font-semibold tracking-tight">{item.name}</span>
                      {item.role_type && (
                        <span
                          className="px-2 py-0.5 rounded-full text-[11px]"
                          style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                        >
                          {item.role_type}
                        </span>
                      )}
                      <span
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium"
                        style={{ background: st.bg, color: st.color }}
                      >
                        <StatusIcon size={11} />
                        {st.label}
                      </span>
                      <code
                        className="px-2 py-0.5 rounded-md text-[11px] font-mono"
                        style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
                      >
                        {item.receipt_code}
                      </code>
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style={{ color: 'var(--text-muted)' }}>
                      <span className="inline-flex items-center gap-1">
                        <Mail size={12} />
                        {item.email}
                      </span>
                      {item.affiliation && <span>{item.affiliation}</span>}
                      <span>设备偏好：{PLATFORM_LABELS[item.platform_pref] || item.platform_pref}</span>
                      <span>提交于 {formatDateTime(item.created_at)}</span>
                      {item.apply_email_status === 'sent' && (
                        <span style={{ color: 'var(--notion-emerald-text)' }}>问候邮件已发</span>
                      )}
                      {item.approve_email_status === 'sent' && (
                        <span style={{ color: 'var(--notion-emerald-text)' }}>通过邮件已发</span>
                      )}
                      {(item.apply_email_status === 'failed' || item.approve_email_status === 'failed') && (
                        <span
                          style={{ color: 'var(--danger)' }}
                          title={item.last_email_error || '发送失败'}
                        >
                          邮件发送失败
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {item.scenarios.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {item.scenarios.map((sc) => (
                      <span
                        key={sc}
                        className="px-2.5 py-0.5 rounded-lg text-[11.5px]"
                        style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                      >
                        {sc}
                      </span>
                    ))}
                  </div>
                )}

                {item.note && (
                  <p
                    className="text-xs leading-relaxed px-3 py-2 rounded-xl"
                    style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                  >
                    {item.note}
                  </p>
                )}

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <input
                    type="text"
                    value={notesDraft[item.id] ?? ''}
                    onChange={(e) => setNotesDraft((prev) => ({ ...prev, [item.id]: e.target.value }))}
                    placeholder="审核备注（申请人查询进度时可见，可选）"
                    className="portal-field flex-1 min-w-[200px] px-3 py-1.5 rounded-xl text-xs outline-none"
                  />
                  {item.status !== 'approved' && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleReview(item, 'approved')}
                      className="px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-50"
                      style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
                    >
                      通过内测
                    </button>
                  )}
                  {item.status !== 'rejected' && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleReview(item, 'rejected')}
                      className="px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-50"
                      style={{ background: 'var(--notion-rose-bg)', color: 'var(--danger)' }}
                    >
                      婉拒
                    </button>
                  )}
                  {item.status === 'approved' && (
                    <>
                      {data?.smtp?.configured && (
                        <button
                          type="button"
                          disabled={resendingId === `${item.id}:approve`}
                          onClick={() => void handleResendEmail(item, 'approve')}
                          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-50"
                          style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                        >
                          <Send size={12} />
                          <span>{resendingId === `${item.id}:approve` ? '发送中…' : '重发通过邮件'}</span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void copyApprovalReply(item)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer"
                        style={{ background: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)' }}
                      >
                        {copiedId === item.id ? <Check size={12} /> : <Copy size={12} />}
                        <span>{copiedId === item.id ? '已复制话术' : '复制邀请话术'}</span>
                      </button>
                    </>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => void handleDelete(item)}
                    className="p-1.5 rounded-xl pressable cursor-pointer disabled:opacity-50"
                    style={{ color: 'var(--text-muted)' }}
                    title="删除记录"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </article>
            )
          })}
        </div>
      )}
    </div>
  )
}
