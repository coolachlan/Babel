// Returns Cart: new saves wait here. Babel suggests shelves (and whole new shelves);
// nothing moves without a click, and everything can be undone.
import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Item, type ShelfIdea } from '../api'
import { Icon } from '../components/Icon'
import { ItemCard } from '../components/ItemCard'
import { MoleSays } from '../components/Mole'
import { useToast } from '../components/Toast'
import { displayTitle } from '../format'
import { useLabel } from '../settings'

export function ReturnsCartPage() {
  const label = useLabel()
  const qc = useQueryClient()
  const toast = useToast()
  const items = useQuery({ queryKey: ['items', { status: 'cart' }], queryFn: () => api.items({ status: 'cart', limit: 200 }) })
  const all = useQuery({ queryKey: ['cart-suggestions'], queryFn: api.cartSuggestions })
  const ideas = useQuery({ queryKey: ['shelf-ideas'], queryFn: api.shelfIdeas })
  const [busy, setBusy] = useState(false)
  const n = items.data?.total ?? 0

  async function acceptAll() {
    const pairs = all.data ?? []
    if (!pairs.length) return
    setBusy(true)
    await Promise.all(pairs.map((p) => api.shelve(p.shelf_id, p.item_id, 'suggestion')))
    setBusy(false)
    qc.invalidateQueries()
    toast(`Shelved ${pairs.length} ${pairs.length === 1 ? 'item' : 'items'} where Babel suggested.`, async () => {
      await Promise.all(pairs.map((p) => api.unshelve(p.shelf_id, p.item_id)))
      qc.invalidateQueries()
    })
  }

  return (
    <section>
      <div className="page-head">
        <h1>{label('cart')}</h1>
        <p className="page-sub">New saves wait here until they’re shelved. Babel suggests where they belong; you decide.</p>
      </div>

      {items.data &&
        (n === 0 ? (
          <MoleSays mood="happy">All sorted! The cart is empty.</MoleSays>
        ) : (
          <MoleSays>
            {n} {n === 1 ? 'item is' : 'items are'} waiting.{' '}
            {all.data?.length
              ? `I have a confident suggestion for ${all.data.length} of them.`
              : 'I don’t have confident suggestions yet. Shelve a few by hand and I’ll learn what goes where.'}
          </MoleSays>
        ))}

      {!!all.data?.length && (
        <div className="bulk-bar">
          <button className="btn btn--primary" onClick={acceptAll} disabled={busy}>
            <Icon name="check" /> {busy ? 'Shelving…' : `Accept all ${all.data.length} suggestions`}
          </button>
          <span className="hint">You can undo right after.</span>
        </div>
      )}

      {!!ideas.data?.length && (
        <div className="ideas">
          <h2 className="section-title">
            <Icon name="wand" /> Shelf ideas
          </h2>
          <p className="page-sub">Babel noticed these unsorted items belong together. Make them a shelf?</p>
          <div className="ideas__list">
            {ideas.data.map((idea) => (
              <IdeaCard key={idea.items.map((i) => i.id).join()} idea={idea} />
            ))}
          </div>
        </div>
      )}

      {n > 0 && <h2 className="section-title">Waiting to be shelved</h2>}
      <div className="grid">
        {items.data?.items.map((it) => (
          <CartCard key={it.id} item={it} />
        ))}
      </div>
    </section>
  )
}

function IdeaCard({ idea }: { idea: ShelfIdea }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [name, setName] = useState(idea.name)
  const [busy, setBusy] = useState(false)
  async function create() {
    setBusy(true)
    const shelf = await api.createShelf({ name, description: idea.description, color: 'brass' })
    await Promise.all(idea.items.map((it) => api.shelve(shelf.id, it.id, 'suggestion')))
    qc.invalidateQueries()
    toast(`Built the “${shelf.name}” shelf with ${idea.items.length} items`, async () => {
      await api.deleteShelf(shelf.id)
      qc.invalidateQueries()
    })
  }
  return (
    <div className="idea">
      <div className="idea__thumbs" aria-hidden="true">
        {idea.items.slice(0, 4).map((it) =>
          it.thumb_url ? <img key={it.id} src={it.thumb_url} alt="" /> : <span key={it.id} className="idea__ph"><Icon name="note" /></span>,
        )}
      </div>
      <div className="idea__body">
        <label className="visually-hidden" htmlFor={`idea-${idea.items[0].id}`}>
          Shelf name
        </label>
        <input id={`idea-${idea.items[0].id}`} className="idea__name" value={name} onChange={(e) => setName(e.target.value)} />
        <p className="hint">{idea.items.map(displayTitle).join(' · ')}</p>
        <button className="btn btn--small btn--primary" onClick={create} disabled={busy || !name.trim()}>
          <Icon name="plus" size={14} /> Make this shelf ({idea.items.length} items)
        </button>
      </div>
    </div>
  )
}

function CartCard({ item }: { item: Item }) {
  const sugg = useQuery({ queryKey: ['suggestions', item.id], queryFn: () => api.suggestions(item.id) })
  const shelves = useQuery({ queryKey: ['shelves'], queryFn: api.shelves })
  const qc = useQueryClient()
  const toast = useToast()

  async function shelve(shelfId: string, name: string, by: string) {
    await api.shelve(shelfId, item.id, by)
    qc.invalidateQueries()
    toast(`Shelved in “${name}”`, async () => {
      await api.unshelve(shelfId, item.id)
      qc.invalidateQueries()
    })
  }

  const suggested = sugg.data?.filter((s) => s.suggested) ?? []
  return (
    <ItemCard item={item}>
      {suggested.length > 0 ? (
        <div className="suggest">
          <span className="suggest__label">
            <Icon name="sparkle" size={14} /> Suggested:
          </span>
          {suggested.map((s) => (
            <button key={s.shelf.id} className="chip chip--suggest" onClick={() => shelve(s.shelf.id, s.shelf.name, 'suggestion')}>
              <Icon name="plus" size={13} /> {s.shelf.name}
            </button>
          ))}
        </div>
      ) : (
        sugg.data && <span className="hint">No strong guess. Pick a shelf:</span>
      )}
      <label className="visually-hidden" htmlFor={`shelf-${item.id}`}>
        Put on shelf
      </label>
      <select
        id={`shelf-${item.id}`}
        className="select--small"
        value=""
        onChange={(e) => {
          const s = shelves.data?.find((x) => x.id === e.target.value)
          if (s) shelve(s.id, s.name, 'user')
        }}
      >
        <option value="">Choose a shelf…</option>
        {shelves.data?.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </select>
    </ItemCard>
  )
}
