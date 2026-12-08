// The Star Map: the whole library as a night sky. Close stars are saves the model thinks are
// alike; constellations are groups Babel found and named. Search lights up matching stars.
import { useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { api, type Constellation, type SearchResponse, type Star, type StarMapData } from '../api'
import { Icon } from '../components/Icon'
import { MoleSays } from '../components/Mole'
import { VoiceButton } from '../components/VoiceButton'
import { KIND_LABELS, relativeDate, sourceLabel } from '../format'
import { useLabel, useSettings } from '../settings'

const W = 1000
const H = 680
const S = 600 // the layout is square; keep its shape and centre it
const OX = (W - S) / 2
const OY = (H - S) / 2
// Distinct on the dark sky; names are always drawn too, so colour is never the only cue.
const PALETTE = ['#f6c177', '#7fd1e8', '#f08cb5', '#b79cf0', '#a6d98a', '#7aa2ff', '#ff9a6b', '#e6e28a']

const px = (s: { x: number }) => OX + s.x * S
const py = (s: { y: number }) => OY + s.y * S

interface View {
  k: number
  tx: number
  ty: number
}
const HOME: View = { k: 1, tx: 0, ty: 0 }

// Decorative background stars, the same every visit.
const DUST = (() => {
  let seed = 7
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647)
  return Array.from({ length: 150 }, () => ({ x: rnd() * W, y: rnd() * H, r: 0.4 + rnd() * 1.1, d: rnd() * 4 }))
})()

