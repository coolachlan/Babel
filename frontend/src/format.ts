import type { Item } from './api'

const SOURCE_LABELS: Record<string, string> = {
  instagram: 'Instagram',
  tiktok: 'TikTok',
  pinterest: 'Pinterest',
  youtube: 'YouTube',
  x: 'X / Twitter',
  reddit: 'Reddit',
  artstation: 'ArtStation',
  tumblr: 'Tumblr',
  threads: 'Threads',
  facebook: 'Facebook',
  spotify: 'Spotify',
  github: 'GitHub',
  wikipedia: 'Wikipedia',
  'google-photos': 'Google Photos',
  web: 'Website',
  upload: 'Upload',
  screenshot: 'Screenshot',
  note: 'Note',
}

export function sourceLabel(item: Pick<Item, 'source' | 'site_name'>): string {
  if (item.source === 'web' && item.site_name) return item.site_name
  return SOURCE_LABELS[item.source] ?? item.source
}

export const KIND_LABELS = { image: 'Image', link: 'Link', text: 'Note' } as const
export const KIND_ICONS = { image: 'image', link: 'link', text: 'note' } as const

export function relativeDate(epochSeconds: number): string {
  const diff = Date.now() / 1000 - epochSeconds
  const day = 86400
  if (diff < 60) return 'just now'
  if (diff < 3600) return `${Math.round(diff / 60)} min ago`
  if (diff < day) return `${Math.round(diff / 3600)} h ago`
  if (diff < 2 * day) return 'yesterday'
  if (diff < 14 * day) return `${Math.round(diff / day)} days ago`
  if (diff < 60 * day) return `${Math.round(diff / (7 * day))} weeks ago`
  return new Date(epochSeconds * 1000).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}

export function fullDate(epochSeconds: number): string {
  return new Date(epochSeconds * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} bytes`
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`
  return `${(n / (1024 * 1024)).toFixed(n < 10 * 1024 * 1024 ? 1 : 0)} MB`
}

export function shortDate(epochSeconds: number): string {
  return new Date(epochSeconds * 1000).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

export function displayTitle(item: Item): string {
  return item.display_title || item.title || item.url || 'Untitled'
}
