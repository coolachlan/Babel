// "Return a book": save files, links or notes. Opens from the header button, or by pasting /
// dropping anything onto the page.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api, type SaveResponse } from '../api'
import { useLabel } from '../settings'
import { Icon } from './Icon'
import { MoleSays } from './Mole'
import { VoiceButton } from './VoiceButton'

type Tab = 'files' | 'link' | 'note'

export interface AddPreset {
  tab: Tab
  files?: File[]
  text?: string
}

export function AddDialog({ open, preset, onClose }: { open: boolean; preset?: AddPreset; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [tab, setTab] = useState<Tab>('files')
  const [files, setFiles] = useState<File[]>([])
  const [url, setUrl] = useState('')
  const [text, setText] = useState('')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [results, setResults] = useState<SaveResponse[] | null>(null)
  const [dragging, setDragging] = useState(false)
  const qc = useQueryClient()
  const label = useLabel()

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) {
      d.showModal()
      setResults(null)
      setError(null)
      setNote('')
      setTab(preset?.tab ?? 'files')
      setFiles(preset?.files ?? [])
      setUrl(preset?.tab === 'link' ? preset.text ?? '' : '')
      setText(preset?.tab === 'note' ? preset.text ?? '' : '')
    } else if (!open && d.open) d.close()
  }, [open, preset])

  async function save() {
    setBusy(true)
    setError(null)
    try {
      let saved: SaveResponse[] = []
      if (tab === 'files') {
        if (!files.length) throw new Error('Choose or drop at least one file')
        const r = await api.upload(files, note || undefined)
        saved = r.saved
        if (r.errors.length) setError(r.errors.map((e) => `${e.filename}: ${e.error}`).join('\n'))
      } else if (tab === 'link') {
        if (!url.trim()) throw new Error('Paste a link first')
        saved = [await api.addLink(url.trim(), note || undefined)]
      } else {
        if (!text.trim()) throw new Error('Write something first')
        saved = [await api.addText(text, undefined, note || undefined)]
      }
      setResults(saved)
      qc.invalidateQueries()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog ref={ref} className="dialog" onClose={onClose} aria-labelledby="add-title">
      <div className="dialog__head">
        <h2 id="add-title">Add to the library</h2>
        <button className="icon-btn" onClick={onClose} aria-label="Close">
          <Icon name="x" />
        </button>
      </div>

      {results ? (
        <SaveSummary results={results} onDone={onClose} onMore={() => setResults(null)} cartLabel={label('cart')} />
      ) : (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            save()
          }}
        >
          <div className="tabs" role="tablist" aria-label="What are you saving?">
            {(
              [
                ['files', 'image', 'Images & files'],
                ['link', 'link', 'Link'],
                ['note', 'note', 'Note'],
              ] as const
            ).map(([t, icon, text]) => (
              <button
                key={t}
                type="button"
                role="tab"
                aria-selected={tab === t}
                className={`tab ${tab === t ? 'tab--on' : ''}`}
                onClick={() => setTab(t)}
              >
                <Icon name={icon} size={16} /> {text}
              </button>
            ))}
          </div>

          {tab === 'files' && (
            <label
              className={`dropzone ${dragging ? 'dropzone--over' : ''}`}
              onDragOver={(e) => {
                e.preventDefault()
                setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDragging(false)
                setFiles([...files, ...Array.from(e.dataTransfer.files)])
              }}
            >
              <Icon name="upload" size={28} />
              <span>
                <strong>Drop images or text files here</strong> or click to choose
              </span>
              <input
                type="file"
                multiple
                accept="image/*,.txt,.md"
                className="visually-hidden"
                onChange={(e) => setFiles([...files, ...Array.from(e.target.files ?? [])])}
              />
              {files.length > 0 && (
                <ul className="file-list">
                  {files.map((f, i) => (
                    <li key={i}>
                      {f.name}{' '}
                      <button
                        type="button"
                        className="link-btn"
                        onClick={(e) => {
                          e.preventDefault()
                          setFiles(files.filter((_, j) => j !== i))
                        }}
                      >
                        remove
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </label>
          )}

          {tab === 'link' && (
            <div className="field">
              <label htmlFor="add-url">Link</label>
              <input
                id="add-url"
                type="url"
                inputMode="url"
                placeholder="https://www.instagram.com/reel/…"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                autoFocus
              />
              <p className="hint">Babel keeps a preview and the link, not a copy of the page.</p>
            </div>
          )}

          {tab === 'note' && (
            <div className="field">
              <label htmlFor="add-text">Note</label>
              <div className="with-voice">
                <textarea id="add-text" rows={6} value={text} onChange={(e) => setText(e.target.value)} autoFocus />
                <VoiceButton value={text} onText={setText} label="Dictate a note" />
              </div>
            </div>
          )}

          <div className="field">
            <label htmlFor="add-note">
              Why are you saving this? <span className="optional">(optional)</span>
            </label>
            <div className="with-voice">
              <input
                id="add-note"
                placeholder="e.g. idea for Nina's birthday, or the song I want to find"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
              <VoiceButton value={note} onText={setNote} label="Say why you're saving it" />
            </div>
          </div>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          <div className="dialog__foot">
            <button type="button" className="btn btn--ghost" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn btn--primary" disabled={busy}>
              {busy ? 'Shelving…' : 'Save to library'}
            </button>
          </div>
        </form>
      )}
    </dialog>
  )
}

function SaveSummary({
  results,
  onDone,
  onMore,
  cartLabel,
}: {
  results: SaveResponse[]
  onDone: () => void
  onMore: () => void
  cartLabel: string
}) {
  const fresh = results.filter((r) => !r.duplicate)
  const dupes = results.filter((r) => r.duplicate)
  let msg: ReactNode
  if (!results.length) msg = "Hmm, nothing was saved."
  else if (!fresh.length) msg = 'You already have this one! I kept just one copy.'
  else {
    const waiting = fresh.filter((r) => !r.auto_shelved?.length).length
    const sorted = fresh.length - waiting
    msg =
      waiting === 0
        ? `Got it! I shelved ${sorted === 1 ? 'it' : 'them'} on your auto-sort shelf.`
        : `Got it! ${waiting === 1 ? (fresh.length === 1 ? 'It’s' : '1 item is') : `${waiting} items are`} waiting in the ${cartLabel} for you to sort.` +
          (sorted ? ` I auto-sorted ${sorted}.` : '')
  }
  return (
    <div className="save-summary">
      <MoleSays mood={fresh.length ? 'happy' : 'unsure'}>{msg}</MoleSays>
      <ul className="save-list">
        {results.map((r) => (
          <SavedRow key={r.item.id} r={r} />
        ))}
      </ul>
      {dupes.length > 0 && fresh.length > 0 && <p className="hint">{dupes.length} duplicate(s) skipped.</p>}
      <div className="dialog__foot">
        <button className="btn btn--ghost" onClick={onMore}>
          Add more
        </button>
        <button className="btn btn--primary" onClick={onDone}>
          Done
        </button>
      </div>
    </div>
  )
}

function SavedRow({ r }: { r: SaveResponse }) {
  const [item, setItem] = useState(r.item)
  // Shelves Babel auto-sorted into (opt-in per shelf) start as undoable, like accepted suggestions.
  const [last, setLast] = useState<{ id: string; name: string } | null>(r.auto_shelved?.[0] ?? null)
  const qc = useQueryClient()
  const suggested = r.suggestions.filter((s) => s.suggested && !item.shelves.some((x) => x.id === s.shelf.id))
  return (
    <li className="save-row">
      {item.thumb_url ? <img src={item.thumb_url} alt={item.alt_text} /> : <Icon name="note" size={28} />}
      <div>
        <Link to={`/item/${item.id}`} className="save-row__title">
          {item.title || item.url}
        </Link>
        {r.duplicate && <span className="badge">Already in library</span>}
        {r.possible_duplicate_of && (
          <p className="hint">
            Looks very similar to <Link to={`/item/${r.possible_duplicate_of}`}>something you saved before</Link>.
          </p>
        )}
        {suggested.length > 0 && (
          <div className="suggest">
            <span className="suggest__label">
              <Icon name="sparkle" size={14} /> Babel suggests:
            </span>
            {suggested.map((s) => (
              <button
                key={s.shelf.id}
                className="chip chip--suggest"
                onClick={async () => {
                  setItem(await api.shelve(s.shelf.id, item.id, 'suggestion'))
                  setLast({ id: s.shelf.id, name: s.shelf.name })
                  qc.invalidateQueries()
                }}
              >
                <Icon name="plus" size={13} /> {s.shelf.name}
              </button>
            ))}
          </div>
        )}
        {item.shelves.length > 0 && (
          <p className="hint" aria-live="polite">
            {r.auto_shelved?.length && last && r.auto_shelved.some((a) => a.id === last.id) ? 'Auto-sorted onto: ' : 'On: '}
            {item.shelves.map((s) => s.name).join(', ')}
            {last && (
              <>
                {' · '}
                <button
                  className="link-btn"
                  onClick={async () => {
                    setItem(await api.unshelve(last.id, item.id))
                    setLast(null)
                    qc.invalidateQueries()
                  }}
                >
                  Undo
                </button>
              </>
            )}
          </p>
        )}
      </div>
    </li>
  )
}
