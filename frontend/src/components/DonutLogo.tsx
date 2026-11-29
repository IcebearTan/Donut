import type { CSSProperties } from 'react'

interface DonutLogoProps {
  className?: string
  style?: CSSProperties
  label?: string
}

/**
 * Inline vector version of the Donut brand emblem (matches /icons/icon-192.png).
 * Renders synchronously on frame 0 with zero network request or image decode flash.
 */
export function DonutLogo({ className, style, label = 'Donut' }: DonutLogoProps) {
  return (
    <svg
      viewBox="0 0 192 192"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label={label}
      className={className ? `overflow-hidden ${className}` : 'overflow-hidden'}
      style={style}
    >
      <rect width="192" height="192" fill="#f9f7f2" />
      <circle cx="96" cy="96" r="70" fill="#f2ece2" />
      <circle cx="96" cy="96" r="58" fill="#d79e6d" />
      <circle cx="96" cy="96" r="54.5" fill="#221e1c" />
      <path
        d="M 61.8 76.2 A 39.5 39.5 0 0 1 93.2 56.6"
        stroke="#4f4945"
        strokeWidth="4.8"
        strokeLinecap="round"
      />
      <circle cx="96" cy="96" r="20.5" fill="#f2ece2" />
      <circle cx="83" cy="59" r="4.2" fill="#f6d992" />
      <circle cx="131" cy="73" r="4.2" fill="#f2b88c" />
      <circle cx="59" cy="109" r="4" fill="#eea9b8" />
      <circle cx="118" cy="129" r="4" fill="#a9ceb6" />
    </svg>
  )
}