export function StarMapPage() {
  const label = useLabel()
  const { settings } = useSettings()
  const map = useQuery({ queryKey: ['starmap'], queryFn: api.starMap })
  const [params, setParams] = useSearchParams()
  const [selected, setSelected] = useState<string | null>(params.get('item'))
  const [hovered, setHovered] = useState<string | null>(null)
  const [focusC, setFocusC] = useState<string | null>(null)
  const [mode, setMode] = useState<'sky' | 'list'>('sky')
  const [q, setQ] = useState('')
  const [search, setSearch] = useState<SearchResponse | null>(null)
  const [searching, setSearching] = useState(false)
  const [view, setView] = useState<View>(HOME)
  const [panning, setPanning] = useState(false)
  const svgRef = useRef<SVGSVGElement>(null)
  const drag = useRef<{ x: number; y: number; view: View; moved: boolean } | null>(null)

  const data = map.data
  const stars = useMemo(() => Object.fromEntries((data?.stars ?? []).map((s) => [s.id, s])), [data])
  const cons = useMemo(() => Object.fromEntries((data?.constellations ?? []).map((c) => [c.id, c])), [data])
  const color = (cid: string | null) => {
    if (!cid || !data) return 'var(--star-plain)'
    return PALETTE[data.constellations.findIndex((c) => c.id === cid) % PALETTE.length]
  }

  // Constellation names sit above their group; nudge any that would overlap another name upwards.
  const namePos = useMemo(() => {
    const placed: { id: string; x: number; y: number; w: number }[] = []
    const order = [...(data?.constellations ?? [])].sort((a, b) => b.y - a.y)
    for (const c of order) {
      const p = { id: c.id, x: OX + c.x * S, y: OY + c.y * S - 26, w: c.name.length * 9.5 + 16 }
      for (let tries = 0; tries < 8; tries++) {
        const hit = placed.find((o) => Math.abs(o.x - p.x) < (o.w + p.w) / 2 && Math.abs(o.y - p.y) < 22)
        if (!hit) break
        p.y = hit.y - 22
      }
      p.y = Math.max(p.y, 16)
      placed.push(p)
    }
    return Object.fromEntries(placed.map((p) => [p.id, p]))
  }, [data])

  // Search matches: clearly relevant results, and always the best few so something lights up.
  const lit = useMemo(() => {
    const m = new Map<string, number>()
    search?.results.forEach((r, n) => {
      if (r.score >= 1.25 || n < 3) m.set(r.item.id, n)
    })
    return m
  }, [search])
  const dimmed = (id: string) =>
    (lit.size > 0 && !lit.has(id)) || (!!focusC && stars[id]?.constellation !== focusC && lit.size === 0)

  // Keep ?item= in the URL in sync so a star can be linked to.
  useEffect(() => {
    const cur = params.get('item')
    if (cur !== selected) {
      const next = new URLSearchParams(params)
      if (selected) next.set('item', selected)
      else next.delete('item')
      setParams(next, { replace: true })
    }
  }, [selected]) // eslint-disable-line react-hooks/exhaustive-deps

  // ---------------------------------------------------------------- zoom & pan
  const toSvg = (clientX: number, clientY: number) => {
    const svg = svgRef.current
    const ctm = svg?.getScreenCTM()
    if (!svg || !ctm) return { x: W / 2, y: H / 2 }
    const p = svg.createSVGPoint()
    p.x = clientX
    p.y = clientY
    const r = p.matrixTransform(ctm.inverse())
    return { x: r.x, y: r.y }
  }
  const zoomAt = (factor: number, at = { x: W / 2, y: H / 2 }) =>
    setView((v) => {
      const k = Math.min(6, Math.max(0.6, v.k * factor))
      return { k, tx: at.x - (at.x - v.tx) * (k / v.k), ty: at.y - (at.y - v.ty) * (k / v.k) }
    })
  const fitTo = (ids: string[]) => {
    const pts = ids.map((i) => stars[i]).filter(Boolean)
    if (!pts.length) return
    const xs = pts.map(px)
    const ys = pts.map(py)
    const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
    const k = Math.min(4, W / (x1 - x0 + 320), H / (y1 - y0 + 240))
    setView({ k, tx: W / 2 - k * ((x0 + x1) / 2), ty: H / 2 - k * ((y0 + y1) / 2) })
  }

  useEffect(() => {
    const svg = svgRef.current
    if (!svg) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, toSvg(e.clientX, e.clientY))
    }
    svg.addEventListener('wheel', onWheel, { passive: false })
    return () => svg.removeEventListener('wheel', onWheel)
  }) // re-binds each render; cheap and always sees fresh state

  const onPointerDown = (e: RPointerEvent<SVGSVGElement>) => {
    if (e.button !== 0) return
    drag.current = { x: e.clientX, y: e.clientY, view, moved: false }
  }
  const onPointerMove = (e: RPointerEvent<SVGSVGElement>) => {
    const d = drag.current
    if (!d) return
    const a = toSvg(d.x, d.y)
    const b = toSvg(e.clientX, e.clientY)
    if (!d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) return
    if (!d.moved) {
      d.moved = true
      setPanning(true)
      ;(e.currentTarget as Element).setPointerCapture(e.pointerId)
    }
    setView({ k: d.view.k, tx: d.view.tx + (b.x - a.x), ty: d.view.ty + (b.y - a.y) })
  }
  const onPointerUp = () => {
    setPanning(false)
    setTimeout(() => (drag.current = null), 0) // let the click handler see whether we dragged
  }
  const wasDrag = () => !!drag.current?.moved

  // ---------------------------------------------------------------- actions
  async function runSearch(text: string) {
    if (!text.trim()) return
    setSearching(true)
    setFocusC(null)
    try {
      const r = await api.search(text.trim(), { limit: 12 })
      setSearch(r)
      const ids = r.results.filter((x, n) => x.score >= 1.25 || n < 3).map((x) => x.item.id)
      if (ids[0]) setSelected(ids[0])
    } finally {
      setSearching(false)
    }
  }
  const clearSearch = () => {
    setSearch(null)
    setQ('')
  }
  const showConstellation = (c: Constellation) => {
    setFocusC(c.id)
    setSearch(null)
    if (mode === 'sky') fitTo(c.members)
  }

  // ---------------------------------------------------------------- render
  if (map.isLoading) return <MoleSays mood="thinking">Charting the stars…</MoleSays>
  if (map.isError) return <MoleSays mood="unsure">I couldn’t draw the sky just now. Is the server running?</MoleSays>
  if (!data || data.stars.length < 3)
    return (
      <section>
        <PageHead title={label('starmap')} />
        <MoleSays>Save a few more things and I’ll chart them as stars. Similar saves end up close together.</MoleSays>
      </section>
    )

  const peek = (hovered && stars[hovered]) || (selected && stars[selected]) || null
  const r0 = (s: Star) => (4.2 + Math.min(3, Math.log2(1 + s.open_count))) / Math.pow(view.k, 0.6)
  const fs = (n: number) => n / Math.pow(view.k, 0.75)
  // Titles only where they help (the star you're on, the best match, or everything once zoomed
  // in), placed above or below the star, and skipped rather than drawn on top of another title.
  const labels = (() => {
    const want = (s: Star) => s.id === hovered || s.id === selected || lit.get(s.id) === 0 || view.k >= 2.2
    const rank = (s: Star) => (s.id === selected ? 0 : s.id === hovered ? 1 : lit.has(s.id) ? 2 + lit.get(s.id)! : 50)
    const size = 13 * Math.pow(view.k, 0.25) // on-screen font size, in viewBox units
    const boxes: { x0: number; x1: number; y0: number; y1: number }[] = []
    const out = new Map<string, { text: string; dy: number }>()
    for (const s of data.stars.filter(want).sort((a, b) => rank(a) - rank(b))) {
      const text = s.title.length > 32 ? s.title.slice(0, 30) + '…' : s.title
      const w = text.length * size * 0.56
      const sx = view.tx + view.k * px(s)
      const sy = view.ty + view.k * py(s)
      const gap = r0(s) * view.k + size * 0.5
      for (const dir of [-1, 1]) {
        const cy = sy + dir * (gap + size * 0.5)
        const b = { x0: sx - w / 2, x1: sx + w / 2, y0: cy - size * 0.6, y1: cy + size * 0.6 }
        if (!boxes.some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0)) {
          boxes.push(b)
          out.set(s.id, { text, dy: (dir * (gap + size * 0.5) + size * 0.35) / view.k })
          break
        }
      }
    }
    return out
  })()
  const ordered = [...data.stars].sort((a, b) => (a.constellation ?? 'z').localeCompare(b.constellation ?? 'z'))
  const loners = data.stars.filter((s) => !s.constellation)

  return (
    <section className="starmap">
      <PageHead title={label('starmap')} />

      <form
        className="starmap__search"
        role="search"
        onSubmit={(e) => {
          e.preventDefault()
          runSearch(q)
        }}
      >
        <label htmlFor="sky-q" className="visually-hidden">
          Light up stars that match a description
        </label>
        <div className="with-voice">
          <input id="sky-q" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Light up stars: “anything about the night sky”" />
          <VoiceButton value={q} onText={setQ} label="Say what to light up" />
        </div>
        <button className="btn btn--primary" disabled={searching || !q.trim()}>
          <Icon name="sparkle" /> {searching ? 'Looking…' : 'Light up'}
        </button>
        {(search || focusC) && (
          <button type="button" className="btn btn--ghost" onClick={() => (clearSearch(), setFocusC(null), setView(HOME))}>
            <Icon name="x" /> Clear
          </button>
        )}
        <div className="starmap__mode" role="group" aria-label="Show the map as">
          <button type="button" className={`chip ${mode === 'sky' ? 'chip--on' : ''}`} aria-pressed={mode === 'sky'} onClick={() => setMode('sky')}>
            Sky
          </button>
          <button type="button" className={`chip ${mode === 'list' ? 'chip--on' : ''}`} aria-pressed={mode === 'list'} onClick={() => setMode('list')}>
            List
          </button>
        </div>
      </form>

      {search && (
        <p className="starmap__status" role="status">
          {lit.size
            ? `Lit up ${lit.size} ${lit.size === 1 ? 'star' : 'stars'} for “${search.query}”.` +
              (search.confidence === 'high' ? ' The brightest is probably the one.' : ' These are the closest matches.')
            : `Nothing matched “${search.query}”.`}
        </p>
      )}

      <div className="starmap__body">
        {mode === 'sky' ? (
          <div className={`sky ${panning ? 'sky--panning' : ''}`}>
            <svg
              ref={svgRef}
              viewBox={`0 0 ${W} ${H}`}
              role="group"
              aria-label={`Star map of ${data.stars.length} saves in ${data.constellations.length} constellations. Use the List view for a text version.`}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerLeave={onPointerUp}
              onClick={(e) => {
                if (!wasDrag() && e.target === e.currentTarget) setSelected(null)
              }}
            >
              <defs>
                <radialGradient id="sky-bg" cx="50%" cy="40%" r="75%">
                  <stop offset="0%" stopColor="var(--sky-1)" />
                  <stop offset="100%" stopColor="var(--sky-2)" />
                </radialGradient>
                <filter id="glow" x="-200%" y="-200%" width="500%" height="500%">
                  <feGaussianBlur stdDeviation="3" result="b" />
                  <feMerge>
                    <feMergeNode in="b" />
                    <feMergeNode in="SourceGraphic" />
                  </feMerge>
                </filter>
              </defs>
              <rect width={W} height={H} fill="url(#sky-bg)" pointerEvents="none" />
              <g aria-hidden="true" className="sky__dust" pointerEvents="none">
                {DUST.map((d, i) => (
                  <circle key={i} cx={d.x} cy={d.y} r={d.r} style={{ animationDelay: `${d.d}s` }} />
                ))}
              </g>

              <g className="sky__world" style={{ transform: `translate(${view.tx}px, ${view.ty}px) scale(${view.k})` }}>
                {/* pairs: two stars that belong together, no name */}
                {data.pairs.map(([a, b]) => (
                  <line
                    key={a + b}
                    className="sky__pair"
                    x1={px(stars[a])}
                    y1={py(stars[a])}
                    x2={px(stars[b])}
                    y2={py(stars[b])}
                    vectorEffect="non-scaling-stroke"
                    opacity={dimmed(a) && dimmed(b) ? 0.15 : 0.5}
                  />
                ))}
                {data.constellations.map((c) => (
                  <g key={c.id} className="sky__lines" stroke={color(c.id)} opacity={focusC && focusC !== c.id ? 0.15 : lit.size ? 0.3 : 0.7}>
                    {c.lines.map(([a, b]) => (
                      <line key={a + b} x1={px(stars[a])} y1={py(stars[a])} x2={px(stars[b])} y2={py(stars[b])} vectorEffect="non-scaling-stroke" />
                    ))}
                  </g>
                ))}

                {ordered.map((s) => {
                  const on = lit.has(s.id)
                  const sel = s.id === selected
                  const r = r0(s) * (on ? 1.5 : 1)
                  const c = s.constellation ? cons[s.constellation] : null
                  return (
                    <g
                      key={s.id}
                      className={`star ${on ? 'star--lit' : ''} ${sel ? 'star--selected' : ''} ${dimmed(s.id) ? 'star--dim' : ''}`}
                      transform={`translate(${px(s)} ${py(s)})`}
                      tabIndex={0}
                      role="button"
                      aria-pressed={sel}
                      aria-label={`${s.title}. ${KIND_LABELS[s.kind]}${c ? `, in ${c.name}` : ''}${on ? ', matches your search' : ''}`}
                      onClick={() => !wasDrag() && setSelected(sel ? null : s.id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          setSelected(sel ? null : s.id)
                        }
                      }}
                      onPointerEnter={() => setHovered(s.id)}
                      onPointerLeave={() => setHovered(null)}
                      onFocus={() => {
                        setHovered(s.id)
                        // keyboard users: bring an off-screen star into view
                        const sx = view.tx + view.k * px(s)
                        const sy = view.ty + view.k * py(s)
                        if (sx < 40 || sx > W - 40 || sy < 40 || sy > H - 40)
                          setView({ k: view.k, tx: W / 2 - view.k * px(s), ty: H / 2 - view.k * py(s) })
                      }}
                      onBlur={() => setHovered(null)}
                    >
                      <circle r={Math.max(r * 2.4, 9 / view.k)} className="star__hit" />
                      {(on || sel) && <circle r={r * 2.2} className="star__ring" vectorEffect="non-scaling-stroke" />}
                      <circle r={r} fill={color(s.constellation)} filter="url(#glow)" className="star__core" />
                      {labels.has(s.id) && (
                        <text className="star__label" y={labels.get(s.id)!.dy} fontSize={fs(13)}>
                          {labels.get(s.id)!.text}
                        </text>
                      )}
                    </g>
                  )
                })}

                {data.constellations.map((c) => (
                  <text
                    key={c.id}
                    className={`sky__name ${focusC && focusC !== c.id ? 'sky__name--dim' : ''}`}
                    x={namePos[c.id]?.x ?? OX + c.x * S}
                    y={namePos[c.id]?.y ?? OY + c.y * S - 26}
                    fontSize={fs(17)}
                    fill={color(c.id)}
                    aria-hidden="true"
                  >
                    {c.name}
                  </text>
                ))}
              </g>
            </svg>
            <div className="sky__zoom" role="group" aria-label="Zoom">
              <button className="icon-btn" onClick={() => zoomAt(1.4)} aria-label="Zoom in">
                <Icon name="plus" />
              </button>
              <button className="icon-btn" onClick={() => zoomAt(1 / 1.4)} aria-label="Zoom out">
                <span aria-hidden="true" className="sky__minus">−</span>
              </button>
              <button className="icon-btn" onClick={() => (setView(HOME), setFocusC(null))} aria-label="Show the whole sky">
                <Icon name="refresh" />
              </button>
            </div>
          </div>
        ) : (
          <SkyList data={data} stars={stars} lit={lit} color={color} onPick={(id) => setSelected(id)} selected={selected} />
        )}

        <aside className="panel starmap__side" aria-live="polite">
          {peek ? (
            <StarDetails
              star={peek}
              constellation={peek.constellation ? cons[peek.constellation] : null}
              stars={stars}
              color={color(peek.constellation)}
              onPick={(id) => setSelected(id)}
              onShow={(c) => showConstellation(c)}
            />
          ) : (
            <>
              <h2 className="panel__title">Constellations</h2>
              <ul className="legend">
                {data.constellations.map((c) => (
                  <li key={c.id}>
                    <button className={`legend__btn ${focusC === c.id ? 'legend__btn--on' : ''}`} onClick={() => showConstellation(c)}>
                      <span className="legend__dot" style={{ background: color(c.id) }} aria-hidden="true" />
                      <span>
                        <strong>{c.name}</strong> <span className="hint">· {c.members.length} stars</span>
                        {c.about.length > 0 && <span className="legend__about">{c.about.join(', ')}</span>}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              {loners.length > 0 && (
                <p className="hint">
                  {loners.length} lone {loners.length === 1 ? 'star doesn’t' : 'stars don’t'} belong to a constellation yet.
                </p>
              )}
              <p className="hint starmap__how">
                {settings.plainMode ? 'Each item is placed' : 'Babel placed every save'} by what it’s <em>about</em>, pictures included: close
                stars are similar. Groups are named after one of your shelves when most of the group is on it, otherwise after
                Babel’s best guess. Select a star to see it.
              </p>
            </>
          )}
        </aside>
      </div>
    </section>
  )
}

function PageHead({ title }: { title: string }) {
  return (
    <div className="page-head">
      <h1>{title}</h1>
      <p className="page-sub">Your whole library as a night sky. Saves about similar things sit close together.</p>
    </div>
  )
}

function StarDetails({
  star,
  constellation,
  stars,
  color,
  onPick,
  onShow,
}: {
  star: Star
  constellation: Constellation | null
  stars: Record<string, Star>
  color: string
  onPick: (id: string) => void
  onShow: (c: Constellation) => void
}) {
  const siblings = constellation ? constellation.members.filter((m) => m !== star.id).map((m) => stars[m]).filter(Boolean) : []
  return (
    <div className="star-details">
      {star.thumb_url && <img src={star.thumb_url} alt={star.alt_text} className="star-details__img" />}
      <h2 className="star-details__title">{star.title}</h2>
      <p className="hint">
        {KIND_LABELS[star.kind]} · {sourceLabel({ source: star.source, site_name: null })} · saved {relativeDate(star.created_at)}
      </p>
      {star.shelves.length > 0 && <p className="hint">On: {star.shelves.map((s) => s.name).join(', ')}</p>}
      <Link to={`/item/${star.id}`} className="btn btn--primary btn--small">
        <Icon name="external" size={15} /> Open
      </Link>
      {constellation ? (
        <div className="star-details__con">
          <p>
            <span className="legend__dot" style={{ background: color }} aria-hidden="true" /> Part of <strong>{constellation.name}</strong>
            <span className="hint">
              {' '}
              ({constellation.named_by === 'shelf' ? 'named after your shelf' : 'name guessed by Babel'})
            </span>
          </p>
          <button className="link-btn" onClick={() => onShow(constellation)}>
            Show this constellation
          </button>
          <ul className="star-details__sibs">
            {siblings.map((s) => (
              <li key={s.id}>
                <button className="link-btn" onClick={() => onPick(s.id)}>
                  {s.title}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <p className="hint">A lone star: nothing else in your library is very close to it yet.</p>
      )}
    </div>
  )
}

function SkyList({
  data,
  stars,
  lit,
  color,
  onPick,
  selected,
}: {
  data: StarMapData
  stars: Record<string, Star>
  lit: Map<string, number>
  color: (cid: string | null) => string
  onPick: (id: string) => void
  selected: string | null
}) {
  const loners = data.stars.filter((s) => !s.constellation)
  const row = (s: Star) => (
    <li key={s.id}>
      <button className={`link-btn ${s.id === selected ? 'is-selected' : ''}`} onClick={() => onPick(s.id)} aria-pressed={s.id === selected}>
        {s.title}
      </button>
      <span className="hint"> · {KIND_LABELS[s.kind]}</span>
      {lit.has(s.id) && <span className="badge">matches</span>}
    </li>
  )
  return (
    <div className="sky-list">
      {data.constellations.map((c) => (
        <section key={c.id}>
          <h2 className="sky-list__name">
            <span className="legend__dot" style={{ background: color(c.id) }} aria-hidden="true" /> {c.name}
            <span className="hint"> · {c.members.length} stars{c.about.length ? ` · ${c.about.join(', ')}` : ''}</span>
          </h2>
          <ul>{c.members.map((m) => stars[m]).filter(Boolean).map(row)}</ul>
        </section>
      ))}
      {loners.length > 0 && (
        <section>
          <h2 className="sky-list__name">Lone stars</h2>
          <ul>{loners.map(row)}</ul>
        </section>
      )}
    </div>
  )
}
