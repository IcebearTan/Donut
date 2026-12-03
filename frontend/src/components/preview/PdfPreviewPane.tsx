import { useEffect, useRef, useState } from 'react'
import { Loader2, RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'
import type { PDFDocumentProxy } from 'pdfjs-dist/types/src/display/api'
import type { PreviewFileTarget } from '../../utils/filePreviewBus'

interface Props {
  file: PreviewFileTarget
}

let workerConfigured = false

async function loadPdfJs() {
  const [pdfjs, workerMod] = await Promise.all([
    import('pdfjs-dist/legacy/build/pdf.mjs'),
    import('pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'),
  ])
  if (!workerConfigured) {
    pdfjs.GlobalWorkerOptions.workerSrc = workerMod.default
    workerConfigured = true
  }
  return pdfjs
}

function PdfPageCanvas({
  doc,
  pageNumber,
  zoom,
  containerWidth,
}: {
  doc: PDFDocumentProxy
  pageNumber: number
  zoom: number
  containerWidth: number
}) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const [visible, setVisible] = useState(pageNumber <= 3)
  const [rendering, setRendering] = useState(false)
  const [renderError, setRenderError] = useState<string | null>(null)
  const [boxSize, setBoxSize] = useState<{ w: number; h: number } | null>(null)

  useEffect(() => {
    if (visible) return
    const el = wrapRef.current
    if (!el || typeof IntersectionObserver === 'undefined') {
      setVisible(true)
      return
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true)
          io.disconnect()
        }
      },
      { rootMargin: '420px 0px' },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [visible])

  useEffect(() => {
    if (!visible) return
    let cancelled = false
    let renderTask: { cancel: () => void; promise: Promise<void> } | null = null

    async function renderPage() {
      setRendering(true)
      setRenderError(null)
      try {
        const page = await doc.getPage(pageNumber)
        if (cancelled) return
        const baseViewport = page.getViewport({ scale: 1 })
        const fitWidth = Math.max(260, Math.min(containerWidth - 32, 860))
        const fitScale = fitWidth / baseViewport.width
        const cssScale = fitScale * zoom
        const dpr = Math.min(window.devicePixelRatio || 1, 2)
        const viewport = page.getViewport({ scale: cssScale })

        const canvas = canvasRef.current
        if (!canvas || cancelled) return
        canvas.width = Math.max(1, Math.floor(viewport.width * dpr))
        canvas.height = Math.max(1, Math.floor(viewport.height * dpr))
        canvas.style.width = `${Math.floor(viewport.width)}px`
        canvas.style.height = `${Math.floor(viewport.height)}px`
        setBoxSize({ w: Math.floor(viewport.width), h: Math.floor(viewport.height) })

        const transform = dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined
        const task = page.render({
          canvas,
          viewport,
          transform,
        })
        renderTask = task
        await task.promise
      } catch (err) {
        if (cancelled) return
        const name = (err as { name?: string })?.name
        if (name === 'RenderingCancelledException') return
        setRenderError('该页渲染失败')
      } finally {
        if (!cancelled) setRendering(false)
      }
    }

    void renderPage()
    return () => {
      cancelled = true
      try {
        renderTask?.cancel()
      } catch {
        // ignore cancel errors
      }
    }
  }, [doc, pageNumber, zoom, containerWidth, visible])

  return (
    <div ref={wrapRef} className="flex flex-col items-center gap-1.5">
      <div
        className="relative rounded-xl overflow-hidden bg-white shadow-sm"
        style={{
          border: '1px solid var(--border-subtle)',
          minWidth: boxSize ? `${boxSize.w}px` : 'min(100%, 300px)',
          minHeight: boxSize ? `${boxSize.h}px` : '380px',
        }}
      >
        <canvas ref={canvasRef} className="block" />
        {(!visible || rendering) && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/75 text-xs text-neutral-500">
            <Loader2 size={16} className="animate-spin mr-1.5" />
            <span>渲染第 {pageNumber} 页…</span>
          </div>
        )}
        {renderError && (
          <div className="absolute inset-0 flex items-center justify-center bg-white/90 text-xs text-red-600">
            {renderError}
          </div>
        )}
      </div>
      <span className="text-[11px] tabular-nums select-none" style={{ color: 'var(--text-muted)' }}>
        第 {pageNumber} 页
      </span>
    </div>
  )
}

