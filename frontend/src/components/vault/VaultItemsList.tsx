import {
  ChevronRight,
  Download,
  Eye,
  FileArchive,
  FileCode,
  FileSpreadsheet,
  FileText,
  Folder,
  FolderInput,
  Image as ImageIcon,
  Trash2,
} from 'lucide-react'
import type { VaultFileItem, VaultFolderItem } from '../../api/client'
import { parentDirOf, scopeDisplayLabel, type VaultScope } from '../../hooks/useVaultData'
import { openFilePreview, type PreviewFileTarget } from '../../utils/filePreviewBus'

export type VaultViewMode = 'list' | 'grid'

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`
}

export function formatVaultDate(ts: number): string {
  const d = new Date(ts)
  const y = d.getFullYear()
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const dd = String(d.getDate()).padStart(2, '0')
  const hh = String(d.getHours()).padStart(2, '0')
  const min = String(d.getMinutes()).padStart(2, '0')
  return `${y}-${mm}-${dd} ${hh}:${min}`
}

function isImageExt(ext: string): boolean {
  return ['.webp', '.png', '.jpg', '.jpeg', '.gif'].includes(ext.toLowerCase())
}

function FileThumbnail({ item, size = 'sm' }: { item: VaultFileItem; size?: 'sm' | 'lg' }) {
  const dim = size === 'lg' ? 'w-11 h-11' : 'w-10 h-10'
  if (isImageExt(item.ext)) {
    return (
      <img
        src={item.url}
        alt={item.name}
        loading="lazy"
        className={`${dim} rounded-xl object-cover shrink-0`}
        style={{ border: '1px solid var(--border-subtle)' }}
      />
    )
  }
  const ext = item.ext.toLowerCase()
  let Icon = FileText
  if (['.xlsx', '.xls', '.csv'].includes(ext)) Icon = FileSpreadsheet
  else if (['.zip', '.rar', '.7z', '.tar', '.gz'].includes(ext)) Icon = FileArchive
  else if (['.py', '.js', '.ts', '.tsx', '.json', '.md', '.html', '.css', '.sh'].includes(ext))
    Icon = FileCode
  else if (isImageExt(ext)) Icon = ImageIcon

  return (
    <div
      className={`${dim} rounded-xl flex items-center justify-center shrink-0`}
      style={{
        background: 'var(--bg-elevated)',
        color: 'var(--text-secondary)',
      }}
    >
      <Icon size={size === 'lg' ? 20 : 18} />
    </div>
  )
}

interface Props {
  folders: VaultFolderItem[]
  files: VaultFileItem[]
  totalFiles?: number
  totalFolders?: number
  pageRangeLabel?: string
  viewMode: VaultViewMode
  showOriginTag: boolean
  onOpenFolder: (scope: VaultScope, path: string) => void
  onOpenMove: (item: VaultFileItem) => void
  onRequestDeleteFile: (item: VaultFileItem) => void
  onRequestDeleteFolder: (folder: VaultFolderItem) => void
}

export function VaultItemsList({
  folders,
  files,
  totalFiles,
  totalFolders,
  pageRangeLabel,
  viewMode,
  showOriginTag,
  onOpenFolder,
  onOpenMove,
  onRequestDeleteFile,
  onRequestDeleteFolder,
}: Props) {
  const folderCount = totalFolders ?? folders.length
  const fileCount = totalFiles ?? files.length
  const previewSiblings: PreviewFileTarget[] = files.map((f) => ({
    url: f.url,
    name: f.name,
    ext: f.ext,
    size: f.size,
  }))

  function handlePreviewFile(item: VaultFileItem) {
    openFilePreview(
      { url: item.url, name: item.name, ext: item.ext, size: item.size },
      previewSiblings,
    )
  }

  return (
    <div className="space-y-5">
      {folders.length > 0 && (
        <section className="space-y-2">
          <div
            className="flex items-center justify-between px-1 text-[11.5px] font-medium"
            style={{ color: 'var(--text-muted)' }}
          >
            <span>文件夹 · {folderCount}</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {folders.map((folder) => (
              <div
                key={`${folder.scope}:${folder.path}`}
                data-testid="vault-folder-card"
                onClick={() => onOpenFolder(folder.scope, folder.path)}
                className="group flex items-center gap-3 p-3.5 rounded-2xl cursor-pointer sidebar-row pressable"
                style={{
                  background: 'var(--bg-surface)',
                  border: '1px solid var(--border-subtle)',
                  boxShadow: 'var(--shadow-sm)',
                }}
              >
                <div
                  className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
                  style={{
                    background: 'var(--notion-amber-bg)',
                    color: 'var(--notion-amber-text)',
                  }}
                >
                  <Folder size={18} />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[14px] font-medium truncate">{folder.name}</div>
                  <div
                    className="text-[11.5px] mt-0.5 flex items-center gap-1.5 truncate tabular-nums"
                    style={{ color: 'var(--text-muted)' }}
                  >
                    <span>{folder.file_count} 个文件</span>
                    {folder.size > 0 && (
                      <>
                        <span>·</span>
                        <span>{formatBytes(folder.size)}</span>
                      </>
                    )}
                  </div>
                </div>
                {folder.file_count === 0 ? (
                  <button
                    type="button"
                    title="删除空文件夹"
                    onClick={(e) => {
                      e.stopPropagation()
                      onRequestDeleteFolder(folder)
                    }}
                    className="lg:opacity-0 lg:group-hover:opacity-100 p-1.5 rounded-lg pressable cursor-pointer transition-opacity shrink-0"
                    style={{ color: 'var(--danger)' }}
                  >
                    <Trash2 size={14} />
                  </button>
                ) : (
                  <ChevronRight
                    size={15}
                    className="opacity-35 group-hover:opacity-80 shrink-0 transition-opacity"
                    style={{ color: 'var(--text-muted)' }}
                  />
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {files.length > 0 && (
        <section className="space-y-2">
          <div
            className="flex items-center justify-between px-1 text-[11.5px] font-medium"
            style={{ color: 'var(--text-muted)' }}
          >
            <span>文件 · {fileCount}</span>
            {pageRangeLabel && <span className="tabular-nums opacity-80">{pageRangeLabel}</span>}
          </div>

          {viewMode === 'list' ? (
            <div className="space-y-2">
              {files.map((item) => {
                const subDir = parentDirOf(item.path)
                const extLabel = item.ext ? item.ext.replace(/^\./, '').toUpperCase() : ''
                return (
                  <div
                    key={`${item.scope}:${item.path}`}
                    data-testid="vault-file-row"
                    onClick={() => handlePreviewFile(item)}
                    title={`点击预览 ${item.name}`}
                    className="group flex items-center gap-3 p-3 rounded-2xl transition-colors cursor-pointer sidebar-row"
                    style={{
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-subtle)',
                      boxShadow: 'var(--shadow-sm)',
                    }}
                  >
                    <FileThumbnail item={item} />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="text-[14px] font-medium truncate">{item.name}</span>
                        {extLabel && (
                          <span
                            className="hidden sm:inline-block px-1.5 py-0.5 rounded text-[10px] font-medium shrink-0"
                            style={{
                              background: 'var(--bg-elevated)',
                              color: 'var(--text-muted)',
                            }}
                          >
                            {extLabel}
                          </span>
                        )}
                      </div>
                      <div
                        className="flex items-center flex-wrap gap-1.5 text-[11.5px] mt-0.5"
                        style={{ color: 'var(--text-muted)' }}
                      >
                        {showOriginTag &&
                          (subDir ? (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation()
                                onOpenFolder(item.scope, subDir)
                              }}
                              className="px-1.5 py-0.5 rounded-md text-[10.5px] hover:underline cursor-pointer"
                              style={{
                                background: 'var(--bg-elevated)',
                                color: 'var(--text-secondary)',
                              }}
                            >
                              {scopeDisplayLabel(item.scope)} / {subDir}
                            </button>
                          ) : (
                            <span
                              className="px-1.5 py-0.5 rounded-md text-[10.5px]"
                              style={{
                                background: 'var(--bg-elevated)',
                                color: 'var(--text-secondary)',
                              }}
                            >
                              {scopeDisplayLabel(item.scope)}
                            </span>
                          ))}
                        <span className="tabular-nums">{formatBytes(item.size)}</span>
                        <span>·</span>
                        <span className="tabular-nums">{formatVaultDate(item.updated_at)}</span>
                      </div>
                    </div>

                    <div
                      className="flex items-center gap-1 shrink-0"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        onClick={() => handlePreviewFile(item)}
                        title="预览"
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-medium sidebar-row pressable cursor-pointer"
                        style={{
                          background: 'var(--bg-elevated)',
                          color: 'var(--text-primary)',
                        }}
                      >
                        <Eye size={13} />
                        <span className="hidden sm:inline">预览</span>
                      </button>
                      <a
                        href={item.url}
                        download={item.name}
                        title="下载"
                        className="p-2 rounded-xl no-underline sidebar-row pressable"
                        style={{
                          color: 'var(--text-secondary)',
                        }}
                      >
                        <Download size={14} />
                      </a>
                      <button
                        type="button"
                        onClick={() => onOpenMove(item)}
                        title="移动或重命名"
                        className="p-2 rounded-xl sidebar-row pressable cursor-pointer"
                        style={{ color: 'var(--text-secondary)' }}
                      >
                        <FolderInput size={14} />
                      </button>
                      <button
                        type="button"
                        onClick={() => onRequestDeleteFile(item)}
                        title="删除文件"
                        className="p-2 rounded-xl sidebar-row pressable cursor-pointer"
                        style={{ color: 'var(--danger)' }}
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-2.5">
              {files.map((item) => {
                const subDir = parentDirOf(item.path)
                return (
                  <div
                    key={`${item.scope}:${item.path}`}
                    data-testid="vault-file-card"
                    onClick={() => handlePreviewFile(item)}
                    title={`点击预览 ${item.name}`}
                    className="flex flex-col justify-between gap-3 p-3.5 rounded-2xl cursor-pointer sidebar-row"
                    style={{
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-subtle)',
                      boxShadow: 'var(--shadow-sm)',
                    }}
                  >
                    <div className="space-y-2.5 min-w-0">
                      <FileThumbnail item={item} size="lg" />
                      <div className="min-w-0">
                        <div
                          className="text-[13.5px] font-medium leading-snug break-all line-clamp-2"
                          title={item.name}
                        >
                          {item.name}
                        </div>
                        <div
                          className="text-[11px] mt-1 tabular-nums truncate"
                          style={{ color: 'var(--text-muted)' }}
                        >
                          {formatBytes(item.size)} · {formatVaultDate(item.updated_at).slice(0, 10)}
                        </div>
                        {showOriginTag && subDir && (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              onOpenFolder(item.scope, subDir)
                            }}
                            className="mt-1 text-[10.5px] truncate max-w-full hover:underline cursor-pointer block"
                            style={{ color: 'var(--text-secondary)' }}
                          >
                            {subDir}
                          </button>
                        )}
                      </div>
                    </div>
                    <div
                      className="flex items-center justify-end gap-1 pt-2"
                      style={{ borderTop: '1px solid var(--border-subtle)' }}
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        onClick={() => handlePreviewFile(item)}
                        title="预览"
                        className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
                        style={{
                          background: 'var(--bg-elevated)',
                          color: 'var(--text-primary)',
                        }}
                      >
                        <Eye size={13} />
                      </button>
                      <a
                        href={item.url}
                        download={item.name}
                        title="下载"
                        className="p-1.5 rounded-lg no-underline sidebar-row pressable"
                        style={{
                          color: 'var(--text-secondary)',
                        }}
                      >
                        <Download size={13} />
                      </a>
                      <button
                        type="button"
                        onClick={() => onOpenMove(item)}
                        title="移动或重命名"
                        className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
                        style={{ color: 'var(--text-secondary)' }}
                      >
                        <FolderInput size={13} />
                      </button>
                      <button
                        type="button"
                        onClick={() => onRequestDeleteFile(item)}
                        title="删除文件"
                        className="p-1.5 rounded-lg sidebar-row pressable cursor-pointer"
                        style={{ color: 'var(--danger)' }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </section>
      )}
    </div>
  )
}
