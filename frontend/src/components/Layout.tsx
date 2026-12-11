import { useEffect, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useLabel, useSettings } from '../settings'
import { AddDialog, type AddPreset } from './AddDialog'
import { Icon } from './Icon'
import { Mole } from './Mole'

export function Layout() {
  const label = useLabel()
  const { settings } = useSettings()
  const navigate = useNavigate()
  const [addOpen, setAddOpen] = useState(false)
  const [preset, setPreset] = useState<AddPreset | undefined>()
  const [q, setQ] = useState('')
  const health = useQuery({
    queryKey: ['health'],
    queryFn: api.health,
    // poll quickly while re-indexing or while the server is unreachable (e.g. still loading the model)
    refetchInterval: (query) => (query.state.status === 'error' || query.state.data?.reindexing.running ? 2000 : 30000),
  })

  // Paste or drop anything onto the page to save it: the web version of a share menu.
  useEffect(() => {
    function onPaste(e: ClipboardEvent) {
      const t = e.target as HTMLElement
      if (addOpen || t.closest('input, textarea, [contenteditable=true]')) return
      const files = Array.from(e.clipboardData?.files ?? [])
      const text = e.clipboardData?.getData('text')?.trim() ?? ''
      if (files.length) setPreset({ tab: 'files', files })
      else if (/^https?:\/\/\S+$/.test(text)) setPreset({ tab: 'link', text })
      else if (text) setPreset({ tab: 'note', text })
      else return
      e.preventDefault()
      setAddOpen(true)
    }
    function onDrop(e: DragEvent) {
      if (addOpen || !e.dataTransfer?.files.length) return
      e.preventDefault()
      setPreset({ tab: 'files', files: Array.from(e.dataTransfer.files) })
      setAddOpen(true)
    }
    const prevent = (e: DragEvent) => e.dataTransfer?.types.includes('Files') && e.preventDefault()
    window.addEventListener('paste', onPaste)
    window.addEventListener('drop', onDrop)
    window.addEventListener('dragover', prevent)
    return () => {
      window.removeEventListener('paste', onPaste)
      window.removeEventListener('drop', onDrop)
      window.removeEventListener('dragover', prevent)
    }
  }, [addOpen])

  const cartCount = health.data?.stats.cart ?? 0
  const nav = [
    { to: '/', icon: 'books', label: label('library'), end: true },
    { to: '/help-desk', icon: 'search', label: label('helpdesk') },
    { to: '/returns', icon: 'cart', label: label('cart'), count: cartCount },
    { to: '/shelves', icon: 'shelf', label: label('shelves') },
    { to: '/reading-rooms', icon: 'lamp', label: label('rooms') },
    { to: '/star-map', icon: 'stars', label: label('starmap') },
    { to: '/dusty-shelf', icon: 'archive', label: label('dusty') },
  ]

  return (
    <div className="app">
      <a href="#main" className="skip-link">
        Skip to content
      </a>
      <aside className="sidebar">
        <div className="brand">
          {!settings.plainMode && <Mole size={54} />}
          <div>
            <div className="brand__name">Babel</div>
            <div className="brand__tag">{settings.plainMode ? 'Your saved things' : 'a library of your saves'}</div>
          </div>
        </div>
        <nav aria-label="Main">
          <ul className="nav">
            {nav.map((n) => (
              <li key={n.to}>
                <NavLink to={n.to} end={n.end} className="nav__link">
                  <Icon name={n.icon} />
                  <span>{n.label}</span>
                  {!!n.count && (
                    <span className="nav__count" aria-label={`${n.count} unsorted`}>
                      {n.count}
                    </span>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="sidebar__foot">
          <NavLink to="/settings" className="nav__link">
            <Icon name="gear" />
            <span>{label('settings')}</span>
          </NavLink>
          <BrainStatus health={health.data} error={health.isError} />
        </div>
      </aside>

      <div className="main-col">
        <header className="topbar">
          <form
            className="topbar__search"
            role="search"
            onSubmit={(e) => {
              e.preventDefault()
              if (q.trim()) navigate(`/help-desk?q=${encodeURIComponent(q.trim())}`)
            }}
          >
            <Icon name="search" />
            <label htmlFor="global-search" className="visually-hidden">
              Describe what you're looking for
            </label>
            <input
              id="global-search"
              placeholder={settings.plainMode ? 'Search your library…' : 'Ask Babel: “that purple fish shirt reel from last week”'}
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </form>
          <button
            className="btn btn--primary"
            onClick={() => {
              setPreset(undefined)
              setAddOpen(true)
            }}
          >
            <Icon name="plus" /> Add
          </button>
        </header>
        <main id="main" className="content" tabIndex={-1}>
          <Outlet />
        </main>
      </div>
      <AddDialog open={addOpen} preset={preset} onClose={() => setAddOpen(false)} />
    </div>
  )
}

function BrainStatus({ health, error }: { health?: Awaited<ReturnType<typeof api.health>>; error: boolean }) {
  if (error) return <p className="brain brain--warn">⚠ Can’t reach the Babel server. Is it running?</p>
  if (!health) return <p className="brain">Connecting…</p>
  const e = health.embedder
  const real = e.state === 'ready'
  return (
    <div className={`brain ${real ? '' : 'brain--warn'}`}>
      <span className="brain__label">{real ? '● Local AI ready' : '▲ Practice mode'}</span>
      <span className="brain__detail">
        {real ? `${(e.model ?? '').replace('google/', '')} · ${e.device === 'cuda' ? 'GPU' : 'CPU'}` : 'keyword-style search; model not loaded'}
      </span>
      {health.reindexing.running && (
        <span className="brain__detail">
          Re-reading the stacks… {health.reindexing.done}/{health.reindexing.total}
        </span>
      )}
    </div>
  )
}
