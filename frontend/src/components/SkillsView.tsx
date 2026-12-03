import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Code2,
  Loader2,
  MessageSquarePlus,
  Plus,
  Search,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react'
import {
  api,
  type SkillDetail,
  type SkillItem,
  type ToolScriptItem,
  type UserProfile,
} from '../api/client'
import { BACK_PRIORITY, useBackHandler } from '../utils/nativeBridge'
import { SkillDetailPanel } from './skills/SkillDetailPanel'

interface Props {
  user: UserProfile
  embedded?: boolean
  onTeachInChat: () => void
  onChanged?: () => void
}

const PAGE_SIZE = 6

function formatDate(ts: number): string {
  const d = new Date(ts)
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  const hh = String(d.getHours()).padStart(2, '0')
  const min = String(d.getMinutes()).padStart(2, '0')
  return `${mm}-${dd} ${hh}:${min}`
}

const NEW_SKILL_TEMPLATE = (slug: string) => `---
name: ${slug}
description: 一句话说明何时触发该技能以及它能帮你完成什么任务
---

# ${slug}

## 1. 触发场景
- 当我提到……时使用本技能。

## 2. 执行规范
- 先简短回复一步计划，再执行操作。
- 如有产出文件，保存到 \`vault/artifacts/\` 并提供下载链接。
`

