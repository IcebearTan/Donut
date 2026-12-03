import { Suspense, lazy, useCallback, useEffect, useMemo, useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Download,
  FileArchive,
  FileCode,
  FileSpreadsheet,
  FileText,
  Film,
  Image as ImageIcon,
  Loader2,
  Music,
  Presentation,
  X,
} from 'lucide-react'
import {
  MAX_INLINE_PREVIEW_BYTES,
  detectPreviewKind,
  normalizeExt,
  previewKindLabel,
  subscribeFilePreview,
  type PreviewFileKind,
  type PreviewFileTarget,
} from '../../utils/filePreviewBus'
import { BACK_PRIORITY, useBackHandler } from '../../utils/nativeBridge'

const ImageMediaPreviewPane = lazy(() =>
  import('./ImageMediaPreviewPane').then((m) => ({ default: m.ImageMediaPreviewPane })),
)
const TextPreviewPane = lazy(() =>
  import('./TextPreviewPane').then((m) => ({ default: m.TextPreviewPane })),
)
const PdfPreviewPane = lazy(() =>
  import('./PdfPreviewPane').then((m) => ({ default: m.PdfPreviewPane })),
)
const DocxPreviewPane = lazy(() =>
  import('./DocxPreviewPane').then((m) => ({ default: m.DocxPreviewPane })),
)
const SheetPreviewPane = lazy(() =>
  import('./SheetPreviewPane').then((m) => ({ default: m.SheetPreviewPane })),
)
const PptxPreviewPane = lazy(() =>
  import('./PptxPreviewPane').then((m) => ({ default: m.PptxPreviewPane })),
)

