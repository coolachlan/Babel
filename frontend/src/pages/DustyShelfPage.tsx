// Dusty Shelf: saves nobody has touched in a while, packed small so the library stays light.
// Babel only suggests. Moving a save here, keeping it out, and bringing it back can all be undone;
// clearing put-aside originals is the one permanent step, and it asks first.
import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type DustyOverview, type DustySuggestion } from '../api'
import { Icon } from '../components/Icon'
import { ItemCard } from '../components/ItemCard'
import { MoleSays } from '../components/Mole'
import { useToast } from '../components/Toast'
import { displayTitle, formatBytes, shortDate } from '../format'
import { useLabel } from '../settings'

export function DustyShelfPage() {
  const label = useLabel()
  const qc = useQueryClient()
  const toast = useToast()
  const overview = useQuery({ queryKey: ['dusty'], queryFn: api.dusty })
  const suggestions = useQuery({ queryKey: ['dusty-suggestions'], queryFn: () => api.dustySuggestions() })
  const [busy, setBusy] = useState(false)
  const refresh = () => qc.invalidateQueries()
  const sugg = suggestions.data ?? []
  const ov = overview.data

  async function dustAll() {
    const ids = sugg.map((s) => s.item.id)
    setBusy(true)
    try {
      for (const id of ids) await api.dust(id) // one at a time: each moves files on disk
    } finally {
      setBusy(false)
      refresh()
    }
    toast(`Moved ${ids.length} ${ids.length === 1 ? 'save' : 'saves'} to the ${label('dusty')}.`, async () => {
      for (const id of ids) await api.bringBack(id, true)
      refresh()
    })
  }

  async function clear(ids: string[] | undefined, bytes: number, n: number) {
    const ok = confirm(
      `Clear the full-size originals of ${n} ${n === 1 ? 'save' : 'saves'} (${formatBytes(bytes)})?\n\n` +
        'This can’t be undone. Each save keeps its small picture, title, description, tags, notes, text and link, ' +
        'and can still be found and brought back. Links fetch their preview again when brought back.',
    )
    if (!ok) return
    const res = await api.clearDust(ids)
    refresh()
    toast(`Freed ${formatBytes(res.freed_bytes)}.`)
  }

  return (
    <section>
      <div className="page-head">
        <h1>{label('dusty')}</h1>
        <p className="page-sub">
          Saves you haven’t touched in a while, packed small so your library stays light for years. They’re still searchable, and
          anything can come back.
        </p>
      </div>

      {ov && <Summary ov={ov} suggestions={sugg.length} />}

      {sugg.length > 0 && (
        <>
          <h2 className="section-title">
            <Icon name="clock" /> Gathering dust
          </h2>
          <p className="page-sub">
            Not opened, noted or pinned for {ov?.after_days ?? 60}+ days, and not close to anything you’ve saved or opened lately. Babel
            only suggests: nothing moves until you say so.
          </p>
          <div className="bulk-bar">
            <button className="btn btn--primary" onClick={dustAll} disabled={busy}>
              <Icon name="archive" /> {busy ? 'Packing…' : `Move all ${sugg.length} to the ${label('dusty')}`}
            </button>
            <span className="hint">You can undo right after, or bring any of them back later.</span>
          </div>
          <div className="grid">
            {sugg.map((s) => (
              <SuggestionCard key={s.item.id} s={s} />
            ))}
          </div>
        </>
      )}

      {ov && ov.clearable.ids.length > 0 && (
        <div className="panel dust-clear">
          <h2 className="panel__title">
            <Icon name="sparkle" /> Ready to clear
          </h2>
          <p>
            {ov.clearable.ids.length} {ov.clearable.ids.length === 1 ? 'save has' : 'saves have'} been on the {label('dusty')} for over{' '}
            {ov.grace_days} days. Their full-size originals ({formatBytes(ov.clearable.bytes)}) are still put aside in case you bring them
            back. Clearing frees that space for good; each save keeps its small picture and everything that describes it.
          </p>
          <button className="btn btn--primary" onClick={() => clear(undefined, ov.clearable.bytes, ov.clearable.ids.length)}>
            <Icon name="trash" /> Clear {formatBytes(ov.clearable.bytes)}
          </button>
        </div>
      )}

      {ov && ov.count > 0 && (
        <>
          <h2 className="section-title">
            <Icon name="archive" /> On the {label('dusty')}
          </h2>
          <div className="grid">
            {ov.items.map((it) => (
              <DustyCard key={it.id} item={it} grace={ov.grace_days} />
            ))}
          </div>
          {ov.held_bytes > ov.clearable.bytes && (
            <p className="hint spaced">
              <button
                className="link-btn"
                onClick={() => {
                  const ids = ov.items.filter((i) => Object.keys(i.dust?.held ?? {}).length > 0).map((i) => i.id)
                  clear(ids, ov.held_bytes, ids.length)
                }}
              >
                Clear every put-aside original now ({formatBytes(ov.held_bytes)})
              </button>{' '}
              without waiting {ov.grace_days} days.
            </p>
          )}
        </>
      )}
    </section>
  )
}

