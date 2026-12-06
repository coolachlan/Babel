import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../api'
import { Icon } from '../components/Icon'
import { ItemGrid } from '../components/ItemCard'
import { MoleSays } from '../components/Mole'
import { useToast } from '../components/Toast'
import { useLabel } from '../settings'

const COLORS = ['green', 'burgundy', 'blue', 'orange', 'purple', 'brass']

export function ShelvesPage() {
  const label = useLabel()
  const shelves = useQuery({ queryKey: ['shelves'], queryFn: api.shelves })
  const qc = useQueryClient()
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [color, setColor] = useState('green')

  return (
    <section>
      <div className="page-head">
        <h1>{label('shelves')}</h1>
        <p className="page-sub">Your own sections of the library. An item can sit on more than one shelf.</p>
      </div>

      <div className="shelf-grid">
        {shelves.data?.map((s) => (
          <Link key={s.id} to={`/shelves/${s.id}`} className={`shelf-card shelf-card--${s.color}`}>
            <div className="shelf-card__cover">{s.cover_path ? <img src={`/media/${s.cover_path}`} alt="" /> : <Icon name="books" size={36} />}</div>
            <div className="shelf-card__body">
              <h2>{s.name}</h2>
              {s.description && <p>{s.description}</p>}
              <span className="hint">
                {s.item_count} {s.item_count === 1 ? 'item' : 'items'}
              </span>
            </div>
          </Link>
        ))}
      </div>

      <form
        className="panel new-shelf"
        onSubmit={async (e) => {
          e.preventDefault()
          if (!name.trim()) return
          await api.createShelf({ name, description: desc, color })
          setName('')
          setDesc('')
          qc.invalidateQueries()
        }}
      >
        <h2 className="panel__title">
          <Icon name="plus" /> Build a new shelf
        </h2>
        <div className="field">
          <label htmlFor="shelf-name">Name</label>
          <input id="shelf-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Halloween costume ideas" />
        </div>
        <div className="field">
          <label htmlFor="shelf-desc">
            What goes here? <span className="optional">(helps Babel suggest items)</span>
          </label>
          <input id="shelf-desc" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="spooky outfits, makeup, props" />
        </div>
        <fieldset className="field">
          <legend>Spine colour</legend>
          <div className="swatches">
            {COLORS.map((c) => (
              <label key={c} className={`swatch swatch--${c}`}>
                <input type="radio" name="color" value={c} checked={color === c} onChange={() => setColor(c)} />
                <span>{c}</span>
              </label>
            ))}
          </div>
        </fieldset>
        <button className="btn btn--primary">Create shelf</button>
      </form>
    </section>
  )
}

export function ShelfPage() {
  const { id = '' } = useParams()
  const label = useLabel()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const toast = useToast()
  const shelves = useQuery({ queryKey: ['shelves'], queryFn: api.shelves })
  const items = useQuery({ queryKey: ['items', { shelf: id }], queryFn: () => api.items({ shelf: id, limit: 200 }) })
  const shelf = shelves.data?.find((s) => s.id === id)
  if (shelves.data && !shelf) return <MoleSays mood="unsure">That shelf doesn’t exist anymore.</MoleSays>
  return (
    <section>
      <Link to="/shelves" className="link-btn back">
        <Icon name="back" size={16} /> All {label('shelves').toLowerCase()}
      </Link>
      <div className="page-head">
        <h1>{shelf?.name}</h1>
        {shelf?.description && <p className="page-sub">{shelf.description}</p>}
      </div>
      <ItemGrid
        items={items.data?.items ?? []}
        empty={<MoleSays>This shelf is empty. Shelve things from the {label('cart')} or any item’s page.</MoleSays>}
      />
      {shelf && (
        <button
          className="btn btn--danger btn--small spaced"
          onClick={async () => {
            if (!confirm(`Remove the shelf “${shelf.name}”? The items stay in your library.`)) return
            await api.deleteShelf(shelf.id)
            qc.invalidateQueries()
            navigate('/shelves')
            toast(`Shelf “${shelf.name}” removed. Its items are still in your library.`)
          }}
        >
          <Icon name="trash" /> Remove this shelf
        </button>
      )}
    </section>
  )
}
