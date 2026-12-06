import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { ItemGrid } from '../components/ItemCard'
import { MoleSays } from '../components/Mole'
import { useLabel } from '../settings'

const SOURCES = ['instagram', 'tiktok', 'pinterest', 'youtube', 'x', 'reddit', 'artstation', 'web', 'upload', 'screenshot', 'note']

export function LibraryPage() {
  const label = useLabel()
  const [params, setParams] = useSearchParams()
  const [filterText, setFilterText] = useState(params.get('q') ?? '')
  const kind = params.get('kind') ?? ''
  const source = params.get('source') ?? ''
  const shelf = params.get('shelf') ?? ''
  const tag = params.get('tag') ?? ''
  const sort = params.get('sort') ?? 'newest'

  const set = (k: string, v: string) => {
    const p = new URLSearchParams(params)
    if (v) p.set(k, v)
    else p.delete(k)
    setParams(p, { replace: true })
  }

  const shelves = useQuery({ queryKey: ['shelves'], queryFn: api.shelves })
  const items = useQuery({
    queryKey: ['items', { kind, source, shelf, tag, sort, q: params.get('q') }],
    queryFn: () => api.items({ kind, source, shelf, tag, sort, q: params.get('q') ?? undefined, limit: 200 }),
  })

  return (
    <section>
      <div className="page-head">
        <h1>{label('library')}</h1>
        <p className="page-sub">Everything you’ve saved, all in one place.</p>
      </div>

      <form
        className="filters"
        aria-label="Filter the library"
        onSubmit={(e) => {
          e.preventDefault()
          set('q', filterText)
        }}
      >
        <div className="field field--inline">
          <label htmlFor="f-text">Title or text contains</label>
          <input id="f-text" value={filterText} onChange={(e) => setFilterText(e.target.value)} onBlur={() => set('q', filterText)} />
        </div>
        <div className="field field--inline">
          <label htmlFor="f-kind">Type</label>
          <select id="f-kind" value={kind} onChange={(e) => set('kind', e.target.value)}>
            <option value="">All types</option>
            <option value="image">Images</option>
            <option value="link">Links</option>
            <option value="text">Notes</option>
          </select>
        </div>
        <div className="field field--inline">
          <label htmlFor="f-source">From</label>
          <select id="f-source" value={source} onChange={(e) => set('source', e.target.value)}>
            <option value="">Anywhere</option>
            {SOURCES.map((s) => (
              <option key={s} value={s}>
                {s === 'x' ? 'X / Twitter' : s[0].toUpperCase() + s.slice(1)}
              </option>
            ))}
          </select>
        </div>
        <div className="field field--inline">
          <label htmlFor="f-shelf">{label('shelves')}</label>
          <select id="f-shelf" value={shelf} onChange={(e) => set('shelf', e.target.value)}>
            <option value="">All</option>
            {shelves.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </div>
        <div className="field field--inline">
          <label htmlFor="f-sort">Sort</label>
          <select id="f-sort" value={sort} onChange={(e) => set('sort', e.target.value)}>
            <option value="newest">Newest saved</option>
            <option value="oldest">Oldest saved</option>
            <option value="title">Title A–Z</option>
            <option value="recently-opened">Recently opened</option>
            <option value="least-opened">Least visited</option>
          </select>
        </div>
        {tag && (
          <button type="button" className="chip" onClick={() => set('tag', '')}>
            Tag: {tag} ×
          </button>
        )}
      </form>

      {items.isLoading ? (
        <p>Fetching the books…</p>
      ) : items.isError ? (
        <p className="error">{(items.error as Error).message}</p>
      ) : (
        <>
          <p className="count" aria-live="polite">
            {items.data!.total} {items.data!.total === 1 ? 'item' : 'items'}
          </p>
          <ItemGrid
            items={items.data!.items}
            empty={
              <MoleSays mood="unsure">
                {params.toString()
                  ? 'Nothing here matches those filters.'
                  : 'The shelves are empty! Click “Add”, or paste a link or image anywhere on this page.'}
              </MoleSays>
            }
          />
        </>
      )}
    </section>
  )
}
