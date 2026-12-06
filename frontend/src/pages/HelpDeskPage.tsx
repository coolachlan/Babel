// Help Desk: a conversation with Babel. Each detail you add is folded into one richer
// description; when the top results are a close call, Babel asks one follow-up question.
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, type Facet, type HelpDeskResponse, type Refine } from '../api'
import { Icon } from '../components/Icon'
import { ItemCard } from '../components/ItemCard'
import { Mole, MoleSays, type Mood } from '../components/Mole'
import { VoiceButton } from '../components/VoiceButton'
import { useLabel, useSettings } from '../settings'

const EXAMPLES = [
  'the reel where someone sews a fish onto a purple shirt',
  'government internship in DC',
  'a photo of the night sky',
  'a recipe',
  'something cozy I pinned for my room',
]

interface Msg {
  who: 'babel' | 'you'
  text: string
  mood?: Mood
  question?: HelpDeskResponse['question']
}

function babelReply(r: HelpDeskResponse): Msg {
  const hint = [
    r.hints.sources.length ? `from ${r.hints.sources.join(' or ')}` : '',
    r.hints.time_label ? `saved around ${r.hints.time_label}` : '',
  ]
    .filter(Boolean)
    .join(', ')
  const noted = hint ? ` I paid extra attention to things ${hint}.` : ''
  if (!r.results.length) return { who: 'babel', mood: 'unsure', text: 'I couldn’t find anything. Is the library empty?' }
  if (r.confidence === 'high') return { who: 'babel', mood: 'happy', text: `I think this is the one!${noted}` }
  const text =
    r.confidence === 'medium'
      ? `Here’s my best guess, but a few others are close.${noted}`
      : `I couldn’t find an exact match. These are the closest things on the shelves.${noted}`
  return { who: 'babel', mood: r.confidence === 'medium' ? 'idle' : 'unsure', text, question: r.question }
}

