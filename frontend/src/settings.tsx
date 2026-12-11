// Accessibility & comfort settings, saved in localStorage and applied to <html>.
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

export interface Settings {
  textScale: number // 1 = 100%
  highContrast: boolean
  reduceMotion: boolean
  plainMode: boolean // no mole character, plain labels
}

const KEY = 'babel.settings.v1'

function defaults(): Settings {
  const prefersReduced = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  const prefersContrast = typeof window !== 'undefined' && window.matchMedia?.('(prefers-contrast: more)').matches
  return { textScale: 1, highContrast: !!prefersContrast, reduceMotion: !!prefersReduced, plainMode: false }
}

function load(): Settings {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) return { ...defaults(), ...JSON.parse(raw) }
  } catch {
    /* ignore */
  }
  return defaults()
}

const Ctx = createContext<{ settings: Settings; update: (s: Partial<Settings>) => void } | null>(null)

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<Settings>(load)

  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(settings))
    const root = document.documentElement
    root.style.fontSize = `${settings.textScale * 100}%`
    root.dataset.contrast = settings.highContrast ? 'high' : 'normal'
    root.dataset.motion = settings.reduceMotion ? 'reduced' : 'full'
    root.dataset.plain = settings.plainMode ? 'true' : 'false'
  }, [settings])

  return <Ctx.Provider value={{ settings, update: (s) => setSettings((old) => ({ ...old, ...s })) }}>{children}</Ctx.Provider>
}

export function useSettings() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useSettings outside SettingsProvider')
  return c
}

// Library-metaphor names, with plain equivalents for Plain mode.
const LABELS = {
  library: ['The Stacks', 'All items'],
  helpdesk: ['Help Desk', 'Search'],
  cart: ['Returns Cart', 'Inbox'],
  shelves: ['Shelves', 'Collections'],
  rooms: ['Reading Rooms', 'Projects'],
  starmap: ['Star Map', 'Map'],
  dusty: ['Dusty Shelf', 'Archive'],
  settings: ['Comfort settings', 'Settings'],
} as const

export type LabelKey = keyof typeof LABELS

export function useLabel() {
  const { settings } = useSettings()
  return (k: LabelKey) => LABELS[k][settings.plainMode ? 1 : 0]
}
