import { useEffect, useRef, useState } from 'react'
import { Loader2, Maximize2, Minimize2 } from 'lucide-react'
import type { PreviewFileTarget } from '../../utils/filePreviewBus'

interface Props {
  file: PreviewFileTarget
}

export function DocxPreviewPane({ file }: Props) {
  const hostRef = useRef<HTMLDivElement>(null)
  const styleRef = useRef<HTMLDivElement>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [compactFit, setCompactFit] = useState(true)

  useEffect(() => {
    let cancelled = false
    const ctrl = new AbortController()
    setLoading(true)
    setError(null)

    async function renderDoc() {
      try {
        const res = await fetch(file.url, { credentials: 'include', signal: ctrl.signal })
        if (!res.ok) throw new Error(`读取 Word 文档失败 (${res.status})`)
        const buf = await res.arrayBuffer()
        if (cancelled) return

        const docx = await import('docx-preview')
        if (cancelled || !hostRef.current) return

        hostRef.current.innerHTML = ''
        if (styleRef.current) styleRef.current.innerHTML = ''

        await docx.renderAsync(buf, hostRef.current, styleRef.current ?? undefined, {
          className: 'portal-docx',
          inWrapper: true,
          ignoreWidth: compactFit,
          ignoreHeight: true,
          ignoreFonts: false,
          breakPages: true,
          useBase64URL: true,
          renderHeaders: true,
          renderFooters: true,
          renderFootnotes: true,
        })
      } catch (err) {
        if (cancelled || (err as { name?: string })?.name === 'AbortError') return
        setError(err instanceof Error ? err.message : 'Word 文档解析失败，请点击右上角下载查看')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    void renderDoc()
    return () => {
      cancelled = true
      ctrl.abort()
    }
  }, [file.url, compactFit])

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div
        className="flex items-center justify-between gap-2 px-3 sm:px-4 py-1.5 shrink-0"
        style={{
          background: 'var(--bg-sidebar)',
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
          Word 内容快速核对视图（正文、表格与内嵌图片）
        </span>
        <button
          type="button"
          onClick={() => setCompactFit((v) => !v)}
          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs sidebar-row pressable cursor-pointer shrink-0"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          {compactFit ? <Maximize2 size={12} /> : <Minimize2 size={12} />}
          <span>{compactFit ? '切换原版宽' : '切换适屏阅读'}</span>
        </button>
      </div>

      <div className="flex-1 min-h-0 overflow-auto p-3 sm:p-5">
        {loading && (
          <div
            className="py-20 flex flex-col items-center justify-center gap-2.5 text-sm"
            style={{ color: 'var(--text-muted)' }}
          >
            <Loader2 size={20} className="animate-spin" />
            <span>正在解析 Word 文档…</span>
          </div>
        )}

        {error && !loading && (
          <div className="py-16 text-center text-sm" style={{ color: 'var(--danger)' }}>
            {error}
          </div>
        )}

        <div ref={styleRef} />
        <div
          className={loading || error ? 'hidden' : 'portal-docx-stage mx-auto max-w-4xl'}
        >
          <style>{`
            .portal-docx-stage .portal-docx-wrapper {
              background: transparent !important;
              padding: 0 !important;
              display: flex;
              flex-direction: column;
              align-items: center;
              gap: 16px;
            }
            .portal-docx-stage section.portal-docx {
              background: #ffffff !important;
              color: #1f2328 !important;
              border-radius: 12px;
              box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08) !important;
              margin: 0 !important;
              padding: 24px 20px !important;
              width: ${compactFit ? '100%' : 'auto'} !important;
              max-width: ${compactFit ? '820px' : 'none'} !important;
              min-height: auto !important;
              overflow-x: auto;
              box-sizing: border-box;
            }
            .portal-docx-stage section.portal-docx table {
              max-width: 100%;
              border-collapse: collapse;
            }
            .portal-docx-stage section.portal-docx img {
              max-width: 100%;
              height: auto;
            }
          `}</style>
          <div ref={hostRef} />
        </div>
      </div>
    </div>
  )
}
