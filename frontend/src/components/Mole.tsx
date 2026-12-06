// Babel the mole librarian. Pure SVG + CSS, so it stays crisp at any text size.
// Hidden entirely in Plain mode; animations stop when motion is reduced.
import type { ReactNode } from 'react'
import { useSettings } from '../settings'

export type Mood = 'idle' | 'thinking' | 'happy' | 'unsure'

export function Mole({ mood = 'idle', size = 120 }: { mood?: Mood; size?: number }) {
  const mouth =
    mood === 'happy' ? 'M88 132 Q100 144 112 132' : mood === 'unsure' ? 'M90 136 Q100 131 110 137' : 'M91 134 Q100 139 109 134'
  return (
    <svg
      className={`mole mole--${mood}`}
      width={size}
      height={size}
      viewBox="0 0 200 200"
      role="img"
      aria-label="Babel the mole librarian"
    >
      <g className="mole__body">
        {/* cardigan */}
        <path d="M40 200 Q42 150 100 146 Q158 150 160 200 Z" fill="var(--mole-cardigan)" />
        <path d="M100 150 L88 200 M100 150 L112 200" stroke="var(--mole-cardigan-dark)" strokeWidth="4" />
        <circle cx="100" cy="172" r="3" fill="var(--brass)" />
        <circle cx="100" cy="188" r="3" fill="var(--brass)" />
        {/* head */}
        <ellipse cx="62" cy="62" rx="12" ry="10" fill="var(--mole-fur-dark)" />
        <ellipse cx="138" cy="62" rx="12" ry="10" fill="var(--mole-fur-dark)" />
        <ellipse cx="100" cy="100" rx="56" ry="54" fill="var(--mole-fur)" />
        <ellipse cx="100" cy="124" rx="32" ry="24" fill="var(--mole-muzzle)" />
        {/* eyes behind round spectacles */}
        <g className="mole__eyes">
          <ellipse cx="80" cy="96" rx="4.5" ry="5" fill="#1d1410" />
          <ellipse cx="120" cy="96" rx="4.5" ry="5" fill="#1d1410" />
        </g>
        <circle cx="80" cy="96" r="15" fill="rgba(255,255,255,0.18)" stroke="var(--brass)" strokeWidth="3.5" />
        <circle cx="120" cy="96" r="15" fill="rgba(255,255,255,0.18)" stroke="var(--brass)" strokeWidth="3.5" />
        <path d="M95 96 Q100 92 105 96" stroke="var(--brass)" strokeWidth="3" fill="none" />
        {/* nose + mouth */}
        <ellipse cx="100" cy="116" rx="11" ry="8" fill="var(--mole-nose)" />
        <ellipse cx="97" cy="113" rx="3" ry="2" fill="rgba(255,255,255,0.6)" />
        <path d={mouth} stroke="#3a2a22" strokeWidth="3" fill="none" strokeLinecap="round" />
        {/* paws holding a little book */}
        <rect x="74" y="150" width="52" height="30" rx="3" fill="var(--burgundy)" transform="rotate(-6 100 165)" />
        <rect x="78" y="153" width="44" height="3" fill="var(--brass)" transform="rotate(-6 100 165)" />
        <ellipse cx="72" cy="166" rx="11" ry="9" fill="var(--mole-paw)" />
        <ellipse cx="128" cy="160" rx="11" ry="9" fill="var(--mole-paw)" />
      </g>
      {mood === 'thinking' && (
        <g className="mole__dots" fill="var(--ink-soft)">
          <circle cx="160" cy="40" r="5" />
          <circle cx="174" cy="28" r="6" />
          <circle cx="190" cy="14" r="7" />
        </g>
      )}
    </svg>
  )
}

/** Babel says something. In Plain mode it's just a calm text panel with no character. */
export function MoleSays({ mood = 'idle', children, size = 96 }: { mood?: Mood; children: ReactNode; size?: number }) {
  const { settings } = useSettings()
  if (settings.plainMode) {
    return (
      <div className="plain-note" role="status">
        {children}
      </div>
    )
  }
  return (
    <div className="mole-says" role="status">
      <Mole mood={mood} size={size} />
      <div className="bubble">{children}</div>
    </div>
  )
}
