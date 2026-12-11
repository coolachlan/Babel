import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type ImageText, type Item } from '../api'
import { Icon } from '../components/Icon'
import { ItemCard } from '../components/ItemCard'
import { MoleSays } from '../components/Mole'
import { useToast } from '../components/Toast'
import { VoiceButton } from '../components/VoiceButton'
import { KIND_LABELS, displayTitle, fullDate, relativeDate, shortDate, sourceLabel } from '../format'
import { useLabel } from '../settings'

export function ItemPage() {
  const { id = '' } = useParams()
  const item = useQuery({ queryKey: ['item', id], queryFn: () => api.item(id) })
  if (item.isLoading) return <p>Fetching from the stacks…</p>
  if (item.isError || !item.data)
    return <MoleSays mood="unsure">I couldn’t find that one. It may have been removed.</MoleSays>
  return <ItemDetail item={item.data} />
}

function ItemDetail({ item }: { item: Item }) {
  const qc = useQueryClient()
  const toast = useToast()
  const navigate = useNavigate()
  const label = useLabel()
  const refresh = () => qc.invalidateQueries()

  const related = useQuery({ queryKey: ['related', item.id, item.updated_at], queryFn: () => api.related(item.id), enabled: item.embedded })
  const suggestions = useQuery({ queryKey: ['suggestions', item.id], queryFn: () => api.suggestions(item.id) })
  const shelves = useQuery({ queryKey: ['shelves'], queryFn: api.shelves })

  async function openOriginal() {
    await api.markOpened(item.id)
    window.open(item.url ?? item.image_url ?? '#', '_blank', 'noopener')
  }

  async function share() {
    const url = item.url ?? (item.image_url ? new URL(item.image_url, location.href).href : location.href)
    if (navigator.share) {
      try {
        await navigator.share({ title: item.title, url })
      } catch {
        /* cancelled */
      }
    } else {
      await navigator.clipboard.writeText(url)
      toast('Link copied to clipboard')
    }
  }

  async function remove() {
    await api.deleteItem(item.id)
    refresh()
    navigate(-1)
    toast(`Removed “${displayTitle(item)}”`, async () => {
      await api.restoreItem(item.id)
      refresh()
    })
  }

  return (
    <section className="detail">
      <button className="link-btn back" onClick={() => navigate(-1)}>
        <Icon name="back" size={16} /> Back
      </button>

      <div className="detail__layout">
        <div className="detail__media">
          {item.image_url || item.thumb_url ? (
            <img src={item.image_url ?? item.thumb_url!} alt={item.alt_text} />
          ) : (
            <div className="detail__noimg">
              <Icon name={item.kind === 'text' ? 'note' : 'link'} size={48} />
            </div>
          )}
          <div className="detail__actions">
            {(item.url || item.image_url) && (
              <button className="btn btn--primary" onClick={openOriginal}>
                <Icon name="external" /> {item.url ? `Open in ${sourceLabel(item)}` : 'Open full image'}
              </button>
            )}
            <button className="btn" onClick={share}>
              <Icon name="share" /> Share
            </button>
            {!item.dusted_at && (
              <button
                className="btn"
                onClick={async () => {
                  await api.dust(item.id)
                  refresh()
                  toast(`Moved to the ${label('dusty')} and packed small.`, async () => {
                    await api.bringBack(item.id, true)
                    refresh()
                  })
                }}
              >
                <Icon name="archive" /> {label('dusty')}
              </button>
            )}
            <button className="btn btn--danger" onClick={remove}>
              <Icon name="trash" /> Remove
            </button>
          </div>
        </div>

        <div className="detail__info">
          <DustBanner item={item} onChange={refresh} />
          <EditableTitle item={item} onSaved={refresh} />
          <dl className="facts">
            <dt>Type</dt>
            <dd>{KIND_LABELS[item.kind]}</dd>
            <dt>From</dt>
            <dd>
              {sourceLabel(item)}
              {item.author ? ` · ${item.author}` : ''}
            </dd>
            <dt>Saved</dt>
            <dd title={fullDate(item.created_at)}>{relativeDate(item.created_at)}</dd>
            {item.source_date && (
              <>
                <dt>{item.kind === 'image' ? 'Taken' : 'Published'}</dt>
                <dd>{fullDate(item.source_date)}</dd>
              </>
            )}
            {item.url && (
              <>
                <dt>Link</dt>
                <dd className="facts__url">
                  <a href={item.url} target="_blank" rel="noopener noreferrer" onClick={() => api.markOpened(item.id)}>
                    {item.url}
                  </a>
                </dd>
              </>
            )}
          </dl>

          <EditableDescription item={item} onSaved={refresh} />
          {item.kind === 'text' && <div className="note-body">{item.body_text}</div>}
          {item.image_text && item.image_text.lines.length > 0 && <TextInPicture text={item.image_text} />}
          <TagEditor item={item} onSaved={refresh} />

          <div className="panel">
            <h2 className="panel__title">
              <Icon name="shelf" /> {label('shelves')}
            </h2>
            <div className="chips">
              {item.shelves.length === 0 && <span className="hint">Not shelved yet. It’s in the {label('cart')}.</span>}
              {item.shelves.map((s) => (
                <span key={s.id} className="chip chip--on">
                  {s.name}
                  <button
                    className="chip__x"
                    aria-label={`Take off ${s.name}`}
                    onClick={async () => {
                      await api.unshelve(s.id, item.id)
                      refresh()
                      toast(`Taken off “${s.name}”`, async () => {
                        await api.shelve(s.id, item.id)
                        refresh()
                      })
                    }}
                  >
                    ×
                  </button>
                </span>
              ))}
              {suggestions.data
                ?.filter((s) => s.suggested)
                .map((s) => (
                  <button
                    key={s.shelf.id}
                    className="chip chip--suggest"
                    onClick={async () => {
                      await api.shelve(s.shelf.id, item.id, 'suggestion')
                      refresh()
                    }}
                  >
                    <Icon name="sparkle" size={13} /> Suggested: {s.shelf.name}
                  </button>
                ))}
            </div>
            <label className="visually-hidden" htmlFor="add-shelf">
              Add to a shelf
            </label>
            <select
              id="add-shelf"
              className="select--small"
              value=""
              onChange={async (e) => {
                if (!e.target.value) return
                await api.shelve(e.target.value, item.id)
                refresh()
              }}
            >
              <option value="">Add to a shelf…</option>
              {shelves.data
                ?.filter((s) => !item.shelves.some((x) => x.id === s.id))
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
            </select>
          </div>

          <Notes item={item} onSaved={refresh} />
          <PinToRoom itemId={item.id} />
        </div>
      </div>

      {related.data && related.data.length > 0 && (
        <div className="related">
          <h2 className="section-title">Nearby on the shelves</h2>
          <p className="page-sub">
            Similar in meaning or look, found by the embedding model.{' '}
            <Link to={`/star-map?item=${item.id}`}>See it on the star map</Link>
          </p>
          <div className="grid grid--compact">
            {related.data.slice(0, 6).map((r) => (
              <ItemCard key={r.item.id} item={r.item} reasons={r.near_duplicate ? ['possible duplicate'] : undefined} />
            ))}
          </div>
        </div>
      )}
    </section>
  )
}

function DustBanner({ item, onChange }: { item: Item; onChange: () => void }) {
  const toast = useToast()
  const label = useLabel()
  const d = item.dust
  if (!item.dusted_at) {
    if (!d?.small_since) return null
    return (
      <p className="hint dust-note">
        <Icon name="archive" size={14} /> This picture’s full-size original was cleared from the {label('dusty')} on{' '}
        {shortDate(d.small_since)}. Babel kept a small copy.
      </p>
    )
  }
  const held = !!d?.held && Object.keys(d.held).length > 0
  return (
    <div className="panel dust-banner" role="status">
      <p>
        <Icon name="archive" size={16} /> <strong>On the {label('dusty')}</strong> since {shortDate(item.dusted_at)}.{' '}
        {held
          ? 'It’s packed small. The full-size original is put aside and comes back with it.'
          : d?.cleared_at
            ? `Its full-size original was cleared on ${shortDate(d.cleared_at)}. Babel kept a small copy and everything that describes it.`
            : 'Everything that describes it is kept, and it’s still searchable.'}
      </p>
      <button
        className="btn btn--small btn--primary"
        onClick={async () => {
          await api.bringBack(item.id)
          onChange()
          toast('Brought back to the library.', async () => {
            await api.dust(item.id)
            onChange()
          })
        }}
      >
        <Icon name="back" size={14} /> Bring back
      </button>
    </div>
  )
}

function PinToRoom({ itemId }: { itemId: string }) {
  const rooms = useQuery({ queryKey: ['rooms'], queryFn: api.rooms })
  const qc = useQueryClient()
  const toast = useToast()
  const label = useLabel()
  if (!rooms.data?.length) return null
  return (
    <div className="panel">
      <h2 className="panel__title">
        <Icon name="lamp" /> {label('rooms')}
      </h2>
      <label className="visually-hidden" htmlFor="pin-room">
        Pin to a reading room
      </label>
      <select
        id="pin-room"
        className="select--small"
        value=""
        onChange={async (e) => {
          const room = rooms.data.find((r) => r.id === e.target.value)
          if (!room) return
          await api.roomFeedback(room.id, itemId, 1)
          qc.invalidateQueries({ queryKey: ['rooms'] })
          qc.invalidateQueries({ queryKey: ['room', room.id] })
          toast(`Pinned to “${room.name}”`, async () => {
            await api.roomClear(room.id, itemId)
            qc.invalidateQueries({ queryKey: ['room', room.id] })
          })
        }}
      >
        <option value="">Pin to a reading room…</option>
        {rooms.data.map((r) => (
          <option key={r.id} value={r.id}>
            {r.name}
          </option>
        ))}
      </select>
    </div>
  )
}

function EditableTitle({ item, onSaved }: { item: Item; onSaved: () => void }) {
  const [editing, setEditing] = useState(false)
  const [v, setV] = useState(item.title)
  if (!editing)
    return (
      <div className="title-row">
        <h1 className="detail__title">{displayTitle(item)}</h1>
        <button className="icon-btn" aria-label="Edit title" onClick={() => (setV(item.title), setEditing(true))}>
          <Icon name="edit" />
        </button>
      </div>
    )
  return (
    <form
      className="inline-edit"
      onSubmit={async (e) => {
        e.preventDefault()
        await api.updateItem(item.id, { title: v })
        setEditing(false)
        onSaved()
      }}
    >
      <label htmlFor="edit-title" className="visually-hidden">
        Title
      </label>
      <input id="edit-title" value={v} onChange={(e) => setV(e.target.value)} autoFocus />
      <button className="btn btn--primary btn--small">Save</button>
      <button type="button" className="btn btn--ghost btn--small" onClick={() => setEditing(false)}>
        Cancel
      </button>
    </form>
  )
}

function EditableDescription({ item, onSaved }: { item: Item; onSaved: () => void }) {
  const [editing, setEditing] = useState(false)
  const [v, setV] = useState(item.description)
  return (
    <div className="panel">
      <h2 className="panel__title">
        <Icon name="note" /> Description{' '}
        <span className="panel__aside">{item.description_edited ? 'edited by you' : 'written automatically'}</span>
      </h2>
      {editing ? (
        <form
          onSubmit={async (e) => {
            e.preventDefault()
            await api.updateItem(item.id, { description: v })
            setEditing(false)
            onSaved()
          }}
        >
          <label htmlFor="edit-desc" className="visually-hidden">
            Description
          </label>
          <textarea id="edit-desc" rows={4} value={v} onChange={(e) => setV(e.target.value)} autoFocus />
          <div className="row">
            <button className="btn btn--primary btn--small">Save</button>
            <button type="button" className="btn btn--ghost btn--small" onClick={() => setEditing(false)}>
              Cancel
            </button>
          </div>
        </form>
      ) : (
        <>
          <p className="desc">{item.description || <span className="hint">No description yet.</span>}</p>
          <button className="link-btn" onClick={() => (setV(item.description), setEditing(true))}>
            <Icon name="edit" size={14} /> Edit description
          </button>
          {item.kind === 'image' && !item.description_edited && !item.image_text?.main && (
            <p className="hint">Tip: describing who or what is in a photo (“Joseph at the beach”) makes it easier to find.</p>
          )}
        </>
      )}
    </div>
  )
}

function TextInPicture({ text }: { text: ImageText }) {
  return (
    <details className="panel picture-text" open={text.main}>
      <summary className="panel__title">
        <Icon name="note" /> Text in this picture{' '}
        <span className="panel__aside">
          {text.main ? 'read by Babel, and searchable' : 'a little text, not the main part'}
        </span>
      </summary>
      <div className="note-body">{text.lines.join('\n')}</div>
    </details>
  )
}

function TagEditor({ item, onSaved }: { item: Item; onSaved: () => void }) {
  const [draft, setDraft] = useState('')
  const tags = item.tags.map((t) => t.tag)
  const save = (next: string[]) => api.updateItem(item.id, { tags: next }).then(onSaved)
  return (
    <div className="panel">
      <h2 className="panel__title">
        <Icon name="tag" /> Tags <span className="panel__aside">also used as alt text</span>
      </h2>
      <div className="chips">
        {item.tags.map((t) => (
          <span key={t.tag} className={`chip ${t.by === 'auto' ? 'chip--auto' : ''}`}>
            <Link to={`/?tag=${encodeURIComponent(t.tag)}`}>{t.tag}</Link>
            {t.by === 'auto' && <span className="visually-hidden"> (automatic)</span>}
            <button className="chip__x" aria-label={`Remove tag ${t.tag}`} onClick={() => save(tags.filter((x) => x !== t.tag))}>
              ×
            </button>
          </span>
        ))}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (draft.trim()) save([...tags, draft.trim()]).then(() => setDraft(''))
          }}
        >
          <label htmlFor="new-tag" className="visually-hidden">
            Add a tag
          </label>
          <input id="new-tag" className="tag-input" placeholder="+ add tag" value={draft} onChange={(e) => setDraft(e.target.value)} />
        </form>
      </div>
      {item.tags.some((t) => t.by === 'auto') && <p className="hint">Dotted tags were added automatically.</p>}
    </div>
  )
}

function Notes({ item, onSaved }: { item: Item; onSaved: () => void }) {
  const [draft, setDraft] = useState('')
  return (
    <div className="panel">
      <h2 className="panel__title">
        <Icon name="edit" /> Why I saved this
      </h2>
      {item.annotations.length === 0 && <p className="hint">No notes yet. Notes are searchable too.</p>}
      <ul className="notes">
        {item.annotations.map((a) => (
          <li key={a.id}>
            <p>{a.body}</p>
            <span className="hint">{relativeDate(a.created_at)}</span>
            <button className="link-btn" onClick={() => api.deleteNote(a.id).then(onSaved)}>
              delete
            </button>
          </li>
        ))}
      </ul>
      <form
        className="row"
        onSubmit={async (e) => {
          e.preventDefault()
          if (!draft.trim()) return
          await api.addNote(item.id, draft)
          setDraft('')
          onSaved()
        }}
      >
        <label htmlFor="new-note" className="visually-hidden">
          Add a note
        </label>
        <input id="new-note" placeholder="Add a note…" value={draft} onChange={(e) => setDraft(e.target.value)} />
        <VoiceButton value={draft} onText={setDraft} label="Record a voice note" />
        <button className="btn btn--small">Add</button>
      </form>
    </div>
  )
}