function Summary({ ov, suggestions }: { ov: DustyOverview; suggestions: number }) {
  const label = useLabel()
  if (ov.count === 0 && suggestions === 0)
    return (
      <MoleSays mood="happy">
        Nothing’s gathering dust. Everything here has been saved, opened or noted in the last {ov.after_days} days, or is close to what
        you’re into lately.
      </MoleSays>
    )
  const parts: string[] = []
  if (ov.count)
    parts.push(
      `${ov.count} ${ov.count === 1 ? 'save is' : 'saves are'} on the ${label('dusty')}` +
        (ov.packed_bytes ? `, packed ${formatBytes(ov.packed_bytes)} smaller` : '') +
        '.',
    )
  if (ov.freed_bytes) parts.push(`Clearing has freed ${formatBytes(ov.freed_bytes)} so far.`)
  if (suggestions)
    parts.push(
      `I found ${suggestions} ${ov.count ? 'more ' : ''}${suggestions === 1 ? 'save that looks' : 'saves that look'} forgotten. ` +
        `Want to pack ${suggestions === 1 ? 'it' : 'them'} away?`,
    )
  return <MoleSays>{parts.join(' ')}</MoleSays>
}

function SuggestionCard({ s }: { s: DustySuggestion }) {
  const qc = useQueryClient()
  const toast = useToast()
  const label = useLabel()
  const refresh = () => qc.invalidateQueries()
  const name = displayTitle(s.item)
  return (
    <ItemCard item={s.item} reasons={s.reasons}>
      {s.frees_bytes > 0 && <span className="hint">Packing it saves about {formatBytes(s.frees_bytes)}.</span>}
      <div className="row">
        <button
          className="btn btn--small btn--primary"
          onClick={async () => {
            await api.dust(s.item.id)
            refresh()
            toast(`“${name}” is on the ${label('dusty')}.`, async () => {
              await api.bringBack(s.item.id, true)
              refresh()
            })
          }}
        >
          <Icon name="archive" size={14} /> Move to {label('dusty')}
        </button>
        <button
          className="btn btn--small"
          onClick={async () => {
            await api.keepOut(s.item.id)
            refresh()
            toast(`Keeping “${name}” in the library. Babel won’t suggest it for a while.`, async () => {
              await api.unkeep(s.item.id)
              refresh()
            })
          }}
        >
          <Icon name="check" size={14} /> Keep it
        </button>
      </div>
    </ItemCard>
  )
}

function DustyCard({ item, grace }: { item: DustyOverview['items'][number]; grace: number }) {
  const qc = useQueryClient()
  const toast = useToast()
  const refresh = () => qc.invalidateQueries()
  const d = item.dust ?? {}
  const held = !!d.held && Object.keys(d.held).length > 0
  let note: string
  if (held) note = `Original put aside (${formatBytes(d.held_bytes ?? 0)}). Babel will suggest clearing it after ${shortDate(item.clear_after ?? item.dusted_at! + grace * 86400)}.`
  else if (d.cleared_at) note = `Original cleared ${shortDate(d.cleared_at)}, freeing ${formatBytes(d.freed_bytes ?? 0)}. A small copy stays.`
  else note = 'Already light: nothing to pack.'
  return (
    <ItemCard item={item}>
      <span className="hint">
        On the shelf since {shortDate(item.dusted_at!)}. {note}
      </span>
      <button
        className="btn btn--small"
        onClick={async () => {
          await api.bringBack(item.id)
          refresh()
          toast(`Brought “${displayTitle(item)}” back to the library.`, async () => {
            await api.dust(item.id)
            refresh()
          })
        }}
      >
        <Icon name="back" size={14} /> Bring back
      </button>
    </ItemCard>
  )
}
