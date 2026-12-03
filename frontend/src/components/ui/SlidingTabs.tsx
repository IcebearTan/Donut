import { useCallback, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'

export interface SlidingTabOption<T extends string> {
  id: T
  label: ReactNode
  icon?: ReactNode
  badge?: ReactNode
  title?: string
  disabled?: boolean
  testId?: string
  activeBg?: string
  activeColor?: string
  inactiveColor?: string
}

interface ThumbRect {
  left: number
  top: number
  width: number
  height: number
}

function measureRelativeRect(container: HTMLElement, el: HTMLElement): ThumbRect {
  let left = 0
  let top = 0
  let node: HTMLElement | null = el
  while (node && node !== container) {
    left += node.offsetLeft
    top += node.offsetTop
    node = node.offsetParent as HTMLElement | null
  }
  return {
    left,
    top,
    width: el.offsetWidth,
    height: el.offsetHeight,
  }
}

export function useSlidingThumb<T extends string>(
  activeKey: T,
  options?: { scrollActiveIntoView?: boolean; layoutKey?: string | number },
) {
  const containerRef = useRef<HTMLDivElement>(null)
  const itemRefs = useRef<Map<T, HTMLElement>>(new Map())
  const [rect, setRect] = useState<ThumbRect | null>(null)
  const [animated, setAnimated] = useState(false)
  const hasMeasuredRef = useRef(false)
  const prevKeyRef = useRef<T>(activeKey)
  const scrollIntoView = Boolean(options?.scrollActiveIntoView)
  const layoutKey = options?.layoutKey

  const setItemRef = useCallback(
    (key: T) => (el: HTMLElement | null) => {
      if (el) itemRefs.current.set(key, el)
      else itemRefs.current.delete(key)
    },
    [],
  )

  const measure = useCallback(() => {
    const container = containerRef.current
    const activeEl = itemRefs.current.get(activeKey)
    if (!container || !activeEl) {
      setRect(null)
      return
    }
    const next = measureRelativeRect(container, activeEl)
    if (next.width === 0 || next.height === 0) return
    setRect((prev) =>
      prev &&
      prev.left === next.left &&
      prev.top === next.top &&
      prev.width === next.width &&
      prev.height === next.height
        ? prev
        : next,
    )
    if (!hasMeasuredRef.current) {
      hasMeasuredRef.current = true
      window.requestAnimationFrame(() => setAnimated(true))
    }
  }, [activeKey])

  useLayoutEffect(() => {
    measure()
    const container = containerRef.current
    const activeEl = itemRefs.current.get(activeKey)

    if (
      scrollIntoView &&
      prevKeyRef.current !== activeKey &&
      container &&
      activeEl &&
      container.scrollWidth > container.clientWidth + 2
    ) {
      activeEl.scrollIntoView({ behavior: 'smooth', inline: 'nearest', block: 'nearest' })
    }
    prevKeyRef.current = activeKey

    if (!container) return
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(measure) : null
    if (ro) {
      ro.observe(container)
      if (activeEl) ro.observe(activeEl)
    }
    window.addEventListener('resize', measure)
    return () => {
      ro?.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [activeKey, layoutKey, measure, scrollIntoView])

  const thumbStyle: CSSProperties = rect
    ? {
        transform: `translate3d(${rect.left}px, ${rect.top}px, 0)`,
        width: `${rect.width}px`,
        height: `${rect.height}px`,
        opacity: 1,
      }
    : { opacity: 0, width: 0, height: 0 }

  return { containerRef, setItemRef, thumbStyle, animated, ready: rect !== null }
}

const TRACK_ROUNDED: Record<'full' | '2xl' | 'xl' | 'lg', string> = {
  full: 'rounded-full',
  '2xl': 'rounded-2xl',
  xl: 'rounded-xl',
  lg: 'rounded-lg',
}

const THUMB_ROUNDED: Record<'full' | '2xl' | 'xl' | 'lg', string> = {
  full: 'rounded-full',
  '2xl': 'rounded-xl',
  xl: 'rounded-lg',
  lg: 'rounded-md',
}

const SIZE_PADDING: Record<'xs' | 'sm' | 'md', string> = {
  xs: 'px-2.5 py-1 text-[11px]',
  sm: 'px-2.5 py-1.5 text-xs',
  md: 'px-3 py-2 text-[13px]',
}

export interface SlidingTabsProps<T extends string> {
  items: Array<SlidingTabOption<T>>
  value: T
  onChange: (value: T) => void
  variant?: 'surface' | 'accent' | 'pill'
  layout?: 'inline' | 'grid' | 'scroll' | 'wrap'
  gridCols?: number
  rounded?: 'full' | '2xl' | 'xl' | 'lg'
  size?: 'xs' | 'sm' | 'md'
  bordered?: boolean
  thumbBorder?: boolean
  thumbShadow?: boolean
  subtleThumb?: boolean
  className?: string
  buttonClassName?: string
  role?: 'tablist' | 'radiogroup' | 'group'
  ariaLabel?: string
  testId?: string
}

export function SlidingTabs<T extends string>({
  items,
  value,
  onChange,
  variant = 'surface',
  layout = 'inline',
  gridCols,
  rounded = 'xl',
  size = 'sm',
  bordered = false,
  thumbBorder = false,
  thumbShadow,
  subtleThumb = false,
  className = '',
  buttonClassName = '',
  role = 'tablist',
  ariaLabel,
  testId,
}: SlidingTabsProps<T>) {
  const layoutKey = items.map((item) => item.id).join('|')
  const { containerRef, setItemRef, thumbStyle, animated } = useSlidingThumb(value, {
    scrollActiveIntoView: layout === 'scroll',
    layoutKey,
  })

  const activeOption = items.find((item) => item.id === value)
  const isBareTrack = variant === 'pill'

  const defaultThumbBg =
    variant === 'surface'
      ? 'var(--bg-surface)'
      : subtleThumb
        ? 'var(--bg-elevated)'
        : 'var(--accent)'

  const defaultActiveColor =
    variant === 'surface' || subtleThumb ? 'var(--text-primary)' : 'var(--accent-contrast)'

  const defaultInactiveColor =
    variant === 'pill' ? 'var(--text-secondary)' : 'var(--text-muted)'

  const showShadow = thumbShadow ?? variant === 'surface'

  const layoutClass =
    layout === 'grid'
      ? 'grid gap-1'
      : layout === 'scroll'
        ? 'flex items-center gap-1 overflow-x-auto'
        : layout === 'wrap'
          ? 'flex flex-wrap items-center gap-1'
          : 'inline-flex items-center gap-0.5'

  const trackClass = isBareTrack
    ? `relative ${layoutClass} ${className}`
    : `relative p-1 ${TRACK_ROUNDED[rounded]} ${layoutClass} ${className}`

  const thumbRadiusClass = isBareTrack ? TRACK_ROUNDED[rounded] : THUMB_ROUNDED[rounded]

  const itemRole = role === 'tablist' ? 'tab' : role === 'radiogroup' ? 'radio' : undefined

  return (
    <div
      ref={containerRef}
      role={role}
      aria-label={ariaLabel}
      data-testid={testId}
      className={trackClass}
      style={{
        ...(isBareTrack
          ? {}
          : {
              background: 'var(--bg-elevated)',
              border: bordered ? '1px solid var(--border-subtle)' : undefined,
            }),
        ...(layout === 'grid'
          ? { gridTemplateColumns: `repeat(${gridCols ?? Math.max(1, items.length)}, minmax(0, 1fr))` }
          : {}),
      }}
    >
      <span
        aria-hidden="true"
        className={`sliding-tab-thumb ${animated ? 'sliding-tab-thumb--animated' : ''} ${thumbRadiusClass}`}
        style={{
          ...thumbStyle,
          background: activeOption?.activeBg ?? defaultThumbBg,
          border: thumbBorder ? '1px solid var(--border-subtle)' : undefined,
          boxShadow: showShadow ? 'var(--shadow-sm)' : undefined,
        }}
      />

      {items.map((opt) => {
        const active = opt.id === value
        return (
          <button
            key={opt.id}
            ref={setItemRef(opt.id)}
            type="button"
            role={itemRole}
            aria-selected={role === 'tablist' ? active : undefined}
            aria-checked={role === 'radiogroup' ? active : undefined}
            aria-pressed={role === 'group' ? active : undefined}
            data-testid={opt.testId}
            data-active={active ? 'true' : 'false'}
            title={opt.title}
            disabled={opt.disabled}
            onClick={() => onChange(opt.id)}
            className={`relative z-[1] inline-flex items-center justify-center gap-1.5 font-medium whitespace-nowrap shrink-0 cursor-pointer transition-colors duration-150 disabled:opacity-45 disabled:cursor-not-allowed ${thumbRadiusClass} ${SIZE_PADDING[size]} ${buttonClassName}`}
            style={{
              color: active
                ? opt.activeColor ?? defaultActiveColor
                : opt.inactiveColor ?? defaultInactiveColor,
            }}
          >
            {opt.icon}
            <span>{opt.label}</span>
            {opt.badge}
          </button>
        )
      })}
    </div>
  )
}
