// Typed client for the Babel backend (proxied to http://127.0.0.1:8000 by Vite in dev).

export type Kind = 'image' | 'link' | 'text'

export interface Tag {
  tag: string
  by: 'auto' | 'user'
}

export interface Annotation {
  id: string
  body: string
  created_at: number
}

export interface ShelfRef {
  id: string
  name: string
  color: string
  icon: string
  added_by: string
}

export interface Item {
  id: string
  kind: Kind
  title: string
  description: string
  description_edited: boolean
  body_text: string
  url: string | null
  canonical_url: string | null
  source: string
  site_name: string | null
  author: string | null
  thumb_url: string | null
  image_url: string | null
  width: number | null
  height: number | null
  tags: Tag[]
  status: 'cart' | 'shelved'
  source_date: number | null
  created_at: number
  updated_at: number
  last_opened_at: number | null
  open_count: number
  annotations: Annotation[]
  shelves: ShelfRef[]
  alt_text: string
  display_title: string
  embedded: boolean
  image_text: ImageText | null
  /** On the Dusty Shelf since (epoch seconds); null = in the library as usual. */
  dusted_at: number | null
  dust: DustInfo | null
  dust_snooze_until: number | null
}

/** What packing a save for the Dusty Shelf did. `held` = originals put aside (can still come back). */
export interface DustInfo {
  held?: Partial<Record<'image_path' | 'thumb_path', string>>
  packed_from?: Partial<Record<'image_path' | 'thumb_path', string>>
  before_bytes?: number
  jacket_bytes?: number
  held_bytes?: number
  freed_bytes?: number
  cleared_at?: number | null
  /** Set after bringing back a save whose original was cleared: it stays small. */
  small_since?: number
}

export interface DustySuggestion {
  item: Item
  idle_days: number
  reasons: string[]
  frees_bytes: number
  score: number
}

export interface DustyOverview {
  items: (Item & { clear_after: number | null })[]
  count: number
  packed_bytes: number
  held_bytes: number
  freed_bytes: number
  clearable: { ids: string[]; bytes: number }
  media_bytes: number
  after_days: number
  grace_days: number
}

/** Text Babel read in a picture. `main` = the text is the point of the picture (a note, a slide). */
export interface ImageText {
  lines: string[]
  content: string[]
  headline: string | null
  main: boolean
  coverage: number
  words: number
}

export interface Shelf {
  id: string
  name: string
  description: string
  color: string
  icon: string
  auto_sort: number
  created_at: number
  item_count: number
  dusty_count: number
  cover_path: string | null
}

export interface ShelfSuggestion {
  shelf: Shelf
  similarity: number
  score: number
  suggested: boolean
}

export interface SaveResponse {
  item: Item
  duplicate: boolean
  possible_duplicate_of: string | null
  auto_shelved: { id: string; name: string }[]
  suggestions: ShelfSuggestion[]
}

export type Facet = 'kind' | 'source' | 'time'
export type Refine = Partial<Record<Facet, string>>

export interface HelpDeskResponse extends SearchResponse {
  turns: string[]
  refine: Refine
  question: { facet: Facet | 'detail'; text: string; options: { label: string; value: string }[] } | null
}

export interface Recommendation {
  item: Item
  score: number
  matched_via: string
  strength: 'strong' | 'possible' | 'weak'
}

export interface Room {
  id: string
  name: string
  brief: string
  created_at: number
  pinned_count: number
  cover_path: string | null
}

export interface RoomView extends Room {
  pinned_ids: string[]
  dismissed_ids: string[]
  pinned: Item[]
  recommendations: Recommendation[]
}

export interface ShelfIdea {
  name: string
  description: string
  cohesion: number
  items: Item[]
}

export interface SearchResult {
  item: Item
  score: number
  similarity: number
  matched_via: 'text' | 'image'
  reasons: string[]
}

export interface SearchResponse {
  query: string
  hints: { sources: string[]; kinds: string[]; time_label: string | null }
  results: SearchResult[]
  confidence: 'high' | 'medium' | 'low' | 'none'
}

export interface Star {
  id: string
  x: number // 0..1
  y: number // 0..1
  constellation: string | null
  title: string
  kind: Kind
  source: string
  thumb_url: string | null
  alt_text: string
  shelves: { id: string; name: string; color: string }[]
  tags: string[]
  created_at: number
  open_count: number
}

export interface Constellation {
  id: string
  name: string
  about: string[]
  named_by: 'shelf' | 'model' | 'kind'
  members: string[]
  lines: [string, string][]
  x: number
  y: number // top of the group, where the label goes
}

export interface StarMapData {
  stars: Star[]
  constellations: Constellation[]
  pairs: [string, string][]
  layout: 'tsne' | 'pca' | 'single' | 'empty'
}

export interface Health {
  ok: boolean
  embedder: { state: string; name: string | null; model?: string; device?: string; reason?: string; cross_modal: boolean | null }
  reindexing: { running: boolean; done: number; total: number }
  stats: { total: number; cart: number; images: number; links: number; notes: number; shelves: number; dusty: number }
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: init?.body instanceof FormData ? init?.headers : { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) {
    let msg = `Something went wrong (${res.status})`
    try {
      const body = await res.json()
      if (typeof body.detail === 'string') msg = body.detail
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, msg)
  }
  return res.json() as Promise<T>
}

const json = (method: string, body?: unknown): RequestInit => ({ method, body: body === undefined ? undefined : JSON.stringify(body) })

