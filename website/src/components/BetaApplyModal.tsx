import { useEffect, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  ArrowUpRight,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Loader2,
  Mail,
  Search,
  Sparkles,
  X,
  XCircle,
} from 'lucide-react'
import {
  WILL_APP_URL,
  siteApi,
  type BetaApplyResponse,
  type BetaStatusResponse,
} from '../lib/api'
import { SlidingTabs } from './SlidingTabs'

export type BetaModalMode = 'apply' | 'status'
export type PlatformPref = 'web' | 'android' | 'ios' | 'desktop'

interface Props {
  open: boolean
  initialMode?: BetaModalMode
  initialPlatform?: PlatformPref
  onClose: () => void
}

const ROLE_OPTIONS = ['本科生', '研究生', '博士生', '教师 / 科研', '其他']
const SCENARIO_OPTIONS = ['课程与 DDL', '科研论文', '个人项目', '离线识图待办', '随手记账', '知识沉淀']
const PLATFORM_OPTIONS: Array<{ id: PlatformPref; label: string }> = [
  { id: 'web', label: 'Web / PWA' },
  { id: 'android', label: 'Android 客户端' },
  { id: 'ios', label: 'iOS Safari' },
  { id: 'desktop', label: '桌面端预约' },
]

export function BetaApplyModal({
  open,
  initialMode = 'apply',
  initialPlatform = 'web',
  onClose,
}: Props) {
  const [mode, setMode] = useState<BetaModalMode>(initialMode)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [affiliation, setAffiliation] = useState('')
  const [roleType, setRoleType] = useState('研究生')
  const [scenarios, setScenarios] = useState<string[]>(['课程与 DDL', '科研论文'])
  const [platform, setPlatform] = useState<PlatformPref>(initialPlatform)
  const [note, setNote] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [applyError, setApplyError] = useState('')
  const [receipt, setReceipt] = useState<BetaApplyResponse | null>(null)
  const [copiedCode, setCopiedCode] = useState(false)

  // Status check state
  const [queryEmail, setQueryEmail] = useState('')
  const [queryCode, setQueryCode] = useState('')
  const [checking, setChecking] = useState(false)
  const [statusError, setStatusError] = useState('')
  const [statusResult, setStatusResult] = useState<BetaStatusResponse | null>(null)

  useEffect(() => {
    if (!open) return
    setMode(initialMode)
    setPlatform(initialPlatform)
    setApplyError('')
    setStatusError('')
  }, [open, initialMode, initialPlatform])

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  function toggleScenario(tag: string) {
    setScenarios((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : prev.length < 6 ? [...prev, tag] : prev,
    )
  }

  async function handleApplySubmit(e: React.FormEvent) {
    e.preventDefault()
    if (submitting) return
    setApplyError('')
    setSubmitting(true)
    try {
      const res = await siteApi.submitBetaApplication({
        name: name.trim(),
        email: email.trim(),
        affiliation: affiliation.trim(),
        role_type: roleType,
        scenarios,
        platform_pref: platform,
        note: note.trim(),
      })
      setReceipt(res)
      setQueryEmail(email.trim())
      setQueryCode(res.receipt_code)
    } catch (err) {
      setApplyError(err instanceof Error ? err.message : '提交失败，请稍后重试')
    } finally {
      setSubmitting(false)
    }
  }

  async function handleStatusSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (checking) return
    setStatusError('')
    setStatusResult(null)
    setChecking(true)
    try {
      const res = await siteApi.queryBetaStatus(queryEmail.trim(), queryCode.trim())
      setStatusResult(res)
    } catch (err) {
      setStatusError(err instanceof Error ? err.message : '未查询到申请记录')
    } finally {
      setChecking(false)
    }
  }

  function copyReceipt(code: string) {
    navigator.clipboard.writeText(code).then(() => {
      setCopiedCode(true)
      window.setTimeout(() => setCopiedCode(false), 1800)
    })
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 overflow-y-auto"
      style={{ background: 'rgba(16, 23, 19, 0.48)', backdropFilter: 'blur(6px)' }}
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
      role="dialog"
      aria-modal="true"
      aria-label="Will 内测资格申请"
    >
      <div
        className="w-full max-w-[490px] rounded-3xl p-6 sm:p-7 space-y-5 my-auto animate-modal-in"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-stage)',
        }}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium" style={{ color: 'var(--accent)' }}>
              <Sparkles size={13} />
              <span>Will 校园内测计划</span>
            </div>
            <h2 className="text-xl font-semibold tracking-tight">
              {mode === 'apply' ? '申请内测资格' : '查询申请进度'}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭弹窗"
            className="w-8 h-8 rounded-xl inline-flex items-center justify-center pressable cursor-pointer hover:bg-[var(--bg-hover)]"
            style={{ color: 'var(--text-muted)' }}
          >
            <X size={17} />
          </button>
        </div>

        <SlidingTabs<BetaModalMode>
          layout="grid"
          rounded="2xl"
          size="sm"
          value={mode}
          onChange={(next) => {
            setMode(next)
            setApplyError('')
            setStatusError('')
          }}
          items={[
            { id: 'apply', label: '填写申请' },
            { id: 'status', label: '查询进度', icon: <Search size={13} /> },
          ]}
        />

        {mode === 'apply' ? (
          receipt ? (
            <div className="space-y-4 py-2 text-center animate-asst-arrive">
              <div
                className="w-12 h-12 rounded-2xl mx-auto flex items-center justify-center"
                style={{ background: 'var(--notion-emerald-bg)', color: 'var(--notion-emerald-text)' }}
              >
                <CheckCircle2 size={24} />
              </div>
              <div className="space-y-1.5">
                <h3 className="text-lg font-semibold">
                  {receipt.already_applied ? '你已提交过内测申请' : '内测申请已收到'}
                </h3>
                <p className="text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                  {receipt.status === 'approved'
                    ? '你的申请已通过审核！请查收邀请码邮件并前往工作台完成注册。'
                    : receipt.email_queued
                      ? '问候与回执邮件已发往你的邮箱，请留意查收（审核通过后也会第一时间发信通知你）。'
                      : '管理员已收到你的申请提醒，请妥善保存下方回执码以便随时查询进度。'}
                </p>
              </div>

              <div
                className="rounded-2xl p-4 flex items-center justify-between gap-3"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              >
                <div className="text-left">
                  <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    申请回执码
                  </div>
                  <div className="text-base font-mono font-semibold tracking-wider mt-0.5">
                    {receipt.receipt_code}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => copyReceipt(receipt.receipt_code)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-medium pressable cursor-pointer"
                  style={{ background: 'var(--accent-soft)', color: 'var(--accent)' }}
                >
                  {copiedCode ? <Check size={13} /> : <Copy size={13} />}
                  <span>{copiedCode ? '已复制' : '复制回执码'}</span>
                </button>
              </div>

              <div className="flex items-center justify-center gap-2.5 pt-1">
                <button
                  type="button"
                  onClick={() => setMode('status')}
                  className="px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer"
                  style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
                >
                  去查进度
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setReceipt(null)
                    onClose()
                  }}
                  className="px-5 py-2 rounded-xl text-xs font-medium pressable cursor-pointer"
                  style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
                >
                  完成
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={handleApplySubmit} className="space-y-3.5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                    姓名 / 昵称 *
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={40}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="如：林同学"
                    className="portal-field w-full px-3.5 py-2 rounded-xl text-sm outline-none"
                  />
                </div>
                <div className="space-y-1">
                  <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                    联系邮箱 *
                  </label>
                  <div className="relative">
                    <Mail size={13} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
                    <input
                      type="email"
                      required
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="name@mail2.sysu.edu.cn"
                      className="portal-field w-full pl-8 pr-3 py-2 rounded-xl text-sm outline-none"
                    />
                  </div>
                </div>
              </div>

              <div className="space-y-1">
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  学院 / 年级或课题组（选填）
                </label>
                <input
                  type="text"
                  maxLength={60}
                  value={affiliation}
                  onChange={(e) => setAffiliation(e.target.value)}
                  placeholder="如：生物医学工程学院 2024 级"
                  className="portal-field w-full px-3.5 py-2 rounded-xl text-sm outline-none"
                />
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  身份
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {ROLE_OPTIONS.map((opt) => (
                    <button
                      key={opt}
                      type="button"
                      onClick={() => setRoleType(opt)}
                      className="px-3 py-1 rounded-full text-xs font-medium pressable cursor-pointer"
                      style={{
                        background: roleType === opt ? 'var(--accent)' : 'var(--bg-elevated)',
                        color: roleType === opt ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                      }}
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  你最想用 Will 解决什么？（可多选）
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {SCENARIO_OPTIONS.map((tag) => {
                    const selected = scenarios.includes(tag)
                    return (
                      <button
                        key={tag}
                        type="button"
                        onClick={() => toggleScenario(tag)}
                        className="px-2.5 py-1 rounded-xl text-xs font-medium pressable cursor-pointer"
                        style={{
                          background: selected ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                          color: selected ? 'var(--accent)' : 'var(--text-secondary)',
                          border: `1px solid ${selected ? 'var(--accent)' : 'transparent'}`,
                        }}
                      >
                        {tag}
                      </button>
                    )
                  })}
                </div>
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  常用设备偏好
                </label>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                  {PLATFORM_OPTIONS.map((opt) => (
                    <button
                      key={opt.id}
                      type="button"
                      onClick={() => setPlatform(opt.id)}
                      className="px-2.5 py-1.5 rounded-xl text-xs font-medium pressable cursor-pointer text-center"
                      style={{
                        background: platform === opt.id ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                        color: platform === opt.id ? 'var(--accent)' : 'var(--text-secondary)',
                        border: `1px solid ${platform === opt.id ? 'var(--accent)' : 'transparent'}`,
                      }}
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-1">
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  补充期待或建议（选填）
                </label>
                <textarea
                  rows={2}
                  maxLength={400}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="例如希望接入哪些学习流程或功能建议…"
                  className="portal-field w-full px-3.5 py-2 rounded-xl text-xs outline-none resize-none"
                />
              </div>

              {applyError && (
                <div
                  className="flex items-start gap-2 px-3.5 py-2.5 rounded-xl text-xs"
                  style={{ background: 'var(--notion-rose-bg)', color: 'var(--danger)' }}
                >
                  <AlertCircle size={14} className="shrink-0 mt-0.5" />
                  <span>{applyError}</span>
                </div>
              )}

              <button
                type="submit"
                disabled={submitting || !name.trim() || !email.trim()}
                className="w-full h-11 rounded-2xl text-sm font-medium inline-flex items-center justify-center gap-2 pressable cursor-pointer disabled:opacity-50"
                style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
              >
                {submitting && <Loader2 size={15} className="animate-spin" />}
                <span>提交内测申请</span>
                {!submitting && <ArrowRight size={15} />}
              </button>
            </form>
          )
        ) : (
          <div className="space-y-4">
            <form onSubmit={handleStatusSubmit} className="space-y-3">
              <div className="space-y-1">
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  申请时填写的邮箱
                </label>
                <input
                  type="email"
                  required
                  value={queryEmail}
                  onChange={(e) => setQueryEmail(e.target.value)}
                  placeholder="name@mail2.sysu.edu.cn"
                  className="portal-field w-full px-3.5 py-2.5 rounded-xl text-sm outline-none"
                />
              </div>
              <div className="space-y-1">
                <label className="block text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
                  申请回执码
                </label>
                <input
                  type="text"
                  required
                  value={queryCode}
                  onChange={(e) => setQueryCode(e.target.value.toUpperCase())}
                  placeholder="如：WILL-8K4P-29"
                  className="portal-field w-full px-3.5 py-2.5 rounded-xl text-sm font-mono uppercase outline-none"
                />
              </div>
              {statusError && (
                <div
                  className="flex items-start gap-2 px-3.5 py-2.5 rounded-xl text-xs"
                  style={{ background: 'var(--notion-rose-bg)', color: 'var(--danger)' }}
                >
                  <AlertCircle size={14} className="shrink-0 mt-0.5" />
                  <span>{statusError}</span>
                </div>
              )}
              <button
                type="submit"
                disabled={checking || !queryEmail.trim() || !queryCode.trim()}
                className="w-full h-11 rounded-2xl text-sm font-medium inline-flex items-center justify-center gap-2 pressable cursor-pointer disabled:opacity-50"
                style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
              >
                {checking ? <Loader2 size={15} className="animate-spin" /> : <Search size={15} />}
                <span>查询审核状态</span>
              </button>
            </form>

            {statusResult && (
              <div
                className="rounded-2xl p-4 space-y-2.5 animate-asst-arrive"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold">{statusResult.name}</span>
                  <span
                    className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium"
                    style={{
                      background:
                        statusResult.status === 'approved'
                          ? 'var(--notion-emerald-bg)'
                          : statusResult.status === 'rejected'
                            ? 'var(--notion-rose-bg)'
                            : 'var(--notion-amber-bg)',
                      color:
                        statusResult.status === 'approved'
                          ? 'var(--notion-emerald-text)'
                          : statusResult.status === 'rejected'
                            ? 'var(--notion-rose-text)'
                            : 'var(--notion-amber-text)',
                    }}
                  >
                    {statusResult.status === 'approved' ? (
                      <CheckCircle2 size={12} />
                    ) : statusResult.status === 'rejected' ? (
                      <XCircle size={12} />
                    ) : (
                      <Clock size={12} />
                    )}
                    {statusResult.status === 'approved'
                      ? '已通过内测'
                      : statusResult.status === 'rejected'
                        ? '暂未通过'
                        : '审核中'}
                  </span>
                </div>
                {statusResult.admin_note && (
                  <p className="text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    审核说明：{statusResult.admin_note}
                  </p>
                )}
                {statusResult.status === 'approved' && (
                  <a
                    href={WILL_APP_URL}
                    className="inline-flex items-center gap-1.5 text-xs font-medium hover:underline pt-1"
                    style={{ color: 'var(--accent)' }}
                  >
                    <span>立即前往 Will 工作台使用邀请码注册</span>
                    <ArrowUpRight size={13} />
                  </a>
                )}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