export function HelpDeskPage() {
  const label = useLabel()
  const { settings } = useSettings()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''

  const [turns, setTurns] = useState<string[]>([])
  const [refine, setRefine] = useState<Refine>({})
  const [exclude, setExclude] = useState<string[]>([])
  const [thread, setThread] = useState<Msg[]>([])
  const [res, setRes] = useState<HelpDeskResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const started = useRef<string | null>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  async function ask(nextTurns: string[], nextRefine: Refine, nextExclude: string[], youSaid: string) {
    setTurns(nextTurns)
    setRefine(nextRefine)
    setExclude(nextExclude)
    setThread((t) => [...t, { who: 'you', text: youSaid }])
    setBusy(true)
    setError(null)
    try {
      const r = await api.helpDesk(nextTurns, nextRefine, nextExclude)
      setRes(r)
      setThread((t) => [...t, babelReply(r)])
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(false)
    }
  }

  function reset() {
    setTurns([])
    setRefine({})
    setExclude([])
    setThread([])
    setRes(null)
    setDraft('')
  }

  // A search from the top bar (?q=...) starts a fresh conversation.
  useEffect(() => {
    if (q && started.current !== q) {
      started.current = q
      reset()
      ask([q], {}, [], q)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q])

  function send() {
    const text = draft.trim()
    if (!text || busy) return
    setDraft('')
    if (!turns.length) {
      started.current = text
      setParams({ q: text }, { replace: true })
      ask([text], {}, [], text)
    } else ask([...turns, text], refine, exclude, text)
  }

  function answer(facet: Facet, value: string, text: string) {
    ask(turns, { ...refine, [facet]: value }, exclude, text)
  }

  function noneOfThese() {
    const shown = res?.results.slice(0, 6).map((r) => r.item.id) ?? []
    ask(turns, refine, [...exclude, ...shown], 'None of these.')
    inputRef.current?.focus()
  }

  const last = thread[thread.length - 1]
  const pendingQuestion = !busy && last?.who === 'babel' ? last.question : null

  return (
    <section className="helpdesk">
      <div className="page-head page-head--row">
        <div>
          <h1>{label('helpdesk')}</h1>
          <p className="page-sub">Describe it however you remember it. Babel searches by meaning, pictures included.</p>
        </div>
        {thread.length > 0 && (
          <button className="btn btn--ghost" onClick={() => (reset(), setParams({}), (started.current = null))}>
            <Icon name="refresh" /> Start over
          </button>
        )}
      </div>

      {thread.length === 0 ? (
        <MoleSays mood="idle" size={110}>
          Hello! What are you looking for? Be as vague as you like: “that recipe with noodles”, “a picture of the night sky”…
          If I’m not sure, I’ll ask you a question or two.
        </MoleSays>
      ) : (
        <ol className="thread" role="log" aria-live="polite" aria-label="Conversation with Babel">
          {thread.map((m, i) => (
            <li key={i} className={`msg msg--${m.who}`}>
              {m.who === 'babel' && !settings.plainMode && <Mole mood={i === thread.length - 1 && busy ? 'thinking' : m.mood} size={52} />}
              <div className="msg__bubble">
                <span className="visually-hidden">{m.who === 'babel' ? 'Babel: ' : 'You: '}</span>
                {settings.plainMode && m.who === 'babel' && <strong>Babel: </strong>}
                {m.text}
                {m.question && <p className="msg__question">{m.question.text}</p>}
              </div>
            </li>
          ))}
          {busy && (
            <li className="msg msg--babel">
              {!settings.plainMode && <Mole mood="thinking" size={52} />}
              <div className="msg__bubble msg__bubble--busy">Checking the stacks…</div>
            </li>
          )}
        </ol>
      )}

      {pendingQuestion && pendingQuestion.facet !== 'detail' && (
        <div className="quick-replies" role="group" aria-label={pendingQuestion.text}>
          {pendingQuestion.options.map((o) => (
            <button key={o.value} className="chip chip--reply" onClick={() => answer(pendingQuestion.facet as Facet, o.value, o.label)}>
              {o.label}
            </button>
          ))}
          <button className="chip" onClick={() => answer(pendingQuestion.facet as Facet, 'any', 'I’m not sure.')}>
            Not sure
          </button>
        </div>
      )}

      <form
        className="desk-search"
        role="search"
        onSubmit={(e) => {
          e.preventDefault()
          send()
        }}
      >
        <label htmlFor="desk-q" className="visually-hidden">
          {turns.length ? 'Add another detail' : "Describe what you're looking for"}
        </label>
        <textarea
          id="desk-q"
          ref={inputRef}
          rows={2}
          value={draft}
          placeholder={
            turns.length
              ? 'Add a detail: “the shirt was purple”, “a girl with glasses made it”, “saved it a week ago”…'
              : 'e.g. “a TikTok edit of a 2000s pop star in court, electronic grunge music”'
          }
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              send()
            }
          }}
        />
        <VoiceButton value={draft} onText={setDraft} label="Describe it out loud" />
        <button className="btn btn--primary" type="submit" disabled={busy || !draft.trim()}>
          {turns.length ? 'Add detail' : 'Find it'}
        </button>
      </form>

      {thread.length === 0 && (
        <div className="examples">
          <span>Try:</span>
          {EXAMPLES.map((ex) => (
            <button key={ex} className="chip" onClick={() => setParams({ q: ex })}>
              {ex}
            </button>
          ))}
        </div>
      )}

      {error && <p className="error">{error}</p>}

      {res && res.results.length > 0 && (
        <>
          <div className="results-head">
            <h2 className="section-title">{res.confidence === 'low' ? 'Closest matches' : 'Results'}</h2>
            <button className="btn btn--small" onClick={noneOfThese} disabled={busy}>
              <Icon name="x" size={14} /> None of these
            </button>
          </div>
          <div className="grid">
            {res.results.map((r, i) => (
              <div key={r.item.id} className={i === 0 && res.confidence === 'high' ? 'best-match' : ''}>
                {i === 0 && res.confidence === 'high' && <span className="best-match__label">Best match</span>}
                <ItemCard item={r.item} reasons={r.reasons} />
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  )
}
