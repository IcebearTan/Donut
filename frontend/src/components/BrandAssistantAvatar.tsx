import type { CSSProperties } from 'react'
import type { UserProfile } from '../api/client'
import { EDITION_CONFIG, IS_WILL } from '../edition'

interface BrandAvatarProps {
  className?: string
  style?: CSSProperties
  animated?: boolean
  label?: string
}

/**
 * Transparent-background animated brand avatar for the default assistant appearance.
 * - Donut: translucent floating chocolate donut with twinkling pastel sprinkles.
 * - Will:  translucent floating botanical "w." capsule emblem with softly pulsing gold dot.
 */
export function BrandAssistantAvatar({
  className = 'w-10 h-10',
  style,
  animated = true,
  label,
}: BrandAvatarProps) {
  const aria = label ?? EDITION_CONFIG.brandName

  if (IS_WILL) {
    return (
      <svg
        viewBox="0 0 120 120"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        role="img"
        aria-label={aria}
        className={`${animated ? 'assistant-avatar-float' : ''} ${className}`}
        style={style}
      >
        <g
          fill="none"
          stroke="#518266"
          strokeWidth="15"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M18 42 L31 79" />
          <path d="M31 79 L46 53" />
          <path d="M46 53 L61 79" />
          <path d="M61 79 L74 42" />
        </g>
        <circle
          cx="97"
          cy="78"
          r="9.5"
          fill="#E3BE55"
          className={animated ? 'will-dot-pulse' : undefined}
        />
      </svg>
    )
  }

  return (
    <svg
      viewBox="0 0 160 160"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label={aria}
      className={`${animated ? 'assistant-avatar-float' : ''} ${className}`}
      style={style}
    >
      {/* Pure transparent backdrop with golden biscuit rim & dark chocolate glaze */}
      <circle cx="80" cy="80" r="60" fill="#d79e6d" />
      <circle cx="80" cy="80" r="55.5" fill="#221e1c" />
      {/* Glossy chocolate highlight arc */}
      <path
        d="M 45.5 60.2 A 39.5 39.5 0 0 1 77.2 40.6"
        stroke="#57514c"
        strokeWidth="4.8"
        strokeLinecap="round"
      />
      {/* Transparent donut hole via mask-free neutral cutout ring + subtle inner crust */}
      <circle cx="80" cy="80" r="22.5" fill="#d79e6d" />
      <circle cx="80" cy="80" r="19.5" fill="var(--bg-surface, #ffffff)" fillOpacity="0.92" />
      {/* Pastel sprinkles with subtle twinkle */}
      <circle
        cx="67"
        cy="43"
        r="4.5"
        fill="#f6d992"
        className={animated ? 'donut-twinkle-1' : undefined}
      />
      <circle
        cx="116"
        cy="57"
        r="4.5"
        fill="#f2b88c"
        className={animated ? 'donut-twinkle-2' : undefined}
      />
      <circle
        cx="43"
        cy="93"
        r="4.2"
        fill="#eea9b8"
        className={animated ? 'donut-twinkle-3' : undefined}
      />
      <circle
        cx="103"
        cy="114"
        r="4.5"
        fill="#a9ceb6"
        className={animated ? 'donut-twinkle-1' : undefined}
      />
    </svg>
  )
}

export function AssistantAvatar({
  avatarUrl,
  sizeClass = 'w-10 h-10',
  animated = true,
  label,
}: {
  avatarUrl?: string | null
  sizeClass?: string
  animated?: boolean
  label?: string
}) {
  if (avatarUrl) {
    return (
      <img
        src={avatarUrl}
        alt={label ?? EDITION_CONFIG.brandName}
        className={`${sizeClass} rounded-full object-cover shrink-0 select-none`}
      />
    )
  }
  return <BrandAssistantAvatar className={`${sizeClass} shrink-0 select-none`} animated={animated} label={label} />
}

export function UserAvatar({
  user,
  sizeClass = 'w-10 h-10',
  textClass = 'text-xl',
  style,
}: {
  user: Pick<UserProfile, 'display_name' | 'avatar_emoji' | 'avatar_url'>
  sizeClass?: string
  textClass?: string
  style?: CSSProperties
}) {
  if (user.avatar_url) {
    return (
      <img
        src={user.avatar_url}
        alt={user.display_name}
        className={`${sizeClass} rounded-full object-cover shrink-0 select-none`}
        style={style}
      />
    )
  }
  return (
    <span
      className={`${sizeClass} rounded-full flex items-center justify-center ${textClass} shrink-0 select-none`}
      style={style}
    >
      {user.avatar_emoji}
    </span>
  )
}