export function PdfPreviewPane({ file }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null)
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null)
  const [numPages, setNumPages] = useState(0)
  const [zoom, setZoom] = useState(1)
  const [containerWidth, setContainerWidth] = useState(720)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const update = () => {
      const w = el.clientWidth
      if (w > 0) setContainerWidth(w)
    }
    update()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(update)
    ro.observe(el)
    return () => ro.disconnect()
  }, [loading])

  useEffect(() => {
    let cancelled = false
    const ctrl = new AbortController()
    let loadingTask: { destroy: () => Promise<void> } | null = null

    setLoading(true)
    setError(null)
    setDoc(null)
    setNumPages(0)
    setZoom(1)

    async function load() {
      try {
        const res = await fetch(file.url, { credentials: 'include', signal: ctrl.signal })
        if (!res.ok) throw new Error(`读取 PDF 失败 (${res.status})`)
        const buf = await res.arrayBuffer()
        if (cancelled) return

        const pdfjs = await loadPdfJs()
        if (cancelled) return

        const task = pdfjs.getDocument({
          data: new Uint8Array(buf),
          cMapUrl: '/portal-assets/pdfjs/cmaps/',
          cMapPacked: true,
          standardFontDataUrl: '/portal-assets/pdfjs/standard_fonts/',
          useSystemFonts: true,
        })
        loadingTask = task
        const loadedDoc = await task.promise
        if (cancelled) {
          void task.destroy()
          return
        }
        setDoc(loadedDoc)
        setNumPages(loadedDoc.numPages)
      } catch (err) {
        if (cancelled || (err as { name?: string })?.name === 'AbortError') return
        setError(err instanceof Error ? err.message : 'PDF 解析失败，请下载后查看')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    void load()
    return () => {
      cancelled = true
      ctrl.abort()
      if (loadingTask) {
        void loadingTask.destroy()
      }
    }
  }, [file.url])

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div
        className="flex items-center justify-between gap-2 px-3 sm:px-4 py-1.5 shrink-0"
        style={{
          background: 'var(--bg-sidebar)',
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <span className="text-xs tabular-nums" style={{ color: 'var(--text-muted)' }}>
          {numPages > 0 ? `共 ${numPages} 页` : 'PDF 文档'}
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setZoom((z) => Math.max(0.75, Number((z - 0.25).toFixed(2))))}
            title="缩小"
            aria-label="缩小"
            className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
            style={{ color: 'var(--text-secondary)' }}
          >
            <ZoomOut size={15} />
          </button>
          <span
            className="text-xs tabular-nums min-w-[44px] text-center select-none"
            style={{ color: 'var(--text-muted)' }}
          >
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => Math.min(2, Number((z + 0.25).toFixed(2))))}
            title="放大"
            aria-label="放大"
            className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
            style={{ color: 'var(--text-secondary)' }}
          >
            <ZoomIn size={15} />
          </button>
          {zoom !== 1 && (
            <button
              type="button"
              onClick={() => setZoom(1)}
              title="重置缩放"
              aria-label="重置缩放"
              className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
              style={{ color: 'var(--text-secondary)' }}
            >
              <RotateCcw size={14} />
            </button>
          )}
        </div>
      </div>

      <div ref={scrollRef} className="flex-1 min-h-0 overflow-auto p-3 sm:p-5">
        {loading ? (
          <div
            className="py-20 flex flex-col items-center justify-center gap-2.5 text-sm"
            style={{ color: 'var(--text-muted)' }}
          >
            <Loader2 size={20} className="animate-spin" />
            <span>正在解析 PDF 文档…</span>
          </div>
        ) : error ? (
          <div className="py-16 text-center text-sm" style={{ color: 'var(--danger)' }}>
            {error}
          </div>
        ) : doc ? (
          <div className="flex flex-col items-center gap-5 pb-6">
            {Array.from({ length: numPages }, (_, idx) => (
              <PdfPageCanvas
                key={`${file.url}:${idx + 1}`}
                doc={doc}
                pageNumber={idx + 1}
                zoom={zoom}
                containerWidth={containerWidth}
              />
            ))}
          </div>
        ) : null}
      </div>
    </div>
  )
}
