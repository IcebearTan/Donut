import { useEffect, useMemo, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Check, Code2, Copy, Eye, Loader2, Search, X } from 'lucide-react'
import {
  decodeTextSmart,
  normalizeExt,
  type PreviewFileKind,
  type PreviewFileTarget,
} from '../../utils/filePreviewBus'

interface Props {
  file: PreviewFileTarget
  kind: Extract<PreviewFileKind, 'markdown' | 'text'>
}

const MAX_TEXT_CHARS = 500_000

export function TextPreviewPane({ file, kind }: Props) {
  const [rawText, setRawText] = useState('')
  const [encoding, setEncoding] = useState('UTF-8')
  const [truncated, setTruncated] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showSource, setShowSource] = useState(kind === 'text')
  const [prettyJson, setPrettyJson] = useState(true)
  const [searchTerm, setSearchTerm] = useState('')
  const [copied, setCopied] = useState(false)

  const ext = normalizeExt(file.name, file.ext)
  const isJson = ext === '.json'

  useEffect(() => {
    setShowSource(kind === 'text')
    setSearchTerm('')
    let cancelled = false
    const ctrl = new AbortController()
    setLoading(true)
    setError(null)

    fetch(file.url, { credentials: 'include', signal: ctrl.signal })
      .then((res) => {
        if (!res.ok) throw new Error(`读取文件失败 (${res.status})`)
        return res.arrayBuffer()
      })
      .then((buf) => {
        if (cancelled) return
        const decoded = decodeTextSmart(buf)
        setEncoding(decoded.encoding)
        if (decoded.text.length > MAX_TEXT_CHARS) {
          setRawText(decoded.text.slice(0, MAX_TEXT_CHARS))
          setTruncated(true)
        } else {
          setRawText(decoded.text)
          setTruncated(false)
        }
      })
      .catch((err) => {
        if (cancelled || err?.name === 'AbortError') return
        setError(err instanceof Error ? err.message : '读取文本失败')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      ctrl.abort()
    }
  }, [file.url, kind])

  const displayText = useMemo(() => {
    if (!isJson || !prettyJson || !rawText) return rawText
    try {
      return JSON.stringify(JSON.parse(rawText), null, 2)
    } catch {
      return rawText
    }
  }, [isJson, prettyJson, rawText])

  const lines = useMemo(() => displayText.split(/\r?\n/), [displayText])
  const needle = searchTerm.trim().toLowerCase()
  const matchCount = useMemo(() => {
    if (!needle) return 0
    return lines.reduce((acc, ln) => acc + (ln.toLowerCase().includes(needle) ? 1 : 0), 0)
  }, [lines, needle])

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(displayText)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      // ignore clipboard errors
    }
  }

  if (loading) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center gap-2 py-16 text-sm" style={{ color: 'var(--text-muted)' }}>
        <Loader2 size={20} className="animate-spin" />
        <span>正在加载文本内容…</span>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex-1 flex items-center justify-center p-6 text-sm" style={{ color: 'var(--danger)' }}>
        {error}
      </div>
    )
  }

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div
        className="flex flex-wrap items-center justify-between gap-2 px-3 sm:px-4 py-2 shrink-0"
        style={{
          background: 'var(--bg-sidebar)',
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <div className="flex items-center gap-2 flex-1 min-w-[160px]">
          <div
            className="flex items-center gap-1.5 px-2.5 h-8 rounded-lg flex-1 max-w-xs"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <Search size={13} style={{ color: 'var(--text-muted)' }} className="shrink-0" />
            <input
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="在文本中查找关键词…"
              className="flex-1 min-w-0 bg-transparent outline-none text-xs"
              style={{ color: 'var(--text-primary)' }}
            />
            {searchTerm && (
              <button
                type="button"
                onClick={() => setSearchTerm('')}
                className="cursor-pointer p-0.5"
                style={{ color: 'var(--text-muted)' }}
              >
                <X size={12} />
              </button>
            )}
          </div>
          {needle && (
            <span className="text-[11.5px] tabular-nums shrink-0" style={{ color: 'var(--text-muted)' }}>
              命中 {matchCount} 行
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <span
            className="text-[11px] px-2 py-0.5 rounded-md tabular-nums"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-muted)' }}
          >
            {encoding} · {lines.length} 行
          </span>
          {kind === 'markdown' && (
            <button
              type="button"
              onClick={() => setShowSource((s) => !s)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs sidebar-row pressable cursor-pointer"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            >
              {showSource ? <Eye size={13} /> : <Code2 size={13} />}
              <span>{showSource ? '阅读视图' : '源码'}</span>
            </button>
          )}
          {isJson && (
            <button
              type="button"
              onClick={() => setPrettyJson((p) => !p)}
              className="px-2.5 py-1 rounded-lg text-xs sidebar-row pressable cursor-pointer"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            >
              {prettyJson ? '原始' : '格式化'}
            </button>
          )}
          <button
            type="button"
            onClick={handleCopy}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs sidebar-row pressable cursor-pointer"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              color: 'var(--text-primary)',
            }}
          >
            {copied ? <Check size={13} /> : <Copy size={13} />}
            <span>{copied ? '已复制' : '复制'}</span>
          </button>
        </div>
      </div>

      {truncated && (
        <div
          className="px-4 py-1.5 text-[11.5px] shrink-0"
          style={{
            background: 'var(--notion-amber-bg)',
            color: 'var(--notion-amber-text)',
          }}
        >
          文件较长，已截断展示前 50 万字符；如需完整内容请点击右上角下载。
        </div>
      )}

      <div className="flex-1 min-h-0 overflow-auto p-4 sm:p-6">
        {kind === 'markdown' && !showSource && !needle ? (
          <div className="prose-donut max-w-3xl mx-auto text-[14.5px] leading-relaxed">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{displayText}</ReactMarkdown>
          </div>
        ) : (
          <div
            className="rounded-xl overflow-x-auto text-[12.5px] leading-relaxed font-mono"
            style={{
              background: 'var(--bg-sidebar)',
              border: '1px solid var(--border-subtle)',
            }}
          >
            <table className="w-full border-collapse">
              <tbody>
                {lines.map((line, idx) => {
                  const hit = Boolean(needle && line.toLowerCase().includes(needle))
                  if (needle && !hit) return null
                  return (
                    <tr
                      key={idx}
                      style={hit ? { background: 'var(--notion-amber-bg)' } : undefined}
                    >
                      <td
                        className="select-none text-right px-2.5 py-0.5 align-top tabular-nums w-10"
                        style={{
                          color: 'var(--text-muted)',
                          borderRight: '1px solid var(--border-subtle)',
                        }}
                      >
                        {idx + 1}
                      </td>
                      <td
                        className="px-3 py-0.5 whitespace-pre-wrap break-words"
                        style={{ color: 'var(--text-primary)' }}
                      >
                        {line || ' '}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
