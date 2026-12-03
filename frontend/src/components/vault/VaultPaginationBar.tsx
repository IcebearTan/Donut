import { ChevronLeft, ChevronRight } from 'lucide-react'
import type { VaultPaginationMeta } from '../../api/client'

interface Props {
  pagination: VaultPaginationMeta
  loading?: boolean
  onPageChange: (nextPage: number) => void
}

function buildPageSlots(current: number, total: number): Array<number | 'ellipsis'> {
  if (total <= 5) {
    return Array.from({ length: total }, (_, i) => i + 1)
  }
  const slots: Array<number | 'ellipsis'> = [1]
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)
  if (start > 2) slots.push('ellipsis')
  for (let p = start; p <= end; p++) slots.push(p)
  if (end < total - 1) slots.push('ellipsis')
  slots.push(total)
  return slots
}

export function VaultPaginationBar({ pagination, loading, onPageChange }: Props) {
  const { page, total_pages, total_files, has_prev, has_next } = pagination
  if (total_pages <= 1) return null

  const slots = buildPageSlots(page, total_pages)

  return (
    <nav
      aria-label="文件分页"
      data-testid="vault-pagination"
      className="pt-3 flex flex-col sm:flex-row items-center justify-between gap-2.5 select-none"
      style={{ borderTop: '1px solid var(--border-subtle)' }}
    >
      <div className="text-[12px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
        第 {page} / {total_pages} 页 · 共 {total_files} 个文件
      </div>

      <div className="flex items-center gap-1">
        <button
          type="button"
          disabled={!has_prev || loading}
          onClick={() => onPageChange(page - 1)}
          aria-label="上一页"
          className="inline-flex items-center gap-1 px-2.5 h-8 rounded-full text-xs font-medium sidebar-row pressable cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <ChevronLeft size={13} />
          <span className="hidden sm:inline">上一页</span>
        </button>

        {slots.map((slot, idx) =>
          slot === 'ellipsis' ? (
            <span
              key={`ellipsis-${idx}`}
              className="w-7 h-8 flex items-center justify-center text-xs"
              style={{ color: 'var(--text-muted)' }}
            >
              …
            </span>
          ) : (
            <button
              key={slot}
              type="button"
              disabled={loading}
              aria-current={slot === page ? 'page' : undefined}
              onClick={() => {
                if (slot !== page) onPageChange(slot)
              }}
              className="min-w-8 h-8 px-2 rounded-full text-xs font-medium tabular-nums pressable cursor-pointer transition-colors"
              style={
                slot === page
                  ? {
                      background: 'var(--accent)',
                      color: 'var(--accent-contrast)',
                    }
                  : {
                      background: 'transparent',
                      color: 'var(--text-secondary)',
                    }
              }
            >
              {slot}
            </button>
          ),
        )}

        <button
          type="button"
          disabled={!has_next || loading}
          onClick={() => onPageChange(page + 1)}
          aria-label="下一页"
          className="inline-flex items-center gap-1 px-2.5 h-8 rounded-full text-xs font-medium sidebar-row pressable cursor-pointer disabled:opacity-35 disabled:cursor-not-allowed"
          style={{
            background: 'var(--bg-surface)',
            border: '1px solid var(--border-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <span className="hidden sm:inline">下一页</span>
          <ChevronRight size={13} />
        </button>
      </div>
    </nav>
  )
}
