// Reading Rooms: describe a project, Babel gathers relevant saves from your library.
// Pinning ("more like this") and dismissing ("not for this") steer the recommendations:
// the room's query vector moves toward pinned items and away from dismissed ones.
import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, type Recommendation, type RoomView } from '../api'
import { Icon } from '../components/Icon'
import { ItemCard } from '../components/ItemCard'
import { MoleSays } from '../components/Mole'
import { useToast } from '../components/Toast'
import { VoiceButton } from '../components/VoiceButton'
import { useLabel } from '../settings'

const IDEAS = ['A cozy autumn zine with hand-drawn illustrations', 'Planning my summer internship applications', 'Dinner party menu for friends']

export function ReadingRoomsPage() {
  const label = useLabel()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const rooms = useQuery({ queryKey: ['rooms'], queryFn: api.rooms })
  const [name, setName] = useState('')
  const [brief, setBrief] = useState('')
  const [error, setError] = useState<string | null>(null)

  async function create(e?: FormEvent, presetBrief?: string) {
    e?.preventDefault()
    try {
      const room = await api.createRoom(name, presetBrief ?? brief)
      qc.invalidateQueries({ queryKey: ['rooms'] })
      navigate(`/reading-rooms/${room.id}`)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    }
  }

  return (
    <section>
      <div className="page-head">
        <h1>{label('rooms')}</h1>
        <p className="page-sub">Describe a project and Babel gathers everything relevant you’ve already saved.</p>
      </div>

      {rooms.data && rooms.data.length > 0 && (
        <div className="shelf-grid">
          {rooms.data.map((r) => (
            <Link key={r.id} to={`/reading-rooms/${r.id}`} className="shelf-card shelf-card--brass room-card">
              <div className="shelf-card__cover">{r.cover_path ? <img src={`/media/${r.cover_path}`} alt="" /> : <Icon name="lamp" size={36} />}</div>
              <div className="shelf-card__body">
                <h2>{r.name}</h2>
                {r.brief && <p>{r.brief}</p>}
                <span className="hint">
                  {r.pinned_count} pinned {r.pinned_count === 1 ? 'item' : 'items'}
                </span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {rooms.data?.length === 0 && (
        <MoleSays>Reading rooms are for projects. Tell me what you’re working on and I’ll pull everything useful off the shelves.</MoleSays>
      )}

      <form className="panel new-shelf" onSubmit={create}>
        <h2 className="panel__title">
          <Icon name="plus" /> Open a new reading room
        </h2>
        <div className="field">
          <label htmlFor="room-brief">What’s the project?</label>
          <div className="with-voice">
            <textarea
              id="room-brief"
              rows={3}
              value={brief}
              onChange={(e) => setBrief(e.target.value)}
              placeholder="e.g. a cozy autumn zine with hand-drawn illustrations and recipes"
            />
            <VoiceButton value={brief} onText={setBrief} label="Describe the project out loud" />
          </div>
        </div>
        <div className="field">
          <label htmlFor="room-name">
            Name <span className="optional">(optional)</span>
          </label>
          <input id="room-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Autumn zine" />
        </div>
        {error && <p className="error">{error}</p>}
        <div className="row">
          <button className="btn btn--primary">Open room</button>
        </div>
        <div className="examples">
          <span>Or try:</span>
          {IDEAS.map((idea) => (
            <button key={idea} type="button" className="chip" onClick={() => create(undefined, idea)}>
              {idea}
            </button>
          ))}
        </div>
      </form>
    </section>
  )
}

export function ReadingRoomPage() {
  const { id = '' } = useParams()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  const label = useLabel()
  const room = useQuery({ queryKey: ['room', id], queryFn: () => api.room(id) })
  const [editing, setEditing] = useState(false)
  const [brief, setBrief] = useState('')

  const setRoom = (r: RoomView) => qc.setQueryData(['room', id], r)
  const feedback = useMutation({
    mutationFn: ({ itemId, fb }: { itemId: string; fb: 1 | -1 | 0 }) => (fb === 0 ? api.roomClear(id, itemId) : api.roomFeedback(id, itemId, fb)),
    onSuccess: (r) => {
      setRoom(r)
      qc.invalidateQueries({ queryKey: ['rooms'] })
    },
  })

  if (room.isLoading) return <p>Setting up the reading room…</p>
  if (room.isError || !room.data) return <MoleSays mood="unsure">That reading room doesn’t exist anymore.</MoleSays>
  const r = room.data

  const give = (itemId: string, fb: 1 | -1 | 0, msg?: string, undoFb?: 1 | -1 | 0) => {
    feedback.mutate({ itemId, fb })
    if (msg) toast(msg, () => feedback.mutate({ itemId, fb: undoFb ?? 0 }))
  }

  return (
    <section>
      <Link to="/reading-rooms" className="link-btn back">
        <Icon name="back" size={16} /> All {label('rooms').toLowerCase()}
      </Link>
      <div className="page-head page-head--row">
        <div>
          <h1>{r.name}</h1>
          {!editing ? (
            <p className="page-sub">
              {r.brief || 'No description yet.'}{' '}
              <button className="link-btn" onClick={() => (setBrief(r.brief), setEditing(true))}>
                <Icon name="edit" size={14} /> Edit
              </button>
            </p>
          ) : (
            <form
              className="inline-edit"
              onSubmit={async (e) => {
                e.preventDefault()
                setRoom(await api.updateRoom(id, { brief }))
                setEditing(false)
              }}
            >
              <label htmlFor="edit-brief" className="visually-hidden">
                Project description
              </label>
              <input id="edit-brief" value={brief} onChange={(e) => setBrief(e.target.value)} autoFocus />
              <button className="btn btn--primary btn--small">Save</button>
            </form>
          )}
        </div>
        <button
          className="btn btn--danger btn--small"
          onClick={async () => {
            if (!confirm(`Close the reading room “${r.name}”? Your saved items are not affected.`)) return
            await api.deleteRoom(id)
            qc.invalidateQueries({ queryKey: ['rooms'] })
            navigate('/reading-rooms')
          }}
        >
          <Icon name="trash" /> Close room
        </button>
      </div>

      <h2 className="section-title">
        <Icon name="pin" /> Pinned to this room ({r.pinned.length})
      </h2>
      {r.pinned.length === 0 ? (
        <p className="hint">Nothing pinned yet. Pin recommendations below to keep them here; Babel will find more like them.</p>
      ) : (
        <div className="grid grid--compact">
          {r.pinned.map((it) => (
            <ItemCard key={it.id} item={it}>
              <button className="btn btn--small" onClick={() => give(it.id, 0, 'Unpinned', 1)}>
                <Icon name="x" size={14} /> Unpin
              </button>
            </ItemCard>
          ))}
        </div>
      )}

      <div className="results-head">
        <h2 className="section-title">
          <Icon name="sparkle" /> Babel recommends
        </h2>
        {feedback.isPending && <span className="hint">Re-reading the shelves…</span>}
      </div>
      <MoleSays mood={r.recommendations.length ? 'happy' : 'unsure'} size={72}>
        {r.recommendations.length
          ? r.pinned.length
            ? 'Here’s more like what you pinned. Pin what fits; dismiss what doesn’t, and I’ll adjust.'
            : 'These look relevant to your project. Pin the ones that fit and I’ll find more like them.'
          : 'I couldn’t find anything relevant yet. Try describing the project differently.'}
      </MoleSays>
      <div className="grid">
        {r.recommendations.map((rec) => (
          <RecCard key={rec.item.id} rec={rec} onPin={() => give(rec.item.id, 1)} onDismiss={() => give(rec.item.id, -1, 'Hidden from this room', 0)} />
        ))}
      </div>
      {r.dismissed_ids.length > 0 && (
        <p className="hint spaced">
          {r.dismissed_ids.length} item(s) hidden from this room.{' '}
          <button className="link-btn" onClick={() => r.dismissed_ids.forEach((i) => feedback.mutate({ itemId: i, fb: 0 }))}>
            Show them again
          </button>
        </p>
      )}
    </section>
  )
}

function RecCard({ rec, onPin, onDismiss }: { rec: Recommendation; onPin: () => void; onDismiss: () => void }) {
  const strength = { strong: 'Strong match', possible: 'Possible match', weak: 'Long shot' }[rec.strength]
  return (
    <ItemCard item={rec.item} reasons={[strength, rec.matched_via === 'image' ? 'matched by the picture' : 'matched by meaning']}>
      <div className="row">
        <button className="btn btn--small btn--primary" onClick={onPin}>
          <Icon name="pin" size={14} /> Pin
        </button>
        <button className="btn btn--small" onClick={onDismiss}>
          <Icon name="thumbsDown" size={14} /> Not for this
        </button>
      </div>
    </ItemCard>
  )
}
