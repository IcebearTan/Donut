import { useEffect, useState } from 'react'
import { RotateCcw, ZoomIn, ZoomOut } from 'lucide-react'
import type { PreviewFileKind, PreviewFileTarget } from '../../utils/filePreviewBus'

interface Props {
  file: PreviewFileTarget
  kind: Extract<PreviewFileKind, 'image' | 'audio' | 'video'>
}

export function ImageMediaPreviewPane({ file, kind }: Props) {
  const [zoom, setZoom] = useState(1)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    setZoom(1)
    setFailed(false)
  }, [file.url])

  if (kind === 'audio') {
    return (
      <div className="flex-1 flex flex-col items-center justify-center p-6 gap-4">
        <div
          className="w-full max-w-md rounded-2xl p-5 space-y-3"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
          }}
        >
          <div className="text-sm font-medium truncate" style={{ color: 'var(--text-primary)' }}>
            {file.name}
          </div>
          <audio
            src={file.url}
            controls
            preload="metadata"
            className="w-full"
            onError={() => setFailed(true)}
          />
          {failed && (
            <div className="text-xs" style={{ color: 'var(--danger)' }}>
              当前浏览器无法直接播放该音频格式，请点击右上角下载后查看。
            </div>
          )}
        </div>
      </div>
    )
  }

  if (kind === 'video') {
    return (
      <div className="flex-1 flex flex-col items-center justify-center p-4 bg-black/85">
        <video
          src={file.url}
          controls
          playsInline
          preload="metadata"
          className="max-w-full max-h-[75dvh] rounded-xl"
          onError={() => setFailed(true)}
        />
        {failed && (
          <div className="mt-3 text-xs text-red-300">
            当前浏览器无法直接播放该视频格式，请点击右上角下载后查看。
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="flex-1 min-h-0 flex flex-col">
      <div
        className="flex items-center justify-center gap-1.5 px-3 py-1.5 shrink-0"
        style={{
          background: 'var(--bg-sidebar)',
          borderBottom: '1px solid var(--border-subtle)',
        }}
      >
        <button
          type="button"
          onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
          title="缩小"
          aria-label="缩小"
          className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
          style={{ color: 'var(--text-secondary)' }}
        >
          <ZoomOut size={15} />
        </button>
        <span
          className="text-xs tabular-nums min-w-[46px] text-center select-none"
          style={{ color: 'var(--text-muted)' }}
        >
          {Math.round(zoom * 100)}%
        </span>
        <button
          type="button"
          onClick={() => setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))))}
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

      <div className="flex-1 min-h-0 overflow-auto flex items-center justify-center p-4">
        {failed ? (
          <div className="text-sm" style={{ color: 'var(--danger)' }}>
            图片加载失败，请点击右上角下载查看。
          </div>
        ) : (
          <img
            src={file.url}
            alt={file.name}
            onError={() => setFailed(true)}
            onDoubleClick={() => setZoom((z) => (z === 1 ? 1.75 : 1))}
            className="rounded-lg select-none transition-transform duration-150"
            style={{
              maxWidth: zoom === 1 ? '100%' : 'none',
              maxHeight: zoom === 1 ? '72dvh' : 'none',
              transform: zoom === 1 ? undefined : `scale(${zoom})`,
              transformOrigin: 'center center',
            }}
          />
        )}
      </div>
    </div>
  )
}
