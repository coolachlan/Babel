// A library catalog card. Status and type are always shown as icon + words, never colour alone.
import { Link } from 'react-router-dom'
import type { Item } from '../api'
import { KIND_ICONS, KIND_LABELS, displayTitle, relativeDate, sourceLabel } from '../format'
import { Icon } from './Icon'

export function ItemCard({ item, children, reasons }: { item: Item; children?: React.ReactNode; reasons?: string[] }) {
  const snippet = item.kind === 'text' ? item.body_text : item.description
  return (
    <article className={`card card--${item.kind}${item.dusted_at ? ' card--dusty' : ''}`}>
      <Link to={`/item/${item.id}`} className="card__link">
        {item.thumb_url ? (
          <div className="card__thumb">
            <img src={item.thumb_url} alt={item.alt_text} loading="lazy" />
          </div>
        ) : (
          <div className="card__thumb card__thumb--empty" aria-hidden="true">
            <Icon name={KIND_ICONS[item.kind]} size={34} />
          </div>
        )}
        <div className="card__body">
          <div className="card__meta">
            <span className="badge">
              <Icon name={KIND_ICONS[item.kind]} size={14} /> {KIND_LABELS[item.kind]}
            </span>
            <span className="card__source">{sourceLabel(item)}</span>
          </div>
          <h3 className="card__title">{displayTitle(item)}</h3>
          {snippet && <p className="card__snippet">{snippet}</p>}
          {reasons && reasons.length > 0 && (
            <p className="card__why">
              <Icon name="sparkle" size={14} /> {reasons.join(' · ')}
            </p>
          )}
          <div className="card__foot">
            <span>
              <Icon name="clock" size={13} /> {relativeDate(item.created_at)}
            </span>
            {item.dusted_at ? (
              <span className="status status--dusty">
                <Icon name="archive" size={13} /> Dusty Shelf
              </span>
            ) : item.status === 'cart' ? (
              <span className="status status--cart">
                <Icon name="inbox" size={13} /> Unsorted
              </span>
            ) : (
              <span className="status status--shelved">
                <Icon name="shelf" size={13} /> {item.shelves.map((s) => s.name).join(', ')}
              </span>
            )}
          </div>
        </div>
      </Link>
      {children && <div className="card__actions">{children}</div>}
    </article>
  )
}

export function ItemGrid({ items, empty }: { items: Item[]; empty?: React.ReactNode }) {
  if (!items.length) return <>{empty}</>
  return (
    <div className="grid">
      {items.map((it) => (
        <ItemCard key={it.id} item={it} />
      ))}
    </div>
  )
}
