import { BatteryLow, BatteryWarning, Cookie, ExternalLink, Wallet } from 'lucide-react'
import type { ApiBalanceStatus } from '../api/client'

function formatCurrency(amount: number, currency: string): string {
  const symbol = currency === 'USD' ? '$' : '¥'
  return `${symbol}${amount.toFixed(2)}`
}

interface AlertProps {
  balance: ApiBalanceStatus
  assistantName: string
}

/**
 * Cute low-balance alert card rendered inside the Donut companion card
 * whenever DeepSeek API balance drops below threshold (default ¥5.00).
 */
export function ApiBalanceAlertCard({ balance, assistantName }: AlertProps) {
  if (!balance.is_low) return null

  const amountStr = formatCurrency(balance.total_balance, balance.currency)
  const thresholdStr = formatCurrency(balance.threshold, balance.currency).replace(/\.00$/, '')
  const isDepleted = !balance.is_available || balance.total_balance <= 0
  const isCritical =
    isDepleted ||
    (balance.currency === 'USD' ? balance.total_balance < 0.3 : balance.total_balance < 1.5)

  const title = isDepleted
    ? `${assistantName} 肚子饿扁啦`
    : isCritical
      ? '能量条见红啦，快撑不住咯'
      : '小零食快见底啦，求投喂'

  const body = isDepleted
    ? `DeepSeek 余额已见底（${amountStr}），再不投喂小零食就要暂停干活啦～`
    : isCritical
      ? `DeepSeek 还剩 ${amountStr}，随时可能干活干到一半睡着，趁现在赶紧充一点吧～`
      : `DeepSeek 还剩 ${amountStr}（低于 ${thresholdStr}），怕任务干着干着突然饿晕中断，有空顺手投喂一下呀～`

  const bgToken = isCritical ? 'var(--notion-rose-bg)' : 'var(--notion-amber-bg)'
  const textToken = isCritical ? 'var(--notion-rose-text)' : 'var(--notion-amber-text)'
  const accentToken = isCritical ? 'var(--notion-rose-accent)' : 'var(--notion-amber-accent)'

  return (
    <div
      data-testid="deepseek-low-balance-alert"
      className="p-3.5 rounded-2xl space-y-2.5 animate-msg-in"
      style={{
        background: bgToken,
        border: `1px solid color-mix(in srgb, ${accentToken} 24%, transparent)`,
      }}
    >
      <div className="flex items-start gap-2.5">
        <span
          className="w-8 h-8 rounded-xl flex items-center justify-center shrink-0 mt-0.5"
          style={{
            background: `color-mix(in srgb, ${accentToken} 16%, transparent)`,
            color: textToken,
          }}
        >
          {isDepleted ? (
            <BatteryWarning size={16} />
          ) : isCritical ? (
            <BatteryLow size={16} />
          ) : (
            <Cookie size={16} />
          )}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span
              className="text-[13px] font-semibold leading-snug"
              style={{ color: textToken }}
            >
              {title}
            </span>
            <span
              className="text-[11.5px] font-semibold tabular-nums px-1.5 py-0.5 rounded-md shrink-0"
              style={{
                background: `color-mix(in srgb, ${accentToken} 15%, transparent)`,
                color: textToken,
              }}
            >
              {amountStr}
            </span>
          </div>
          <p
            className="text-[12px] mt-1 leading-relaxed"
            style={{ color: 'var(--text-secondary)' }}
          >
            {body}
          </p>
        </div>
      </div>

      {balance.topup_url && (
        <a
          href={balance.topup_url}
          target="_blank"
          rel="noreferrer"
          className="w-full inline-flex items-center justify-center gap-1.5 px-3 py-1.5 rounded-xl text-[12px] font-medium no-underline pressable"
          style={{
            background: 'var(--bg-surface)',
            color: textToken,
            border: `1px solid color-mix(in srgb, ${accentToken} 22%, transparent)`,
            textDecoration: 'none',
          }}
        >
          <span>去 DeepSeek 投喂</span>
          <ExternalLink size={12} />
        </a>
      )}
    </div>
  )
}

/**
 * Quiet single-line balance hint at the bottom of Donut Card when balance is healthy.
 */
export function ApiBalanceQuietFooter({ balance }: { balance: ApiBalanceStatus }) {
  if (balance.is_low) return null
  const amountStr = formatCurrency(balance.total_balance, balance.currency)
  const thresholdStr = formatCurrency(balance.threshold, balance.currency).replace(/\.00$/, '')

  return (
    <div
      data-testid="deepseek-balance-footer"
      className="pt-2.5 flex items-center justify-between text-[11.5px]"
      style={{
        borderTop: '1px solid var(--border-subtle)',
        color: 'var(--text-muted)',
      }}
      title={`DeepSeek 余额低于 ${thresholdStr} 时会自动提醒`}
    >
      <span className="inline-flex items-center gap-1.5">
        <Wallet size={12} className="opacity-75" />
        <span>DeepSeek 余额</span>
      </span>
      <span className="tabular-nums font-medium" style={{ color: 'var(--text-secondary)' }}>
        {amountStr}
      </span>
    </div>
  )
}
