import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ChevronRight,
  FolderOpen,
  FolderPlus,
  LayoutGrid,
  List,
  Loader2,
  Search,
  Upload,
  X,
} from 'lucide-react'
import { api, type UserProfile, type VaultFileItem, type VaultFolderItem } from '../api/client'
import {
  DEFAULT_VAULT_PAGE_SIZE,
  parentDirOf,
  scopeDisplayLabel,
  useVaultData,
  type ActiveVaultDir,
  type VaultScope,
  type VaultTab,
} from '../hooks/useVaultData'
import { BACK_PRIORITY, useBackHandler } from '../utils/nativeBridge'
import { SlidingTabs } from './ui/SlidingTabs'
import { VaultItemsList, formatBytes, type VaultViewMode } from './vault/VaultItemsList'
import { DeleteConfirmModal, MoveFileModal, NewFolderModal } from './vault/VaultModals'
import { VaultPaginationBar } from './vault/VaultPaginationBar'

interface Props {
  user: UserProfile
  onChanged?: () => void
}

export function VaultView({ onChanged }: Props) {
  const [tab, setTab] = useState<VaultTab>('all')
  const [activeDir, setActiveDir] = useState<ActiveVaultDir | null>(null)
  const [viewMode, setViewMode] = useState<VaultViewMode>('list')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const scrollContainerRef = useRef<HTMLDivElement>(null)

  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const uploadInputRef = useRef<HTMLInputElement>(null)

  const [mkdirOpen, setMkdirOpen] = useState(false)
  const [newFolderName, setNewFolderName] = useState('')
  const [creatingFolder, setCreatingFolder] = useState(false)

  const [moveTarget, setMoveTarget] = useState<VaultFileItem | null>(null)
  const [moveScope, setMoveScope] = useState<VaultScope>('archive')
  const [moveDir, setMoveDir] = useState('')
  const [moveNewName, setMoveNewName] = useState('')
  const [moving, setMoving] = useState(false)

  const [confirmDeleteFile, setConfirmDeleteFile] = useState<VaultFileItem | null>(null)
  const [confirmDeleteFolder, setConfirmDeleteFolder] = useState<VaultFolderItem | null>(null)
  const [deleting, setDeleting] = useState(false)

  const {
    snapshot,
    initialLoading,
    syncing,
    searching,
    error,
    setError,
    revalidate,
  } = useVaultData(tab, activeDir, query, page, DEFAULT_VAULT_PAGE_SIZE)

  const trimmedQuery = query.trim()

  // Reset to page 1 when switching tab, directory, or search keyword
  useEffect(() => {
    setPage(1)
  }, [tab, activeDir?.scope, activeDir?.path, trimmedQuery])

  // Keep page synced if server clamps after deleting the last item on the final page
  useEffect(() => {
    if (snapshot && snapshot.pagination.page !== page) {
      setPage(snapshot.pagination.page)
    }
  }, [snapshot, page])

  function handlePageChange(nextPage: number) {
    setPage(nextPage)
    scrollContainerRef.current?.scrollTo({ top: 0, behavior: 'smooth' })
  }

  useBackHandler(
    Boolean(confirmDeleteFile || confirmDeleteFolder || moveTarget || mkdirOpen),
    () => {
      if (confirmDeleteFile) {
        if (!deleting) setConfirmDeleteFile(null)
        return true
      }
      if (confirmDeleteFolder) {
        if (!deleting) setConfirmDeleteFolder(null)
        return true
      }
      if (moveTarget) {
        if (!moving) setMoveTarget(null)
        return true
      }
      if (mkdirOpen) {
        if (!creatingFolder) setMkdirOpen(false)
        return true
      }
      return false
    },
    BACK_PRIORITY.MODAL,
  )

  useBackHandler(
    Boolean(trimmedQuery || activeDir?.path),
    () => {
      if (trimmedQuery) {
        setQuery('')
        return true
      }
      if (activeDir?.path) {
        const up = parentDirOf(activeDir.path)
        setActiveDir(up ? { scope: activeDir.scope, path: up } : null)
        return true
      }
      return false
    },
    BACK_PRIORITY.SUBVIEW,
  )

  const uploadTargetScope: VaultScope = activeDir
    ? activeDir.scope
    : tab === 'artifacts'
      ? 'artifacts'
      : 'inbox'
  const mkdirTargetScope: VaultScope = activeDir
    ? activeDir.scope
    : tab === 'all'
      ? 'archive'
      : tab
  const currentDirPath = activeDir?.path || ''

  const currentLocationLabel = activeDir?.path
    ? `${scopeDisplayLabel(activeDir.scope)} / ${activeDir.path}`
    : tab === 'all'
      ? '全部'
      : tab === 'artifacts'
        ? '近期生成'
        : '近期上传'

  function handleSwitchTab(nextTab: VaultTab) {
    setQuery('')
    setActiveDir(null)
    setTab(nextTab)
  }

  function handleOpenFolder(scope: VaultScope, path: string) {
    setQuery('')
    if (!path) {
      setActiveDir(null)
      return
    }
    setActiveDir({ scope, path })
  }

  function handleGoUp() {
    if (!activeDir?.path) return
    const up = parentDirOf(activeDir.path)
    setActiveDir(up ? { scope: activeDir.scope, path: up } : null)
  }

  async function handleUploadFiles(files: FileList | File[] | null) {
    if (!files || files.length === 0) return
    setUploading(true)
    setError(null)
    try {
      for (const f of Array.from(files).slice(0, 10)) {
        await api.uploadVaultFile(f, { scope: uploadTargetScope, dir: currentDirPath })
      }
      await revalidate()
      onChanged?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : '上传失败')
    } finally {
      setUploading(false)
      if (uploadInputRef.current) uploadInputRef.current.value = ''
    }
  }

  async function handleCreateFolder(e: React.FormEvent) {
    e.preventDefault()
    const clean = newFolderName.trim()
    if (!clean) return
    setCreatingFolder(true)
    setError(null)
    try {
      await api.createVaultFolder(mkdirTargetScope, currentDirPath, clean)
      setMkdirOpen(false)
      setNewFolderName('')
      await revalidate()
      onChanged?.()
    } catch (err) {
      setError(err instanceof Error ? err.message : '新建文件夹失败')
    } finally {
      setCreatingFolder(false)
    }
  }

  function openMoveModal(item: VaultFileItem) {
    setMoveTarget(item)
    setMoveScope(item.scope)
    setMoveDir(parentDirOf(item.path))
    setMoveNewName(item.name)
  }

  async function handleConfirmMove(e: React.FormEvent) {
    e.preventDefault()
    if (!moveTarget) return
    setMoving(true)
    setError(null)
    try {
      await api.moveVaultFile({
        from_scope: moveTarget.scope,
        from_path: moveTarget.path,
        to_scope: moveScope,
        to_dir: moveDir.trim(),
        new_name: moveNewName.trim() || moveTarget.name,
      })
      setMoveTarget(null)
      await revalidate()
      onChanged?.()
    } catch (err) {
      setError(err instanceof Error ? err.message : '移动或重命名失败')
    } finally {
      setMoving(false)
    }
  }

  async function handleConfirmDelete() {
    setDeleting(true)
    setError(null)
    try {
      if (confirmDeleteFile) {
        await api.deleteVaultFile(confirmDeleteFile.scope, confirmDeleteFile.path)
        setConfirmDeleteFile(null)
      } else if (confirmDeleteFolder) {
        await api.deleteVaultFolder(confirmDeleteFolder.scope, confirmDeleteFolder.path)
        setConfirmDeleteFolder(null)
      }
      await revalidate()
      onChanged?.()
    } catch (err) {
      setError(err instanceof Error ? err.message : '删除失败')
    } finally {
      setDeleting(false)
    }
  }

  const summary = snapshot?.summary
  const archiveCategories = summary?.archive_categories || []
  const counts = summary?.counts || { archive: 0, artifacts: 0, inbox: 0 }
  const folders = snapshot?.folders || []
  const files = snapshot?.files || []
  const pagination = snapshot?.pagination
  const breadcrumbs = snapshot?.breadcrumbs || [{ name: currentLocationLabel, scope: null, dir: '' }]

  const pageRangeLabel =
    pagination && pagination.total_pages > 1 && files.length > 0
      ? `第 ${(pagination.page - 1) * pagination.page_size + 1}–${(pagination.page - 1) * pagination.page_size + files.length} 项`
      : undefined

  return (
    <div
      ref={scrollContainerRef}
      data-testid="vault-page"
      className="chat-scroll flex-1 min-h-0 overflow-y-auto"
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragging(false)
      }}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        if (e.dataTransfer.files?.length) handleUploadFiles(e.dataTransfer.files)
      }}
    >
      <input
        ref={uploadInputRef}
        type="file"
        multiple
        className="hidden"
        onChange={(e) => handleUploadFiles(e.target.files)}
      />

      <div className="max-w-5xl mx-auto px-4 sm:px-8 pt-2 lg:pt-8 pb-16 space-y-4">
        {/* Row 1: Horizontal Scope Tabs (全部 / 近期生成 / 近期上传) + Desktop Actions */}
        <div className="flex items-center justify-between gap-3">
          <div className="flex-1 lg:flex-none">
            <SlidingTabs<VaultTab>
              layout="grid"
              rounded="2xl"
              size="sm"
              className="w-full lg:w-[320px]"
              buttonClassName="py-2 text-[13px]"
              ariaLabel="文件分类"
              value={tab}
              onChange={handleSwitchTab}
              items={[
                { id: 'all', label: '全部', testId: 'vault-tab-all' },
                { id: 'artifacts', label: '近期生成', testId: 'vault-tab-artifacts' },
                { id: 'inbox', label: '近期上传', testId: 'vault-tab-inbox' },
              ]}
            />
          </div>

          <div className="hidden lg:flex items-center gap-2 shrink-0">
            <button
              type="button"
              data-testid="vault-new-folder-btn"
              onClick={() => {
                setNewFolderName('')
                setMkdirOpen(true)
              }}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-[13px] font-medium sidebar-row pressable cursor-pointer"
              style={{
                background: 'var(--bg-surface)',
                border: '1px solid var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            >
              <FolderPlus size={14} />
              <span>新建文件夹</span>
            </button>
            <button
              type="button"
              disabled={uploading}
              onClick={() => uploadInputRef.current?.click()}
              data-testid="vault-page-upload-btn"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full text-[13px] font-medium pressable cursor-pointer disabled:opacity-50"
              style={{
                background: 'var(--accent)',
                color: 'var(--accent-contrast)',
                boxShadow: 'var(--shadow-sm)',
              }}
            >
              {uploading ? <Loader2 size={14} className="animate-spin" /> : <Upload size={14} />}
              <span>{uploading ? '上传中…' : '上传文件'}</span>
            </button>
          </div>
        </div>

        {/* Row 2: Clean Borderless Toolbar (Search + View Toggle + Mobile Quick Actions) */}
        <div className="flex items-center gap-2">
          <div
            className="flex items-center gap-2 px-3.5 h-9 rounded-full flex-1 min-w-0"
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
              placeholder="搜索文件或文件夹…"
              data-testid="vault-search-input"
              className="flex-1 min-w-0 bg-transparent outline-none text-[13px]"
              style={{ color: 'var(--text-primary)' }}
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                aria-label="清空搜索"
                className="cursor-pointer p-0.5"
                style={{ color: 'var(--text-muted)' }}
              >
                <X size={13} />
              </button>
            )}
          </div>

          <SlidingTabs<VaultViewMode>
            rounded="full"
            size="xs"
            bordered
            className="!p-0.5 shrink-0 h-9 items-center"
            buttonClassName="!p-1.5"
            ariaLabel="文件视图"
            value={viewMode}
            onChange={setViewMode}
            items={[
              { id: 'list', label: <span className="sr-only">列表</span>, icon: <List size={14} />, title: '列表视图' },
              { id: 'grid', label: <span className="sr-only">网格</span>, icon: <LayoutGrid size={14} />, title: '网格视图' },
            ]}
          />

          <button
            type="button"
            onClick={() => {
              setNewFolderName('')
              setMkdirOpen(true)
            }}
            title="新建文件夹"
            aria-label="新建文件夹"
            className="lg:hidden w-9 h-9 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer shrink-0"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid var(--border-subtle)',
              color: 'var(--text-secondary)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            <FolderPlus size={16} />
          </button>

          <button
            type="button"
            disabled={uploading}
            onClick={() => uploadInputRef.current?.click()}
            title="上传文件"
            aria-label="上传文件"
            className="lg:hidden w-9 h-9 rounded-full flex items-center justify-center pressable cursor-pointer shrink-0 disabled:opacity-50"
            style={{
              background: 'var(--accent)',
              color: 'var(--accent-contrast)',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            {uploading ? <Loader2 size={15} className="animate-spin" /> : <Upload size={15} />}
          </button>
        </div>

        {/* Row 3: Lightweight Inline Breadcrumb + Subtle Storage Meta (Zero Dark Box) */}
        <div className="flex items-center justify-between gap-2 px-0.5 min-h-[28px]">
          <div
            data-testid="vault-breadcrumbs"
            className="flex items-center gap-1 min-w-0 overflow-x-auto"
          >
            {trimmedQuery ? (
              <div className="flex items-center gap-1.5 text-[12.5px] font-medium" style={{ color: 'var(--text-secondary)' }}>
                <Search size={13} style={{ color: 'var(--text-muted)' }} />
                <span className="truncate">搜索「{trimmedQuery}」</span>
              </div>
            ) : (
              <>
                {activeDir?.path && (
                  <button
                    type="button"
                    onClick={handleGoUp}
                    title="返回上一级"
                    aria-label="返回上一级"
                    className="w-6 h-6 rounded-full flex items-center justify-center sidebar-row pressable cursor-pointer shrink-0 mr-0.5"
                    style={{
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-subtle)',
                      color: 'var(--text-secondary)',
                    }}
                  >
                    <ArrowLeft size={12} />
                  </button>
                )}
                {breadcrumbs.map((crumb, idx) => {
                  const isLast = idx === breadcrumbs.length - 1
                  return (
                    <div key={`${crumb.dir}:${idx}`} className="flex items-center gap-1 shrink-0">
                      {idx > 0 && (
                        <ChevronRight
                          size={12}
                          className="opacity-40 shrink-0"
                          style={{ color: 'var(--text-muted)' }}
                        />
                      )}
                      <button
                        type="button"
                        onClick={() =>
                          crumb.scope && crumb.dir
                            ? setActiveDir({ scope: crumb.scope, path: crumb.dir })
                            : setActiveDir(null)
                        }
                        className={`px-1.5 py-0.5 rounded-lg text-[12.5px] whitespace-nowrap cursor-pointer transition-colors ${
                          isLast ? 'font-semibold' : 'hover:underline'
                        }`}
                        style={{
                          color: isLast ? 'var(--text-primary)' : 'var(--text-muted)',
                        }}
                      >
                        {crumb.name}
                      </button>
                    </div>
                  )
                })}
              </>
            )}
          </div>

          <div
            className="flex items-center gap-1.5 text-[11.5px] tabular-nums shrink-0 select-none"
            style={{ color: 'var(--text-muted)' }}
          >
            {syncing && <Loader2 size={11.5} className="animate-spin opacity-60" />}
            {summary && (
              <span>
                {tab === 'all'
                  ? `${summary.total_files} 项 · ${formatBytes(summary.total_size)}`
                  : tab === 'artifacts'
                    ? `${counts.artifacts} 项生成`
                    : `${counts.inbox} 项上传`}
              </span>
            )}
          </div>
        </div>

        {/* Drag overlay hint */}
        {dragging && (
          <div
            className="rounded-2xl p-5 text-center text-sm font-medium border-2 border-dashed animate-msg-in"
            style={{
              borderColor: 'var(--accent)',
              background: 'var(--bg-surface)',
              color: 'var(--text-primary)',
            }}
          >
            松开即可上传到「{currentLocationLabel}」
          </div>
        )}

        {error && (
          <div
            className="px-4 py-3 rounded-2xl text-xs flex items-center justify-between gap-3"
            style={{
              background: 'var(--bg-surface)',
              border: '1px solid color-mix(in srgb, var(--danger) 35%, transparent)',
              color: 'var(--danger)',
            }}
          >
            <span className="min-w-0 truncate">{error}</span>
            <button
              type="button"
              onClick={() => void revalidate()}
              className="underline font-medium shrink-0 cursor-pointer"
            >
              重试
            </button>
          </div>
        )}

        {/* Main Content */}
        {initialLoading || searching ? (
          <div
            className="py-20 flex flex-col items-center justify-center gap-2.5 text-sm"
            style={{ color: 'var(--text-muted)' }}
          >
            <Loader2 size={20} className="animate-spin" />
            <span>{searching ? '正在搜索…' : '正在加载…'}</span>
          </div>
        ) : folders.length === 0 && files.length === 0 ? (
          <div
            className="py-16 px-6 text-center rounded-2xl space-y-2"
            style={{
              border: '1px dashed var(--border-subtle)',
              color: 'var(--text-muted)',
            }}
          >
            <FolderOpen size={26} className="mx-auto opacity-45" />
            <div className="text-[14.5px] font-medium" style={{ color: 'var(--text-primary)' }}>
              {trimmedQuery ? `未找到「${trimmedQuery}」相关内容` : '暂无文件'}
            </div>
            <p className="text-xs max-w-xs mx-auto leading-relaxed">
              {trimmedQuery
                ? '试试更短的关键词，或清空搜索查看全部目录'
                : '点击右上角上传文件或新建文件夹，也可以直接拖入文件'}
            </p>
          </div>
        ) : (
          <>
            <VaultItemsList
              folders={folders}
              files={files}
              totalFiles={pagination?.total_files}
              totalFolders={pagination?.total_folders}
              pageRangeLabel={pageRangeLabel}
              viewMode={viewMode}
              showOriginTag={Boolean(trimmedQuery || tab === 'all')}
              onOpenFolder={handleOpenFolder}
              onOpenMove={openMoveModal}
              onRequestDeleteFile={setConfirmDeleteFile}
              onRequestDeleteFolder={setConfirmDeleteFolder}
            />
            {pagination && (
              <VaultPaginationBar
                pagination={pagination}
                loading={syncing}
                onPageChange={handlePageChange}
              />
            )}
          </>
        )}
      </div>

      <NewFolderModal
        open={mkdirOpen}
        locationLabel={currentLocationLabel}
        value={newFolderName}
        creating={creatingFolder}
        onChange={setNewFolderName}
        onClose={() => setMkdirOpen(false)}
        onSubmit={handleCreateFolder}
      />

      <MoveFileModal
        target={moveTarget}
        moveScope={moveScope}
        moveDir={moveDir}
        moveNewName={moveNewName}
        moving={moving}
        archiveCategories={archiveCategories}
        onChangeScope={setMoveScope}
        onChangeDir={setMoveDir}
        onChangeName={setMoveNewName}
        onClose={() => setMoveTarget(null)}
        onSubmit={handleConfirmMove}
      />

      <DeleteConfirmModal
        file={confirmDeleteFile}
        folder={confirmDeleteFolder}
        deleting={deleting}
        onClose={() => {
          setConfirmDeleteFile(null)
          setConfirmDeleteFolder(null)
        }}
        onConfirm={handleConfirmDelete}
      />
    </div>
  )
}
