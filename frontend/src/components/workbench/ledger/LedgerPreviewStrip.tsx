import { X } from 'lucide-react'
import type { LedgerDraftItem } from '../../../api/client'
import { LedgerTag } from './LedgerUi'
import { dayLabel, signedMoney } from './ledgerMeta'

export type LedgerPreviewItem = LedgerDraftItem & { duplicate?: boolean }

/**
 * Confirmation list shown BEFORE anything is saved.
 * Renders PII-stripped date / signed amount / category / merchant / payment method / short note.
 */
export function LedgerPreviewStrip({
  items,
  masked,
  limit,
  onRemove,
}: {
  items: LedgerPreviewItem[]
  masked: boolean
  /** Show only the first N rows (bill imports can contain thousands). */
  limit?: number
  onRemove?: (index: number) => void
}) {
  const shown = typeof limit === 'number' ? items.slice(0, limit) : items
  const hiddenCount = items.length - shown.length
  return (
    <div
      data-testid="ledger-preview-strip"
      className="rounded-2xl overflow-hidden animate-msg-in"
      style={{ background: 'var(--bg-sidebar)', border: '1px solid var(--border-subtle)' }}
    >
      <div className="space-y-0.5 px-3 pt-2.5 pb-1.5">
        <div className="text-xs font-medium">识别结果 · {items.length} 笔</div>
        <div className="text-[11.5px]" style={{ color: 'var(--text-muted)' }}>
          自动区分收支与分类，单号、手机号与卡号已自动剔除。
        </div>
      </div>

      <div className="max-h-64 overflow-y-auto">
        {shown.map((item, index) => {
          const isIncome = item.entry_type === 'income'
          const detailParts = [item.payment_method, item.note && item.note !== '截图识别' ? item.note : ''].filter(Boolean)
          return (
            <div
              key={`${item.occurred_date}-${item.entry_type || 'expense'}-${item.amount}-${item.merchant}-${index}`}
              className="grid grid-cols-[3.1rem_5.25rem_auto_minmax(0,1fr)_auto] items-center gap-2 px-3 py-2 text-xs"
              style={{ borderTop: '1px solid var(--border-subtle)', opacity: item.duplicate ? 0.5 : 1 }}
            >
              <span className="tabular-nums shrink-0" title={item.occurred_date} style={{ color: 'var(--text-secondary)' }}>
                {dayLabel(item.occurred_date)}
              </span>
              <span
                className="text-right tabular-nums font-medium shrink-0"
                style={isIncome ? { color: 'var(--success)' } : undefined}
              >
                {signedMoney(item.amount, item.entry_type, masked)}
              </span>
              <div className="flex items-center gap-1 shrink-0">
                {isIncome && (
                  <span
                    className="px-1.5 py-0.5 rounded-full text-[10px] font-medium"
                    style={{ background: 'rgba(22,163,74,0.12)', color: 'var(--success)' }}
                  >
                    收
                  </span>
                )}
                <LedgerTag>{item.category}</LedgerTag>
              </div>
              <div className="min-w-0">
                <div className="truncate" title={item.merchant || undefined}>
                  {item.merchant || (isIncome ? '收入项' : '未识别到商户')}
                  {item.duplicate && <span style={{ color: 'var(--text-muted)' }}> · 已入账</span>}
                </div>
                {detailParts.length > 0 && (
                  <div className="truncate text-[11px]" style={{ color: 'var(--text-muted)' }}>
                    {detailParts.join(' · ')}
                  </div>
                )}
              </div>
              {onRemove && (
                <button
                  type="button"
                  aria-label="移除这一笔"
                  onClick={() => onRemove(index)}
                  className="p-1 rounded-lg sidebar-row cursor-pointer"
                  style={{ color: 'var(--text-muted)' }}
                >
                  <X size={13} />
                </button>
              )}
            </div>
          )
        })}
      </div>

      {hiddenCount > 0 && (
        <div className="px-3 py-2 text-[11.5px]" style={{ borderTop: '1px solid var(--border-subtle)', color: 'var(--text-muted)' }}>
          仅显示前 {shown.length} 笔，其余 {hiddenCount} 笔导入后可在账目列表中查看。
        </div>
      )}
    </div>
  )
}
