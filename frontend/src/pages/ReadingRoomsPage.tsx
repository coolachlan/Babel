import { MoleSays } from '../components/Mole'
import { useLabel } from '../settings'

// Phase 2. The backend already supports it: POST /api/recommend {brief, keep, drop}.
export function ReadingRoomsPage() {
  const label = useLabel()
  return (
    <section>
      <div className="page-head">
        <h1>{label('rooms')}</h1>
        <p className="page-sub">Describe a project and Babel gathers relevant saves from your library.</p>
      </div>
      <MoleSays mood="thinking">
        This wing is still being built (Phase 2). Soon you’ll describe a project, like “a cozy autumn zine”, and I’ll pull
        everything relevant off the shelves for you.
      </MoleSays>
    </section>
  )
}