function formatSize(bytes?: number): string {
  if (bytes == null || bytes < 0) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function KindIcon({ kind }: { kind: PreviewFileKind }) {
  switch (kind) {
    case 'image':
      return <ImageIcon size={16} />
    case 'sheet':
      return <FileSpreadsheet size={16} />
    case 'pptx':
      return <Presentation size={16} />
    case 'markdown':
    case 'text':
      return <FileCode size={16} />
    case 'audio':
      return <Music size={16} />
    case 'video':
      return <Film size={16} />
    case 'unsupported':
      return <FileArchive size={16} />
    default:
      return <FileText size={16} />
  }
}

function PaneFallback() {
  return (
    <div
      className="flex-1 flex flex-col items-center justify-center gap-2.5 py-20 text-sm"
      style={{ color: 'var(--text-muted)' }}
    >
      <Loader2 size={20} className="animate-spin" />
      <span>正在加载预览引擎…</span>
    </div>
  )
}

export function FilePreviewModal({
  file,
  siblings,
  onSelectSibling,
  onClose,
}: {
  file: PreviewFileTarget
  siblings: PreviewFileTarget[]
  onSelectSibling: (next: PreviewFileTarget) => void
  onClose: () => void
}) {
  const kind = useMemo(() => detectPreviewKind(file.name, file.ext), [file.name, file.ext])
  const ext = useMemo(() => normalizeExt(file.name, file.ext), [file.name, file.ext])
  const sizeLabel = formatSize(file.size)

  const currentIdx = useMemo(
    () => siblings.findIndex((s) => s.url === file.url),
    [siblings, file.url],
  )
  const hasPrev = currentIdx > 0
  const hasNext = currentIdx >= 0 && currentIdx < siblings.length - 1

  const goPrev = useCallback(() => {
    if (hasPrev) onSelectSibling(siblings[currentIdx - 1])
  }, [hasPrev, siblings, currentIdx, onSelectSibling])

  const goNext = useCallback(() => {
    if (hasNext) onSelectSibling(siblings[currentIdx + 1])
  }, [hasNext, siblings, currentIdx, onSelectSibling])

  useBackHandler(true, () => {
    onClose()
    return true
  }, BACK_PRIORITY.MODAL)

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault()
        onClose()
      } else if (e.key === 'ArrowLeft' && hasPrev && (e.target as HTMLElement)?.tagName !== 'INPUT') {
        goPrev()
      } else if (e.key === 'ArrowRight' && hasNext && (e.target as HTMLElement)?.tagName !== 'INPUT') {
        goNext()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose, hasPrev, hasNext, goPrev, goNext])

  const isTooLargeToParse =
    typeof file.size === 'number' &&
    file.size > MAX_INLINE_PREVIEW_BYTES &&
    !['image', 'audio', 'video'].includes(kind)

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`预览 ${file.name}`}
      data-testid="file-preview-modal"
      className="fixed inset-0 z-[70] flex items-center justify-center sm:p-4 bg-black/55 animate-backdrop-in"
      onClick={onClose}
    >
      <div
        className="w-full h-full sm:h-[90dvh] sm:max-w-5xl flex flex-col sm:rounded-2xl overflow-hidden animate-modal-in"
        style={{
          background: 'var(--bg-page)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-md)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Modal Header */}
        <header
          className="px-3 sm:px-4 py-2.5 flex items-center justify-between gap-2 shrink-0"
          style={{
            background: 'var(--bg-surface)',
            borderBottom: '1px solid var(--border-subtle)',
          }}
        >
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            <span
              className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0"
              style={{
                background: 'var(--bg-elevated)',
                color: 'var(--text-secondary)',
              }}
            >
              <KindIcon kind={kind} />
            </span>
            <div className="min-w-0 flex-1">
              <div
                className="text-[14px] font-semibold truncate"
                title={file.name}
                style={{ color: 'var(--text-primary)' }}
              >
                {file.name}
              </div>
              <div
                className="text-[11px] flex items-center gap-1.5 truncate"
                style={{ color: 'var(--text-muted)' }}
              >
                <span>{previewKindLabel(kind)}</span>
                {ext && (
                  <>
                    <span>·</span>
                    <span className="uppercase">{ext.replace(/^\./, '')}</span>
                  </>
                )}
                {sizeLabel && (
                  <>
                    <span>·</span>
                    <span className="tabular-nums">{sizeLabel}</span>
                  </>
                )}
                {siblings.length > 1 && currentIdx >= 0 && (
                  <>
                    <span>·</span>
                    <span className="tabular-nums">
                      {currentIdx + 1} / {siblings.length}
                    </span>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1 shrink-0">
            {siblings.length > 1 && (
              <>
                <button
                  type="button"
                  disabled={!hasPrev}
                  onClick={goPrev}
                  title="上一个文件"
                  aria-label="上一个文件"
                  className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer disabled:opacity-30"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  <ChevronLeft size={16} />
                </button>
                <button
                  type="button"
                  disabled={!hasNext}
                  onClick={goNext}
                  title="下一个文件"
                  aria-label="下一个文件"
                  className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer disabled:opacity-30"
                  style={{ color: 'var(--text-secondary)' }}
                >
                  <ChevronRight size={16} />
                </button>
              </>
            )}

            <a
              href={file.url}
              download={file.name}
              data-testid="file-preview-download"
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium no-underline pressable"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
              }}
            >
              <Download size={13} />
              <span className="hidden sm:inline">下载</span>
            </a>

            <button
              type="button"
              onClick={onClose}
              title="关闭预览"
              aria-label="关闭预览"
              data-testid="file-preview-close"
              className="p-1.5 rounded-xl sidebar-row pressable cursor-pointer"
              style={{ color: 'var(--text-muted)' }}
            >
              <X size={18} />
            </button>
          </div>
        </header>

        {/* Preview Body */}
        {isTooLargeToParse ? (
          <div className="flex-1 flex flex-col items-center justify-center p-6 text-center gap-3">
            <div className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>
              该文件体积超过 30 MB，为避免手机内存卡顿，请直接下载查看。
            </div>
            <a
              href={file.url}
              download={file.name}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium no-underline pressable"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              <Download size={14} />
              <span>立即下载 ({sizeLabel})</span>
            </a>
          </div>
        ) : kind === 'unsupported' ? (
          <div className="flex-1 flex flex-col items-center justify-center p-6 text-center gap-3">
            <FileArchive size={30} style={{ color: 'var(--text-muted)' }} className="opacity-60" />
            <div className="space-y-1">
              <div className="text-sm font-medium" style={{ color: 'var(--text-primary)' }}>
                暂不支持在线预览此格式{ext ? `（${ext.toUpperCase()}）` : ''}
              </div>
              <p className="text-xs max-w-sm" style={{ color: 'var(--text-muted)' }}>
                {ext === '.doc' || ext === '.ppt'
                  ? '旧版二进制 Office 格式（.doc / .ppt）建议下载后使用本机应用打开，或让助手另存为 .docx / .pptx / .pdf。'
                  : '请点击下方按钮下载到本地应用查看。'}
              </p>
            </div>
            <a
              href={file.url}
              download={file.name}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-medium no-underline pressable"
              style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              <Download size={14} />
              <span>下载文件</span>
            </a>
          </div>
        ) : (
          <Suspense fallback={<PaneFallback />}>
            {(kind === 'image' || kind === 'audio' || kind === 'video') && (
              <ImageMediaPreviewPane file={file} kind={kind} />
            )}
            {(kind === 'markdown' || kind === 'text') && (
              <TextPreviewPane file={file} kind={kind} />
            )}
            {kind === 'pdf' && <PdfPreviewPane file={file} />}
            {kind === 'docx' && <DocxPreviewPane file={file} />}
            {kind === 'sheet' && <SheetPreviewPane file={file} />}
            {kind === 'pptx' && <PptxPreviewPane file={file} />}
          </Suspense>
        )}
      </div>
    </div>
  )
}

export function FilePreviewHost() {
  const [active, setActive] = useState<{
    file: PreviewFileTarget
    siblings: PreviewFileTarget[]
  } | null>(null)

  useEffect(() => {
    return subscribeFilePreview(({ file, siblings }) => {
      setActive({
        file,
        siblings: siblings && siblings.length > 0 ? siblings : [file],
      })
    })
  }, [])

  if (!active) return null

  return (
    <FilePreviewModal
      file={active.file}
      siblings={active.siblings}
      onSelectSibling={(next) =>
        setActive((prev) => (prev ? { ...prev, file: next } : null))
      }
      onClose={() => setActive(null)}
    />
  )
}
