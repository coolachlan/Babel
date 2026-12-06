// Returns Cart: new saves wait here. Babel suggests shelves; nothing moves without a click.
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Item } from '../api'
import { Icon } from '../components/Icon'
import { ItemCard } from '../components/ItemCard'
import { MoleSays } from '../components/Mole'
import { useToast } from '../components/Toast'
import { useLabel } from '../settings'

export function ReturnsCartPage() {
  const label = useLabel()
  const items = useQuery({ queryKey: ['items', { status: 'cart' }], queryFn: () => api.items({ status: 'cart', limit: 200 }) })
  const n = items.data?.total ?? 0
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
            {n} {n === 1 ? 'item is' : 'items are'} waiting to be shelved. I’ve put my suggestions under each one.
          </MoleSays>
        ))}
      <div className="grid">
        {items.data?.items.map((it) => (
          <CartCard key={it.id} item={it} />
        ))}
      </div>
    </section>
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
