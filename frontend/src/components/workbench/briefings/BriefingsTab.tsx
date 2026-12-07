import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Clock,
  Loader2,
  Newspaper,
  Play,
  Plus,
  Search,
  Settings2,
  Star,
} from 'lucide-react'
import {
  api,
  type BriefingIssueDetail,
  type BriefingIssueMeta,
  type BriefingsState,
  type BriefingStream,
  type BriefingTemplate,
  type ChatBriefingMeta,
} from '../../../api/client'
import { PORTAL_RESUME_EVENT } from '../../../hooks/usePortalRealtime'
import { SlidingTabs } from '../../ui/SlidingTabs'
import { BriefingReader } from './BriefingReader'
import { BriefingStreamModal, type BriefingStreamDraft } from './BriefingStreamModal'
import { CADENCE_LABELS, formatIssueDate, formatStreamSchedule } from './briefingsMeta'

interface Props {
  userId: string
  initialIssueId?: string | null
  onToast: (msg: string) => void
  onChatWithBriefing?: (briefing: ChatBriefingMeta) => void
}

export function BriefingsTab({ userId, initialIssueId, onToast, onChatWithBriefing }: Props) {
  const [state, setState] = useState<BriefingsState | null>(null)
  const [loading, setLoading] = useState(true)
  const [filterKey, setFilterKey] = useState<string>('all')
  const [searchText, setSearchText] = useState('')
  const [selectedId, setSelectedId] = useState<string | null>(initialIssueId || null)
  const [selectedDetail, setSelectedDetail] = useState<BriefingIssueDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [generatingId, setGeneratingId] = useState<string | null>(null)
  const [savingStream, setSavingStream] = useState(false)
  const [modalState, setModalState] = useState<{
    open: boolean
    editing: BriefingStream | null
    preset?: BriefingTemplate | null
  }>({ open: false, editing: null })

  const loadState = useCallback(async () => {
    try {
      const next = await api.getBriefingsState()
      setState(next)
      setSelectedId((cur) => {
        if (initialIssueId && next.issues.some((i) => i.id === initialIssueId)) return initialIssueId
        if (cur && next.issues.some((i) => i.id === cur)) return cur
        return next.issues[0]?.id || null
      })
    } catch (e) {
      onToast(e instanceof Error ? e.message : '加载时光简报失败')
    } finally {
      setLoading(false)
    }
  }, [initialIssueId, onToast])

  useEffect(() => {
    setLoading(true)
    void loadState()
  }, [userId, loadState])

  useEffect(() => {
    const onResume = () => void loadState()
    window.addEventListener(PORTAL_RESUME_EVENT, onResume)
    return () => window.removeEventListener(PORTAL_RESUME_EVENT, onResume)
  }, [loadState])

  useEffect(() => {
    if (!selectedId) {
      setSelectedDetail(null)
      return
    }
    let cancelled = false
    setLoadingDetail(true)
    api
      .getBriefingIssue(selectedId)
      .then((res) => {
        if (!cancelled) setSelectedDetail(res.issue)
      })
      .catch(() => {
        if (!cancelled) setSelectedDetail(null)
      })
      .finally(() => {
        if (!cancelled) setLoadingDetail(false)
      })
    return () => {
      cancelled = true
    }
  }, [selectedId])

  const filteredIssues = useMemo(() => {
    const list = state?.issues || []
    const q = searchText.trim().toLowerCase()
    return list.filter((it: BriefingIssueMeta) => {
      if (filterKey === 'starred' && !it.starred) return false
      if (filterKey !== 'all' && filterKey !== 'starred' && it.stream_id !== filterKey) return false
      if (q && !`${it.title} ${it.summary} ${it.stream_name}`.toLowerCase().includes(q)) return false
      return true
    })
  }, [state?.issues, filterKey, searchText])

  const missingTemplates = useMemo(() => {
    const existingIds = new Set((state?.streams || []).map((s) => s.id))
    return (state?.templates || []).filter((t) => !existingIds.has(t.id))
  }, [state])

  async function handleToggleStream(stream: BriefingStream) {
    setSavingStream(true)
    const needsInitialSync = stream.enabled && !stream.cron_job_id
    const nextEnabled = needsInitialSync ? true : !stream.enabled
    try {
      const res = await api.updateBriefingStream(stream.id, {
        ...stream,
        enabled: nextEnabled,
      })
      setState(res.state)
      onToast(
        needsInitialSync
          ? `${stream.name}排期已激活并同步`
          : `${stream.name}已${res.stream.enabled ? '开启' : '暂停'}`,
      )
    } catch (e) {
      onToast(e instanceof Error ? e.message : '切换刊物状态失败')
    } finally {
      setSavingStream(false)
    }
  }

  async function handleSaveStream(draft: BriefingStreamDraft, isEdit: boolean) {
    setSavingStream(true)
    try {
      const res = isEdit
        ? await api.updateBriefingStream(draft.id, draft)
        : await api.createBriefingStream(draft)
      setState(res.state)
      setModalState({ open: false, editing: null })
      onToast(
        res.cron_synced
          ? `已保存「${res.stream.name}」并同步定时任务`
          : `已保存「${res.stream.name}」（定时调度稍后同步）`,
      )
    } catch (e) {
      onToast(e instanceof Error ? e.message : '保存刊物失败')
    } finally {
      setSavingStream(false)
    }
  }

  async function handleDeleteStream(streamId: string) {
    setSavingStream(true)
    try {
      const res = await api.deleteBriefingStream(streamId)
      setState(res.state)
      setModalState({ open: false, editing: null })
      if (filterKey === streamId) setFilterKey('all')
      onToast('已删除刊物（历史归档已保留）')
    } catch (e) {
      onToast(e instanceof Error ? e.message : '删除刊物失败')
    } finally {
      setSavingStream(false)
    }
  }

  async function handleGenerateNow(stream: BriefingStream) {
    if (generatingId) return
    setGeneratingId(stream.id)
    onToast(`正在生成「${stream.name}」，请稍候…`)
    try {
      const res = await api.generateBriefingNow(stream.id)
      if (res.skipped || !res.issue) {
        onToast(res.reason || '挂载信源暂无未读新条目，已跳过本期出刊')
        return
      }
      await loadState()
      setSelectedId(res.issue.id)
      setSelectedDetail(res.issue)
      onToast(`「${res.issue.title}」已出刊并送达`)
    } catch (e) {
      onToast(e instanceof Error ? e.message : '生成简报失败')
    } finally {
      setGeneratingId(null)
    }
  }

  async function handleToggleStar(issue: BriefingIssueDetail) {
    const res = await api.patchBriefingIssue(issue.id, { starred: !issue.starred })
    setSelectedDetail((prev) => (prev ? { ...prev, starred: res.issue.starred } : prev))
    setState((prev) =>
      prev
        ? {
            ...prev,
            issues: prev.issues.map((i) => (i.id === issue.id ? { ...i, starred: res.issue.starred } : i)),
          }
        : prev,
    )
    onToast(res.issue.starred ? '已收藏' : '已取消收藏')
  }

  async function handleDeleteIssue(issueId: string) {
    await api.deleteBriefingIssue(issueId)
    setState((prev) => {
      if (!prev) return prev
      const rest = prev.issues.filter((i) => i.id !== issueId)
      if (selectedId === issueId) setSelectedId(rest[0]?.id || null)
      return { ...prev, issues: rest }
    })
    onToast('已删除该期简报')
  }

  if (loading && !state) {
    return (
      <div className="py-20 flex items-center justify-center gap-2 text-xs" style={{ color: 'var(--text-muted)' }}>
        <Loader2 size={15} className="animate-spin" />
        <span>正在进入时光简报…</span>
      </div>
    )
  }

  const streams = state?.streams || []

  return (
    <div data-testid="briefings-tab" className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <Newspaper size={20} />
            <h1 className="text-xl sm:text-2xl font-semibold tracking-tight">时光简报</h1>
          </div>
          <p className="text-xs sm:text-[13px] mt-1" style={{ color: 'var(--text-muted)' }}>
            按需勾选播报板块，随时开启日报、周报、月报、年报或任意专题刊物；也可以直接让 Donut 帮你增改
          </p>
        </div>
        <button
          type="button"
          data-testid="briefings-new-stream-btn"
          onClick={() => setModalState({ open: true, editing: null, preset: missingTemplates[0] || null })}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-medium pressable cursor-pointer hover:opacity-90"
          style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
        >
          <Plus size={14} />
          <span>新建刊物</span>
        </button>
      </header>

      {/* Configured Streams Strip */}
      <section className="space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>
            我的订阅刊物（{streams.length}）
          </h2>
          {missingTemplates.length > 0 && (
            <div className="flex items-center gap-1.5 flex-wrap">
              {missingTemplates.map((tpl) => (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => setModalState({ open: true, editing: null, preset: tpl })}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] sidebar-row pressable cursor-pointer"
                  style={{
                    background: 'var(--bg-elevated)',
                    color: 'var(--text-secondary)',
                  }}
                >
                  <Plus size={11} />
                  <span>开启{tpl.name}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {streams.map((s) => {
            const onCount = s.sections.filter((x) => x.enabled).length
            const capCount = s.metrics_config?.slots?.length ?? 0
            const isGen = generatingId === s.id
            return (
              <div
                key={s.id}
                data-testid={`briefing-stream-card-${s.id}`}
                className="rounded-2xl p-4 flex flex-col justify-between gap-3"
                style={{
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-subtle)',
                  opacity: s.enabled ? 1 : 0.72,
                }}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className="px-1.5 py-0.5 rounded-md text-[10.5px] font-medium"
                        style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
                      >
                        {CADENCE_LABELS[s.cadence] || '简报'}
                      </span>
                      <span className="text-sm font-semibold truncate">{s.name}</span>
                    </div>
                    <div className="flex items-center gap-2 mt-1 text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
                      <span className="inline-flex items-center gap-1">
                        <Clock size={11} />
                        {formatStreamSchedule(s)}
                      </span>
                      <span>·</span>
                      <span>{onCount} 个板块</span>
                      <span>·</span>
                      <span>{capCount} 颗胶囊</span>
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={savingStream}
                    onClick={() => void handleToggleStream(s)}
                    title={s.enabled && !s.cron_job_id ? '尚未绑定定时排期，点击立即激活同步' : undefined}
                    className="px-2.5 py-1 rounded-full text-[11px] font-medium cursor-pointer shrink-0"
                    style={{
                      background: !s.enabled
                        ? 'var(--bg-elevated)'
                        : s.cron_job_id
                          ? 'var(--accent)'
                          : 'rgba(245, 158, 11, 0.16)',
                      color: !s.enabled
                        ? 'var(--text-muted)'
                        : s.cron_job_id
                          ? 'var(--accent-contrast)'
                          : '#d97706',
                    }}
                  >
                    {!s.enabled ? '已暂停' : s.cron_job_id ? '已开启' : '待激活排期'}
                  </button>
                </div>

                <div className="flex items-center justify-between gap-2 pt-2" style={{ borderTop: '1px solid var(--border-subtle)' }}>
                  <div className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
                    {s.deliver_chat_card ? '主对话卡片' : '仅归档'}
                    {s.deliver_banner ? ' + 侧向气泡' : ''}
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={Boolean(generatingId)}
                      onClick={() => void handleGenerateNow(s)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11.5px] font-medium sidebar-row pressable cursor-pointer disabled:opacity-40"
                      style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
                    >
                      {isGen ? <Loader2 size={11} className="animate-spin" /> : <Play size={11} />}
                      <span>{isGen ? '出刊中…' : '立即出刊'}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setModalState({ open: true, editing: s })}
                      title="配置板块与时间"
                      className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer"
                      style={{ color: 'var(--text-secondary)' }}
                    >
                      <Settings2 size={14} />
                    </button>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      </section>

      {/* Archive & Reader */}
      <section className="grid grid-cols-1 lg:grid-cols-[300px_1fr] gap-4 items-start">
        <div
          className="rounded-3xl p-4 space-y-3"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
        >
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-full" style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}>
            <Search size={13} style={{ color: 'var(--text-muted)' }} />
            <input
              type="text"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              placeholder="搜索往期简报…"
              className="flex-1 bg-transparent outline-none text-xs"
            />
          </div>

          <SlidingTabs<string>
            variant="pill"
            layout="wrap"
            rounded="full"
            size="xs"
            value={filterKey}
            onChange={setFilterKey}
            items={[
              { id: 'all', label: '全部' },
              { id: 'starred', label: '收藏' },
              ...streams.map((s) => ({ id: s.id, label: s.name })),
            ]}
          />

          <div className="space-y-1.5 max-h-[540px] overflow-y-auto chat-scroll pr-0.5">
            {filteredIssues.length === 0 ? (
              <div className="py-10 text-center text-xs" style={{ color: 'var(--text-muted)' }}>
                暂无符合条件的往期简报
              </div>
            ) : (
              filteredIssues.map((it) => {
                const active = selectedId === it.id
                return (
                  <button
                    key={it.id}
                    type="button"
                    onClick={() => setSelectedId(it.id)}
                    className="w-full text-left p-3 rounded-2xl transition-colors cursor-pointer space-y-1"
                    style={{
                      background: active ? 'var(--bg-elevated)' : 'transparent',
                      border: `1px solid ${active ? 'var(--border-strong)' : 'transparent'}`,
                    }}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold truncate">{it.title}</span>
                      {it.starred && <Star size={11} fill="#f59e0b" style={{ color: '#f59e0b' }} className="shrink-0" />}
                    </div>
                    <p className="text-[11px] line-clamp-2 m-0 leading-snug" style={{ color: 'var(--text-muted)' }}>
                      {it.summary || it.period_label}
                    </p>
                    <div className="text-[10.5px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
                      {formatIssueDate(it.created_at)}
                    </div>
                  </button>
                )
              })
            )}
          </div>
        </div>

        <BriefingReader
          issue={selectedDetail}
          loading={loadingDetail}
          onToggleStar={handleToggleStar}
          onDelete={handleDeleteIssue}
          onChatWithBriefing={onChatWithBriefing}
        />
      </section>

      {modalState.open && state && (
        <BriefingStreamModal
          initial={modalState.editing}
          preset={modalState.preset}
          defaultCity={state.settings.default_city}
          sectionCatalog={state.section_catalog}
          templates={state.templates}
          saving={savingStream}
          onSave={handleSaveStream}
          onDelete={modalState.editing ? handleDeleteStream : undefined}
          onClose={() => setModalState({ open: false, editing: null })}
        />
      )}
    </div>
  )
}