export function SkillsView({ user, embedded = false, onTeachInChat, onChanged }: Props) {
  const [skills, setSkills] = useState<SkillItem[]>([])
  const [tools, setTools] = useState<ToolScriptItem[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [mobileDetailOpen, setMobileDetailOpen] = useState(false)
  const [detail, setDetail] = useState<SkillDetail | null>(null)
  const [loadingList, setLoadingList] = useState(true)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)

  const [mode, setMode] = useState<'preview' | 'edit'>('preview')
  const [draftContent, setDraftContent] = useState('')
  const [saving, setSaving] = useState(false)
  const [savedTip, setSavedTip] = useState('')
  const [error, setError] = useState('')

  const [creating, setCreating] = useState(false)
  const [newSlug, setNewSlug] = useState('')
  const [confirmDelete, setConfirmDelete] = useState<SkillItem | null>(null)
  const [deleting, setDeleting] = useState(false)

  useBackHandler(
    Boolean(confirmDelete) || creating,
    () => {
      if (confirmDelete) {
        if (!deleting) setConfirmDelete(null)
        return true
      }
      if (creating) {
        setCreating(false)
        return true
      }
      return false
    },
    BACK_PRIORITY.MODAL,
  )

  useBackHandler(
    mode === 'edit' || mobileDetailOpen,
    () => {
      if (mode === 'edit') {
        setMode('preview')
        return true
      }
      if (mobileDetailOpen) {
        setMobileDetailOpen(false)
        return true
      }
      return false
    },
    BACK_PRIORITY.SUBVIEW,
  )

  const assistantName = user.assistant_name || 'Donut'

  const loadSkills = useCallback(async (preferredId?: string | null) => {
    setLoadingList(true)
    setError('')
    try {
      const res = await api.listSkills()
      setSkills(res.skills)
      setTools(res.tools || [])
      const targetId =
        preferredId && res.skills.some((s) => s.id === preferredId)
          ? preferredId
          : res.skills[0]?.id || null
      setSelectedId(targetId)
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载技能库失败')
    } finally {
      setLoadingList(false)
    }
  }, [])

  useEffect(() => {
    void loadSkills()
  }, [loadSkills])

  useEffect(() => {
    if (!selectedId) {
      setDetail(null)
      setDraftContent('')
      return
    }
    setLoadingDetail(true)
    setError('')
    setSavedTip('')
    api
      .getSkill(selectedId)
      .then((res) => {
        setDetail(res.skill)
        setDraftContent(res.skill.content)
        setMode('preview')
      })
      .catch((e) => setError(e instanceof Error ? e.message : '读取技能详情失败'))
      .finally(() => setLoadingDetail(false))
  }, [selectedId])

  const filteredSkills = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return skills
    return skills.filter(
      (s) =>
        s.name.toLowerCase().includes(q) ||
        s.id.toLowerCase().includes(q) ||
        (s.description || '').toLowerCase().includes(q),
    )
  }, [skills, query])

  const totalPages = Math.max(1, Math.ceil(filteredSkills.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pagedSkills = useMemo(() => {
    const start = (safePage - 1) * PAGE_SIZE
    return filteredSkills.slice(start, start + PAGE_SIZE)
  }, [filteredSkills, safePage])

  useEffect(() => {
    setPage(1)
  }, [query])

  async function handleSave() {
    if (!selectedId || !draftContent.trim()) return
    setSaving(true)
    setError('')
    setSavedTip('')
    try {
      const res = await api.saveSkill(selectedId, draftContent)
      setDetail(res.skill)
      setDraftContent(res.skill.content)
      setSkills((prev) =>
        prev.map((s) =>
          s.id === res.skill.id
            ? {
                ...s,
                name: res.skill.name,
                description: res.skill.description,
                updated_at: res.skill.updated_at,
              }
            : s,
        ),
      )
      setSavedTip('已保存并实时生效')
      setMode('preview')
      onChanged?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  async function handleCreateSkill(e: React.FormEvent) {
    e.preventDefault()
    const clean = newSlug.trim().toLowerCase()
    if (!/^[a-z0-9][a-z0-9_-]{0,48}$/.test(clean)) {
      setError('技能 ID 需以小写字母或数字开头，仅支持 a-z、0-9、-、_')
      return
    }
    setSaving(true)
    setError('')
    try {
      const res = await api.saveSkill(clean, NEW_SKILL_TEMPLATE(clean))
      setCreating(false)
      setNewSlug('')
      await loadSkills(res.skill.id)
      setDetail(res.skill)
      setDraftContent(res.skill.content)
      setMode('edit')
      if (typeof window !== 'undefined' && window.innerWidth < 1024) {
        setMobileDetailOpen(true)
      }
      onChanged?.()
    } catch (e2) {
      setError(e2 instanceof Error ? e2.message : '创建失败')
    } finally {
      setSaving(false)
    }
  }

  async function handleConfirmDelete() {
    if (!confirmDelete) return
    setDeleting(true)
    setError('')
    try {
      await api.deleteSkill(confirmDelete.id)
      setConfirmDelete(null)
      setMobileDetailOpen(false)
      await loadSkills()
      onChanged?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : '删除失败')
    } finally {
      setDeleting(false)
    }
  }

  const isDirty = detail ? draftContent !== detail.content : false

  return (
    <div
      data-testid="skills-page"
      className={embedded ? 'space-y-5 min-w-0 max-w-full' : 'chat-scroll flex-1 min-h-0 overflow-y-auto'}
    >
      <div
        className={
          embedded
            ? 'space-y-4 min-w-0 max-w-full'
            : 'max-w-6xl mx-auto px-4 sm:px-8 pt-6 sm:pt-8 pb-12 space-y-6'
        }
      >
        {/* Centered Two-Line Hero Stat + Clean Action Pills */}
        <div className="flex flex-col items-center text-center gap-3.5 pt-1 pb-1">
          <div>
            <div className="text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              掌握专属技能
            </div>
            <div className="mt-0.5 text-[28px] font-bold tracking-tight tabular-nums leading-tight">
              {skills.length} 项
            </div>
          </div>

          <div className="flex items-center justify-center gap-2.5 flex-wrap">
            <button
              type="button"
              onClick={onTeachInChat}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-medium sidebar-row pressable cursor-pointer"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-primary)',
                boxShadow: 'var(--shadow-sm)',
              }}
            >
              <MessageSquarePlus size={14} />
              <span>对话教新技能</span>
            </button>
            <button
              type="button"
              data-testid="new-skill-btn"
              onClick={() => {
                setCreating((v) => !v)
                setError('')
              }}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-medium pressable cursor-pointer"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
                boxShadow: 'var(--shadow-sm)',
              }}
            >
              <Plus size={14} />
              <span>新建技能</span>
            </button>
          </div>
        </div>

        {/* Inline New Skill Creator */}
        {creating && (
          <form
            onSubmit={handleCreateSkill}
            className="p-4 rounded-2xl flex flex-col sm:flex-row sm:items-center gap-3 animate-msg-in"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-strong)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <div className="flex-1 min-w-0">
              <input
                autoFocus
                value={newSlug}
                onChange={(e) => setNewSlug(e.target.value)}
                placeholder="输入技能英文 ID，例如 weekly-report 或 study-review"
                className="w-full px-3.5 py-2 rounded-xl text-sm outline-none font-mono portal-field"
              />
            </div>
            <div className="flex items-center gap-2 shrink-0">
              <button
                type="submit"
                disabled={saving || !newSlug.trim()}
                className="px-4 py-2 rounded-xl text-xs font-medium pressable cursor-pointer disabled:opacity-45"
                style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
              >
                创建并编辑
              </button>
              <button
                type="button"
                onClick={() => setCreating(false)}
                className="px-3 py-2 rounded-xl text-xs sidebar-row cursor-pointer"
                style={{ color: 'var(--text-muted)' }}
              >
                取消
              </button>
            </div>
          </form>
        )}

        {error && (
          <div
            className="px-4 py-3 rounded-2xl text-xs"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--danger)',
              color: 'var(--danger)',
            }}
          >
            {error}
          </div>
        )}

        {/* Responsive Master-Detail: Paginated list on left (mobile taps open full-screen detail sheet) */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start min-w-0">
          <div className="lg:col-span-4 space-y-3.5 min-w-0">
            <div
              className="flex items-center gap-2 px-3.5 h-10 rounded-full"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-subtle)',
                boxShadow: 'var(--shadow-sm)',
              }}
            >
              <Search size={14} style={{ color: 'var(--text-muted)' }} className="shrink-0" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="搜索技能名称或简介…"
                className="flex-1 min-w-0 bg-transparent outline-none text-[13.5px]"
                style={{ color: 'var(--text-primary)' }}
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery('')}
                  className="cursor-pointer"
                  style={{ color: 'var(--text-muted)' }}
                >
                  <X size={13} />
                </button>
              )}
            </div>

            {loadingList ? (
              <div className="py-10 flex justify-center" style={{ color: 'var(--text-muted)' }}>
                <Loader2 size={20} className="animate-spin" />
              </div>
            ) : pagedSkills.length === 0 ? (
              <div
                className="p-8 rounded-2xl text-center text-xs space-y-2"
                style={{
                  border: '1px dashed var(--border-subtle)',
                  color: 'var(--text-muted)',
                }}
              >
                <Sparkles size={20} className="mx-auto opacity-55" />
                <div>还没有匹配的技能</div>
              </div>
            ) : (
              <div className="space-y-2">
                {pagedSkills.map((sk) => {
                  const active = selectedId === sk.id
                  return (
                    <button
                      key={sk.id}
                      type="button"
                      data-testid={`skill-card-${sk.id}`}
                      onClick={() => {
                        setSelectedId(sk.id)
                        if (typeof window !== 'undefined' && window.innerWidth < 1024) {
                          setMobileDetailOpen(true)
                        }
                      }}
                      className="w-full text-left p-3.5 rounded-2xl transition-all cursor-pointer sidebar-row pressable"
                      style={{
                        background: 'var(--bg-surface)',
                        border: `1px solid ${active ? 'var(--border-strong)' : 'var(--border-subtle)'}`,
                        boxShadow: 'var(--shadow-sm)',
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <Sparkles
                            size={14}
                            className="shrink-0"
                            style={{ color: active ? 'var(--text-primary)' : 'var(--text-muted)' }}
                          />
                          <span className="text-[14.5px] font-semibold truncate">{sk.name}</span>
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <span
                            className="text-[11px] tabular-nums"
                            style={{ color: 'var(--text-muted)' }}
                          >
                            {formatDate(sk.updated_at)}
                          </span>
                          <ChevronRight size={14} className="lg:hidden opacity-45" />
                        </div>
                      </div>
                      <div
                        className="text-[11px] font-mono mt-1 opacity-75 truncate"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        skills/{sk.id}/SKILL.md
                      </div>
                      {sk.description && (
                        <p
                          className="text-xs mt-1.5 leading-relaxed line-clamp-2"
                          style={{ color: 'var(--text-secondary)' }}
                        >
                          {sk.description}
                        </p>
                      )}
                    </button>
                  )
                })}
              </div>
            )}

            {/* Compact Pagination Strip (only shown when > PAGE_SIZE) */}
            {totalPages > 1 && (
              <div className="flex items-center justify-center gap-3 pt-1">
                <button
                  type="button"
                  disabled={safePage <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  aria-label="上一页"
                  className="w-8 h-8 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer disabled:opacity-35"
                  style={{
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border-subtle)',
                    color: 'var(--text-secondary)',
                  }}
                >
                  <ChevronLeft size={15} />
                </button>
                <span className="text-xs font-medium tabular-nums" style={{ color: 'var(--text-muted)' }}>
                  {safePage} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={safePage >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  aria-label="下一页"
                  className="w-8 h-8 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer disabled:opacity-35"
                  style={{
                    background: 'var(--bg-surface)',
                    border: '1px solid var(--border-subtle)',
                    color: 'var(--text-secondary)',
                  }}
                >
                  <ChevronRight size={15} />
                </button>
              </div>
            )}

            {/* Helper scripts strip (tools/) */}
            {tools.length > 0 && (
              <div
                className="p-3.5 rounded-2xl space-y-2"
                style={{
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <div
                  className="flex items-center gap-1.5 text-xs font-medium"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  <Wrench size={12} />
                  <span>配套脚本工具（tools/）</span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {tools.map((t) => (
                    <span
                      key={t.name}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl text-xs font-mono"
                      style={{
                        background: 'var(--bg-elevated)',
                        color: 'var(--text-secondary)',
                      }}
                    >
                      <Code2 size={12} className="opacity-70" />
                      <span>{t.name}</span>
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Desktop Right-Column Detail Reader & Editor */}
          <div className="hidden lg:block lg:col-span-8 min-w-0">
            <SkillDetailPanel
              detail={detail}
              loadingDetail={loadingDetail}
              mode={mode}
              draftContent={draftContent}
              saving={saving}
              isDirty={isDirty}
              savedTip={savedTip}
              onModeChange={setMode}
              onDraftChange={setDraftContent}
              onSave={() => void handleSave()}
              onRequestDelete={setConfirmDelete}
            />
          </div>
        </div>
      </div>

      {/* Mobile Full-Screen Skill Detail Sheet */}
      {mobileDetailOpen && (
        <SkillDetailPanel
          mobileSheet
          detail={detail}
          loadingDetail={loadingDetail}
          mode={mode}
          draftContent={draftContent}
          saving={saving}
          isDirty={isDirty}
          savedTip={savedTip}
          onCloseMobile={() => {
            setMode('preview')
            setMobileDetailOpen(false)
          }}
          onModeChange={setMode}
          onDraftChange={setDraftContent}
          onSave={() => void handleSave()}
          onRequestDelete={setConfirmDelete}
        />
      )}

      {/* Delete skill confirm modal */}
      {confirmDelete && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/45 animate-backdrop-in"
          onClick={() => !deleting && setConfirmDelete(null)}
        >
          <div
            className="w-full max-w-sm rounded-2xl p-5 space-y-4 animate-modal-in"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              boxShadow: 'var(--shadow-md)',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div className="space-y-1.5">
              <h3 className="text-[16px] font-semibold">删除这个技能？</h3>
              <p className="text-[13.5px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                将删除「<span className="font-medium" style={{ color: 'var(--text-primary)' }}>{confirmDelete.name}</span>」（skills/{confirmDelete.id}），之后 {assistantName} 将不再自动调用该技能。
              </p>
            </div>
            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                disabled={deleting}
                onClick={() => setConfirmDelete(null)}
                className="px-4 py-2 rounded-xl text-[13.5px] font-medium sidebar-row pressable cursor-pointer"
                style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
              >
                取消
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={handleConfirmDelete}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13.5px] font-medium pressable cursor-pointer disabled:opacity-50"
                style={{ background: 'var(--danger)', color: '#ffffff' }}
              >
                {deleting && <Loader2 size={14} className="animate-spin" />}
                <span>确认删除</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
