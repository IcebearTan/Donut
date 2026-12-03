import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'

export interface SlidingTabItem<T extends string> {
  id: T
  label: ReactNode
  icon?: ReactNode
}

interface Props<T extends string> {
  items: SlidingTabItem<T>[]
  value: T
  onChange: (next: T) => void
  size?: 'xs' | 'sm' | 'md'
  rounded?: 'xl' | '2xl' | 'full'
  layout?: 'inline' | 'grid'
  bordered?: boolean
  className?: string
  ariaLabel?: string
}

const ROUNDED_CLS = {
  xl: { track: 'rounded-xl', item: 'rounded-[10px]' },
  '2xl': { track: 'rounded-2xl', item: 'rounded-xl' },
  full: { track: 'rounded-full', item: 'rounded-full' },
}

const SIZE_CLS = {
  xs: 'px-2.5 py-1 text-xs gap-1',
  sm: 'px-3.5 py-1.5 text-[13px] gap-1.5',
  md: 'px-4 py-2 text-sm gap-2',
}

export function SlidingTabs<T extends string>({
  items,
  value,
  onChange,
  size = 'sm',
  rounded = '2xl',
  layout = 'inline',
  bordered = false,
  className = '',
  ariaLabel,
}: Props<T>) {
  const trackRef = useRef<HTMLDivElement>(null)
  const btnRefs = useRef<Record<string, HTMLButtonElement | null>>({})
  const [thumb, setThumb] = useState<{ left: number; width: number; ready: boolean; animated: boolean }>({
    left: 0,
    width: 0,
    ready: false,
    animated: false,
  })

  const measure = useCallback(
    (animate: boolean) => {
      const track = trackRef.current
      const btn = btnRefs.current[value]
      if (!track || !btn) return
      const tr = track.getBoundingClientRect()
      const br = btn.getBoundingClientRect()
      setThumb({
        left: br.left - tr.left,
        width: br.width,
        ready: true,
        animated: animate,
      })
    },
    [value],
  )

  useLayoutEffect(() => {
    measure(thumb.ready)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value, items.length])

  useEffect(() => {
    const onResize = () => measure(false)
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [measure])

  const r = ROUNDED_CLS[rounded]

  return (
    <div
      ref={trackRef}
      role="tablist"
      aria-label={ariaLabel}
      className={`relative p-1 select-none ${r.track} ${
        layout === 'grid' ? 'grid w-full' : 'inline-flex items-center'
      } ${className}`}
      style={{
        background: 'var(--bg-elevated)',
        border: bordered ? '1px solid var(--border-subtle)' : undefined,
        gridTemplateColumns: layout === 'grid' ? `repeat(${items.length}, minmax(0, 1fr))` : undefined,
      }}
    >
      {thumb.ready && (
        <span
          aria-hidden
          className={`sliding-tab-thumb ${thumb.animated ? 'sliding-tab-thumb--animated' : ''} ${r.item}`}
          style={{
            top: 4,
            bottom: 4,
            transform: `translate3d(${thumb.left}px, 0, 0)`,
            width: thumb.width,
            background: 'var(--bg-surface)',
            boxShadow: 'var(--shadow-sm)',
          }}
        />
      )}
      {items.map((item) => {
        const active = item.id === value
        return (
          <button
            key={item.id}
            ref={(el) => {
              btnRefs.current[item.id] = el
            }}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(item.id)}
            className={`relative z-10 inline-flex items-center justify-center font-medium whitespace-nowrap cursor-pointer transition-colors ${SIZE_CLS[size]} ${r.item}`}
            style={{ color: active ? 'var(--text-primary)' : 'var(--text-muted)' }}
          >
            {item.icon}
            <span>{item.label}</span>
          </button>
        )
      })}
    </div>
  )
}
