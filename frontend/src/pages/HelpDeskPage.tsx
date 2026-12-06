// Phase 1 Help Desk: semantic search with Babel. (Phase 2 adds clarifying follow-ups and voice.)
import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { api, type SearchResponse } from '../api'
import { ItemCard } from '../components/ItemCard'
import { MoleSays, type Mood } from '../components/Mole'
import { useLabel } from '../settings'

const EXAMPLES = [
  'the reel where someone sews a fish onto a purple shirt',
  'government internship in DC',
  'a photo of the night sky',
  'japanese fish dinner idea',
  'something cozy I pinned for my room',
]

function moleLine(r: SearchResponse | undefined, loading: boolean): [Mood, string] {
  if (loading) return ['thinking', 'Let me check the stacks…']
  if (!r) return ['idle', 'Hello! Describe what you’re looking for, as vaguely as you like. I’ll find the closest matches.']
  if (r.confidence === 'none') return ['unsure', 'I couldn’t find anything yet. Is the library empty?']
  const hint = [r.hints.sources.length ? `from ${r.hints.sources.join(' or ')}` : '', r.hints.time_label ? `around ${r.hints.time_label}` : '']
    .filter(Boolean)
    .join(', ')
  const noted = hint ? ` (I paid extra attention to things ${hint}.)` : ''
  if (r.confidence === 'high') return ['happy', `I think this is the one!${noted}`]
  if (r.confidence === 'medium') return ['happy', `Here’s my best guess, with a few close alternatives.${noted}`]
  return ['unsure', `I couldn’t find an exact match, but these are the closest things on the shelves.${noted}`]
}

export function HelpDeskPage() {
  const label = useLabel()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const [draft, setDraft] = useState(q)
  useEffect(() => setDraft(q), [q])

  const search = useQuery({ queryKey: ['search', q], queryFn: () => api.search(q, { limit: 12 }), enabled: !!q })
  const [mood, line] = moleLine(search.data, search.isFetching)

  return (
    <section>
      <div className="page-head">
        <h1>{label('helpdesk')}</h1>
        <p className="page-sub">Search by meaning, not exact words. Pictures included.</p>
      </div>

      <MoleSays mood={mood} size={110}>
        {line}
      </MoleSays>

      <form
        className="desk-search"
        role="search"
        onSubmit={(e) => {
          e.preventDefault()
          if (draft.trim()) setParams({ q: draft.trim() })
        }}
      >
        <label htmlFor="desk-q" className="visually-hidden">
          Describe what you're looking for
        </label>
        <textarea
          id="desk-q"
          rows={2}
          value={draft}
          placeholder="e.g. “a TikTok edit of a 2000s pop star in court, electronic grunge music”"
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              if (draft.trim()) setParams({ q: draft.trim() })
            }
          }}
        />
        <button className="btn btn--primary" type="submit">
          Find it
        </button>
      </form>

      {!q && (
        <div className="examples">
          <span>Try:</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} className="chip" onClick={() => setParams({ q: ex })}>
              {ex}
            </button>
          ))}
        </div>
      )}

      {search.isError && <p className="error">{(search.error as Error).message}</p>}

      {search.data && search.data.results.length > 0 && (
        <>
          <h2 className="section-title">{search.data.confidence === 'low' ? 'Closest matches' : 'Results'}</h2>
          <div className="grid">
            {search.data.results.map((r, i) => (
              <div key={r.item.id} className={i === 0 && search.data!.confidence === 'high' ? 'best-match' : ''}>
                {i === 0 && search.data!.confidence === 'high' && <span className="best-match__label">Best match</span>}
                <ItemCard item={r.item} reasons={r.reasons} />
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
