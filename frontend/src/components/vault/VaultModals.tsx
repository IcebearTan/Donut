import { Loader2 } from 'lucide-react'
import type { VaultFileItem, VaultFolderItem } from '../../api/client'
import { SlidingTabs } from '../ui/SlidingTabs'
import { scopeDisplayLabel, type VaultScope } from '../../hooks/useVaultData'

export function NewFolderModal({
  open,
  locationLabel,
  value,
  creating,
  onChange,
  onClose,
  onSubmit,
}: {
  open: boolean
  locationLabel: string
  value: string
  creating: boolean
  onChange: (v: string) => void
  onClose: () => void
  onSubmit: (e: React.FormEvent) => void
}) {
  if (!open) return null
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/45 animate-backdrop-in"
      onClick={() => !creating && onClose()}
    >
      <form
        onSubmit={onSubmit}
        className="w-full max-w-sm rounded-2xl p-5 space-y-4 animate-modal-in"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-md)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="space-y-1">
          <h3 className="text-[16px] font-semibold">新建文件夹</h3>
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            位置：{locationLabel}
          </p>
        </div>
        <input
          autoFocus
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="输入文件夹名称（如：2026-12 或 报销材料）"
          className="w-full px-3.5 py-2.5 rounded-xl text-sm outline-none"
          style={{
            background: 'var(--bg-elevated)',
            color: 'var(--text-primary)',
            border: '1px solid var(--border-strong)',
          }}
        />
        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            disabled={creating}
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-[13.5px] font-medium sidebar-row pressable cursor-pointer"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
          >
            取消
          </button>
          <button
            type="submit"
            disabled={creating || !value.trim()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13.5px] font-medium pressable cursor-pointer disabled:opacity-50"
            style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
          >
            {creating && <Loader2 size={14} className="animate-spin" />}
            <span>创建</span>
          </button>
        </div>
      </form>
    </div>
  )
}

export function MoveFileModal({
  target,
  moveScope,
  moveDir,
  moveNewName,
  moving,
  archiveCategories,
  onChangeScope,
  onChangeDir,
  onChangeName,
  onClose,
  onSubmit,
}: {
  target: VaultFileItem | null
  moveScope: VaultScope
  moveDir: string
  moveNewName: string
  moving: boolean
  archiveCategories: Array<{ name: string; path: string }>
  onChangeScope: (sc: VaultScope) => void
  onChangeDir: (dir: string) => void
  onChangeName: (name: string) => void
  onClose: () => void
  onSubmit: (e: React.FormEvent) => void
}) {
  if (!target) return null
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/45 animate-backdrop-in"
      onClick={() => !moving && onClose()}
    >
      <form
        onSubmit={onSubmit}
        className="w-full max-w-md rounded-2xl p-5 space-y-4 animate-modal-in"
        style={{
          background: 'var(--bg-surface)',
          border: '1px solid var(--border-subtle)',
          boxShadow: 'var(--shadow-md)',
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="space-y-1">
          <h3 className="text-[16px] font-semibold">移动 / 重命名文件</h3>
          <p className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
            当前：{scopeDisplayLabel(target.scope)} / {target.path}
          </p>
        </div>

        <div className="space-y-3">
          <div className="space-y-1.5">
            <label className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
              目标分区
            </label>
            <SlidingTabs<VaultScope>
              variant="accent"
              layout="grid"
              rounded="xl"
              size="sm"
              buttonClassName="py-2 pressable"
              value={moveScope}
              onChange={(sc) => {
                onChangeScope(sc)
                if (sc !== 'archive') onChangeDir('')
              }}
              items={(['archive', 'artifacts', 'inbox'] as VaultScope[]).map((sc) => ({
                id: sc,
                label: scopeDisplayLabel(sc),
              }))}
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
              目标子目录（留空放根目录，不存在会自动创建）
            </label>
            <input
              value={moveDir}
              onChange={(e) => onChangeDir(e.target.value)}
              placeholder="例如：课程/毕业设计 或 invoices/2026-11"
              className="w-full px-3.5 py-2 rounded-xl text-sm outline-none"
              style={{
                background: 'var(--bg-elevated)',
                color: 'var(--text-primary)',
                border: '1px solid var(--border-subtle)',
              }}
            />
            {moveScope === 'archive' && archiveCategories.length > 0 && (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {archiveCategories.map((cat) => (
                  <button
                    key={cat.path}
                    type="button"
                    onClick={() => onChangeDir(cat.path)}
                    className="px-2 py-0.5 rounded-lg text-[11px] sidebar-row cursor-pointer"
                    style={{
                      background: moveDir === cat.path ? 'var(--accent)' : 'var(--bg-elevated)',
                      color:
                        moveDir === cat.path ? 'var(--accent-contrast)' : 'var(--text-secondary)',
                    }}
                  >
                    {cat.name}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="space-y-1.5">
            <label className="text-xs font-medium" style={{ color: 'var(--text-secondary)' }}>
              文件名
            </label>
            <input
              value={moveNewName}
              onChange={(e) => onChangeName(e.target.value)}
              className="w-full px-3.5 py-2 rounded-xl text-sm outline-none"
              style={{
                background: 'var(--bg-elevated)',
                color: 'var(--text-primary)',
                border: '1px solid var(--border-subtle)',
              }}
            />
          </div>
        </div>

        <div className="flex items-center justify-end gap-2 pt-1">
          <button
            type="button"
            disabled={moving}
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-[13.5px] font-medium sidebar-row pressable cursor-pointer"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
          >
            取消
          </button>
          <button
            type="submit"
            disabled={moving || !moveNewName.trim()}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13.5px] font-medium pressable cursor-pointer disabled:opacity-50"
            style={{ background: 'var(--accent)', color: 'var(--accent-contrast)' }}
          >
            {moving && <Loader2 size={14} className="animate-spin" />}
            <span>确认移动</span>
          </button>
        </div>
      </form>
    </div>
  )
}

export function DeleteConfirmModal({
  file,
  folder,
  deleting,
  onClose,
  onConfirm,
}: {
  file: VaultFileItem | null
  folder: VaultFolderItem | null
  deleting: boolean
  onClose: () => void
  onConfirm: () => void
}) {
  if (!file && !folder) return null
  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/45 animate-backdrop-in"
      onClick={() => !deleting && onClose()}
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
          <h3 className="text-[16px] font-semibold">
            {folder ? '删除这个空文件夹？' : '删除这个文件？'}
          </h3>
          <p className="text-[13.5px] leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            将永久删除「
            <span className="font-medium" style={{ color: 'var(--text-primary)' }}>
              {folder ? folder.name : file?.name}
            </span>
            」，删除后无法恢复。
          </p>
        </div>
        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            disabled={deleting}
            onClick={onClose}
            className="px-4 py-2 rounded-xl text-[13.5px] font-medium sidebar-row pressable cursor-pointer"
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)' }}
          >
            取消
          </button>
          <button
            type="button"
            disabled={deleting}
            onClick={onConfirm}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-[13.5px] font-medium pressable cursor-pointer disabled:opacity-50"
            style={{ background: 'var(--danger)', color: '#ffffff' }}
          >
            {deleting && <Loader2 size={14} className="animate-spin" />}
            <span>确认删除</span>
          </button>
        </div>
      </div>
    </div>
  )
}