export interface ListParams {
  status?: string
  kind?: string
  source?: string
  shelf?: string
  tag?: string
  q?: string
  sort?: string
  limit?: number
  offset?: number
}

function qs(params: object): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const api = {
  health: () => req<Health>('/api/health'),
  items: (params: ListParams = {}) => req<{ total: number; items: Item[] }>(`/api/items${qs(params)}`),
  item: (id: string) => req<Item>(`/api/items/${id}`),
  addLink: (url: string, note?: string) => req<SaveResponse>('/api/items/link', json('POST', { url, note })),
  addText: (text: string, title?: string, note?: string) => req<SaveResponse>('/api/items/text', json('POST', { text, title, note })),
  upload: (files: File[], note?: string) => {
    const fd = new FormData()
    files.forEach((f) => fd.append('files', f))
    if (note) fd.append('note', note)
    return req<{ saved: SaveResponse[]; errors: { filename: string; error: string }[] }>('/api/items/upload', { method: 'POST', body: fd })
  },
  updateItem: (id: string, patch: { title?: string; description?: string; tags?: string[] }) =>
    req<Item>(`/api/items/${id}`, json('PATCH', patch)),
  deleteItem: (id: string) => req<{ ok: boolean }>(`/api/items/${id}`, json('DELETE')),
  restoreItem: (id: string) => req<Item>(`/api/items/${id}/restore`, json('POST')),
  markOpened: (id: string) => req<Item>(`/api/items/${id}/open`, json('POST')),
  addNote: (id: string, body: string) => req<Item>(`/api/items/${id}/annotations`, json('POST', { body })),
  deleteNote: (noteId: string) => req<Item>(`/api/annotations/${noteId}`, json('DELETE')),
  related: (id: string) => req<{ item: Item; similarity: number; near_duplicate: boolean }[]>(`/api/items/${id}/related`),
  suggestions: (id: string) => req<ShelfSuggestion[]>(`/api/items/${id}/shelf-suggestions`),
  search: (query: string, opts: { kind?: string; source?: string; shelf_id?: string; limit?: number } = {}) =>
    req<SearchResponse>('/api/search', json('POST', { query, ...opts })),
  helpDesk: (turns: string[], refine: Refine = {}, exclude: string[] = []) =>
    req<HelpDeskResponse>('/api/helpdesk', json('POST', { turns, refine, exclude })),
  starMap: () => req<StarMapData>('/api/starmap'),
  shelves: () => req<Shelf[]>('/api/shelves'),
  createShelf: (s: { name: string; description?: string; color?: string; icon?: string; auto_sort?: boolean }) =>
    req<Shelf>('/api/shelves', json('POST', s)),
  updateShelf: (id: string, s: Partial<{ name: string; description: string; color: string; icon: string; auto_sort: boolean }>) =>
    req<Shelf>(`/api/shelves/${id}`, json('PATCH', s)),
  cartSuggestions: () => req<{ item_id: string; shelf_id: string; shelf_name: string; score: number }[]>('/api/cart/suggestions'),
  shelfIdeas: () => req<ShelfIdea[]>('/api/shelf-ideas'),
  rooms: () => req<Room[]>('/api/rooms'),
  room: (id: string) => req<RoomView>(`/api/rooms/${id}`),
  createRoom: (name: string, brief: string) => req<Room>('/api/rooms', json('POST', { name, brief })),
  updateRoom: (id: string, patch: { name?: string; brief?: string }) => req<RoomView>(`/api/rooms/${id}`, json('PATCH', patch)),
  deleteRoom: (id: string) => req<{ ok: boolean }>(`/api/rooms/${id}`, json('DELETE')),
  roomFeedback: (id: string, itemId: string, feedback: 1 | -1) => req<RoomView>(`/api/rooms/${id}/items/${itemId}?feedback=${feedback}`, json('PUT')),
  roomClear: (id: string, itemId: string) => req<RoomView>(`/api/rooms/${id}/items/${itemId}`, json('DELETE')),
  deleteShelf: (id: string) => req<{ ok: boolean }>(`/api/shelves/${id}`, json('DELETE')),
  shelve: (shelfId: string, itemId: string, addedBy = 'user') =>
    req<Item>(`/api/shelves/${shelfId}/items/${itemId}?added_by=${addedBy}`, json('PUT')),
  unshelve: (shelfId: string, itemId: string) => req<Item>(`/api/shelves/${shelfId}/items/${itemId}`, json('DELETE')),
  // Dusty Shelf: Babel suggests, the person decides; dust/bringBack undo each other.
  dusty: () => req<DustyOverview>('/api/dusty'),
  dustySuggestions: (limit = 12) => req<DustySuggestion[]>(`/api/dusty/suggestions?limit=${limit}`),
  dust: (id: string) => req<{ item: Item }>(`/api/dusty/items/${id}`, json('PUT')),
  /** undo = true when taking back a move just made: it stays a suggestion instead of being snoozed. */
  bringBack: (id: string, undo = false) => req<Item>(`/api/dusty/items/${id}${undo ? '?snooze=false' : ''}`, json('DELETE')),
  keepOut: (id: string) => req<Item>(`/api/dusty/items/${id}/keep`, json('POST')),
  unkeep: (id: string) => req<Item>(`/api/dusty/items/${id}/keep`, json('DELETE')),
  /** ids omitted: clear what Babel suggests (past the grace period). */
  clearDust: (ids?: string[]) => req<{ cleared: string[]; freed_bytes: number }>('/api/dusty/clear', json('POST', { ids: ids ?? null })),
}
