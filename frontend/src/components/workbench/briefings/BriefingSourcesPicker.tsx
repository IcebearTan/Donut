import { useEffect, useState } from 'react'
import {
  BookOpen,
  Check,
  ExternalLink,
  FlaskConical,
  Loader2,
  Plus,
  Rss,
  Trash2,
  X,
} from 'lucide-react'
import {
  api,
  type NormalizedFeedItem,
  type SourceAdapterType,
  type SourceItem,
} from '../../../api/client'

const MAX_MOUNTED_SOURCES = 6

interface Props {
  selectedIds: string[]
  skipIfEmpty: boolean
  onChangeSelected: (nextIds: string[]) => void
  onChangeSkipIfEmpty: (next: boolean) => void
}

/**
 * Lightweight external source picker mounted inside BriefingStreamModal when
 * the `sources` section is enabled. Supports mounting up to 6 underlying arXiv/RSS
 * sources, quick creation, and 0-token 3-item dry-run preview without touching seen.db.
 */
export function BriefingSourcesPicker({
  selectedIds,
  skipIfEmpty,
  onChangeSelected,
  onChangeSkipIfEmpty,
}: Props) {
  const [sources, setSources] = useState<SourceItem[]>([])
  const [loading, setLoading] = useState(true)
  const [errorMsg, setErrorMsg] = useState('')
  const [showAdd, setShowAdd] = useState(false)

  // Quick-add draft state
  const [adapter, setAdapter] = useState<SourceAdapterType>('arxiv')
  const [name, setName] = useState('')
  const [categories, setCategories] = useState('cs.AI, cs.CL')
  const [keywords, setKeywords] = useState('')
  const [rssUrl, setRssUrl] = useState('')
  const [savingNew, setSavingNew] = useState(false)

  // Dry-run preview state
  const [testingKey, setTestingKey] = useState<string | null>(null)
  const [previewLabel, setPreviewLabel] = useState('')
  const [previewItems, setPreviewItems] = useState<NormalizedFeedItem[]>([])

  useEffect(() => {
    let active = true
    setLoading(true)
    api
      .listSources()
      .then((res) => {
        if (active) setSources(res.sources || [])
      })
      .catch((e) => {
        if (active) setErrorMsg(e instanceof Error ? e.message : '加载信源列表失败')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  function toggleMount(id: string) {
    if (selectedIds.includes(id)) {
      onChangeSelected(selectedIds.filter((x) => x !== id))
      return
    }
    if (selectedIds.length >= MAX_MOUNTED_SOURCES) {
      setErrorMsg(`单份刊物最多挂载 ${MAX_MOUNTED_SOURCES} 个底层信源`)
      return
    }
    setErrorMsg('')
    onChangeSelected([...selectedIds, id])
  }

  function buildDraftConfig(): Record<string, unknown> {
    if (adapter === 'arxiv') {
      const cats = categories
        .split(/[,，\s]+/)
        .map((s) => s.trim())
        .filter(Boolean)
      const kws = keywords
        .split(/[,，]+/)
        .map((s) => s.trim())
        .filter(Boolean)
      return { categories: cats, keywords: kws, max_results: 15 }
    }
    return { url: rssUrl.trim() }
  }

  async function handleTestDraft() {
    setErrorMsg('')
    setTestingKey('draft')
    try {
      const res = await api.testSourceDraft({
        name: name.trim() || '试抓预览',
        adapter,
        config: buildDraftConfig(),
        limit: 3,
      })
      setPreviewLabel(name.trim() || (adapter === 'arxiv' ? 'arXiv 草稿' : 'RSS 草稿'))
      setPreviewItems(res.items || [])
      if (!res.items.length) setErrorMsg('连接成功，但未匹配到条目，请放宽分类或关键词')
    } catch (e) {
      setPreviewItems([])
      setErrorMsg(e instanceof Error ? e.message : '试抓失败')
    } finally {
      setTestingKey(null)
    }
  }

  async function handleSaveNewSource() {
    if (!name.trim()) {
      setErrorMsg('请先填写信源名称')
      return
    }
    setErrorMsg('')
    setSavingNew(true)
    try {
      const res = await api.upsertSource({
        name: name.trim(),
        adapter,
        enabled: true,
        config: buildDraftConfig(),
        max_items_per_fetch: 8,
      })
      const created = res.source
      setSources((prev) => [...prev.filter((s) => s.id !== created.id), created])
      if (!selectedIds.includes(created.id) && selectedIds.length < MAX_MOUNTED_SOURCES) {
        onChangeSelected([...selectedIds, created.id])
      }
      setName('')
      setKeywords('')
      setRssUrl('')
      setShowAdd(false)
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : '保存信源失败')
    } finally {
      setSavingNew(false)
    }
  }

  async function handleTestSaved(src: SourceItem) {
    setErrorMsg('')
    setTestingKey(src.id)
    try {
      const res = await api.testSavedSource(src.id, 3)
      setPreviewLabel(src.name)
      setPreviewItems(res.items || [])
      if (!res.items.length) setErrorMsg(`「${src.name}」当前未返回条目`)
    } catch (e) {
      setPreviewItems([])
      setErrorMsg(e instanceof Error ? e.message : '试抓失败')
    } finally {
      setTestingKey(null)
    }
  }

  async function handleDeleteSource(src: SourceItem) {
    setErrorMsg('')
    try {
      await api.deleteSource(src.id)
      setSources((prev) => prev.filter((s) => s.id !== src.id))
      if (selectedIds.includes(src.id)) {
        onChangeSelected(selectedIds.filter((x) => x !== src.id))
      }
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : '删除信源失败')
    }
  }

  return (
    <div
      data-testid="briefing-sources-picker"
      className="p-3 rounded-2xl space-y-2.5"
      style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <div className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
            挂载底层信源（{selectedIds.length}/{MAX_MOUNTED_SOURCES}）
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
            直连 arXiv / RSS 获取真实条目并自动去重，不会编造论文或链接
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            setShowAdd((v) => !v)
            setErrorMsg('')
          }}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium pressable cursor-pointer shrink-0"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
        >
          {showAdd ? <X size={11} /> : <Plus size={11} />}
          <span>{showAdd ? '收起' : '新增信源'}</span>
        </button>
      </div>

      {loading ? (
        <div className="py-3 flex items-center gap-1.5 text-xs" style={{ color: 'var(--text-muted)' }}>
          <Loader2 size={13} className="animate-spin" />
          <span>加载已订阅信源…</span>
        </div>
      ) : sources.length > 0 ? (
        <div className="space-y-1.5">
          {sources.map((src) => {
            const mounted = selectedIds.includes(src.id)
            const isTesting = testingKey === src.id
            const desc =
              src.adapter === 'arxiv'
                ? [...(src.config.categories || []), ...(src.config.keywords || [])].join(' · ')
                : src.config.url || ''
            return (
              <div
                key={src.id}
                className="flex items-center gap-2 p-2 rounded-xl"
                style={{
                  background: 'var(--bg-surface)',
                  border: `1px solid ${mounted ? 'var(--border-strong)' : 'var(--border-subtle)'}`,
                }}
              >
                <button
                  type="button"
                  onClick={() => toggleMount(src.id)}
                  className="w-4 h-4 rounded-md flex items-center justify-center shrink-0 cursor-pointer"
                  style={{
                    background: mounted ? 'var(--accent)' : 'transparent',
                    color: mounted ? 'var(--accent-contrast)' : 'transparent',
                    border: mounted ? 'none' : '1px solid var(--border-strong)',
                  }}
                >
                  <Check size={10} strokeWidth={3} />
                </button>
                <div className="min-w-0 flex-1 cursor-pointer" onClick={() => toggleMount(src.id)}>
                  <div className="flex items-center gap-1.5 text-xs font-medium truncate">
                    {src.adapter === 'arxiv' ? <BookOpen size={12} /> : <Rss size={12} />}
                    <span className="truncate">{src.name}</span>
                    <span
                      className="px-1.5 py-0.2 rounded text-[10px] uppercase shrink-0"
                      style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
                    >
                      {src.adapter}
                    </span>
                    {typeof src.seen_count === 'number' && src.seen_count > 0 && (
                      <span className="text-[10px] shrink-0" style={{ color: 'var(--text-muted)' }}>
                        已去重 {src.seen_count}
                      </span>
                    )}
                  </div>
                  {desc && (
                    <div className="text-[10.5px] truncate mt-0.5" style={{ color: 'var(--text-muted)' }}>
                      {desc}
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  disabled={Boolean(testingKey)}
                  onClick={() => void handleTestSaved(src)}
                  title="试抓最新 3 条（不消耗去重水位）"
                  className="inline-flex items-center gap-1 px-2 py-1 rounded-lg text-[10.5px] sidebar-row cursor-pointer shrink-0 disabled:opacity-40"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  {isTesting ? <Loader2 size={11} className="animate-spin" /> : <FlaskConical size={11} />}
                  <span>试抓</span>
                </button>
                <button
                  type="button"
                  onClick={() => void handleDeleteSource(src)}
                  title="删除该底层信源"
                  className="p-1 rounded-lg sidebar-row cursor-pointer shrink-0"
                  style={{ color: 'var(--text-muted)' }}
                >
                  <Trash2 size={12} />
                </button>
              </div>
            )
          })}
        </div>
      ) : (
        <div className="text-[11.5px] py-1" style={{ color: 'var(--text-muted)' }}>
          还没有订阅任何底层信源，点击右上角「新增信源」或直接告诉 Donut 帮你订阅 arXiv / RSS。
        </div>
      )}

      {showAdd && (
        <div
          className="p-2.5 rounded-xl space-y-2"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-strong)' }}
        >
          <div className="flex items-center gap-1.5">
            {(['arxiv', 'rss'] as SourceAdapterType[]).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setAdapter(t)}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-medium cursor-pointer"
                style={{
                  background: adapter === t ? 'var(--accent)' : 'var(--bg-elevated)',
                  color: adapter === t ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                }}
              >
                {t === 'arxiv' ? <BookOpen size={11} /> : <Rss size={11} />}
                <span>{t === 'arxiv' ? 'arXiv 学术论文' : 'RSS / Atom 订阅'}</span>
              </button>
            ))}
          </div>

          <input
            type="text"
            maxLength={60}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder={adapter === 'arxiv' ? '信源名称（如：arXiv · Agent Memory）' : '信源名称（如：Simon Willison Blog）'}
            className="w-full px-2.5 py-1.5 rounded-lg text-xs outline-none"
            style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
          />

          {adapter === 'arxiv' ? (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <input
                type="text"
                value={categories}
                onChange={(e) => setCategories(e.target.value)}
                placeholder="分类（如 cs.AI, cs.CL）"
                className="w-full px-2.5 py-1.5 rounded-lg text-xs outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              />
              <input
                type="text"
                value={keywords}
                onChange={(e) => setKeywords(e.target.value)}
                placeholder="关键词（逗号分隔，可选）"
                className="w-full px-2.5 py-1.5 rounded-lg text-xs outline-none"
                style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
              />
            </div>
          ) : (
            <input
              type="url"
              value={rssUrl}
              onChange={(e) => setRssUrl(e.target.value)}
              placeholder="公开 https:// RSS 或 Atom 订阅链接"
              className="w-full px-2.5 py-1.5 rounded-lg text-xs outline-none"
              style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
            />
          )}

          <div className="flex items-center justify-end gap-1.5">
            <button
              type="button"
              disabled={Boolean(testingKey) || savingNew}
              onClick={() => void handleTestDraft()}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] cursor-pointer disabled:opacity-40"
              style={{ background: 'var(--bg-elevated)', color: 'var(--text-secondary)' }}
            >
              {testingKey === 'draft' ? <Loader2 size={11} className="animate-spin" /> : <FlaskConical size={11} />}
              <span>试抓 3 条</span>
            </button>
            <button
              type="button"
              disabled={savingNew || !name.trim()}
              onClick={() => void handleSaveNewSource()}
              className="inline-flex items-center gap-1 px-3 py-1 rounded-full text-[11px] font-medium cursor-pointer disabled:opacity-40"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              {savingNew && <Loader2 size={11} className="animate-spin" />}
              <span>保存并挂载</span>
            </button>
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="text-[11px] px-2 py-1 rounded-lg" style={{ color: 'var(--danger)' }}>
          {errorMsg}
        </div>
      )}

      {previewItems.length > 0 && (
        <div
          className="p-2.5 rounded-xl space-y-1.5"
          style={{ background: 'var(--bg-surface)', border: '1px solid var(--border-subtle)' }}
        >
          <div className="flex items-center justify-between gap-2 text-[11px] font-medium">
            <span>试抓预览 · {previewLabel}（{previewItems.length} 条，未消耗去重水位）</span>
            <button
              type="button"
              onClick={() => setPreviewItems([])}
              className="p-0.5 rounded cursor-pointer"
              style={{ color: 'var(--text-muted)' }}
            >
              <X size={12} />
            </button>
          </div>
          {previewItems.map((it) => (
            <div key={it.fingerprint} className="text-[11px] leading-snug">
              <div className="flex items-start justify-between gap-1.5 font-medium">
                <span className="line-clamp-1">{it.title}</span>
                {it.url && (
                  <a
                    href={it.url}
                    target="_blank"
                    rel="noreferrer"
                    className="shrink-0 opacity-70 hover:opacity-100"
                    title="打开原文"
                  >
                    <ExternalLink size={11} />
                  </a>
                )}
              </div>
              {it.summary && (
                <div className="line-clamp-1 mt-0.5" style={{ color: 'var(--text-muted)' }}>
                  {it.summary}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <label className="flex items-center justify-between gap-2 pt-1 text-[11.5px] cursor-pointer">
        <span style={{ color: 'var(--text-secondary)' }}>
          若本刊物仅勾选外部信源且本周期无未读上新，静默跳过（0 Token）
        </span>
        <input
          type="checkbox"
          checked={skipIfEmpty}
          onChange={(e) => onChangeSkipIfEmpty(e.target.checked)}
        />
      </label>
    </div>
  )
}
