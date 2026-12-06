import { useSettings } from '../settings'
import { MoleSays } from '../components/Mole'

const SIZES = [
  [0.9, 'Small'],
  [1, 'Default'],
  [1.15, 'Large'],
  [1.3, 'Larger'],
  [1.5, 'Largest'],
] as const

export function SettingsPage() {
  const { settings, update } = useSettings()
  return (
    <section className="settings">
      <div className="page-head">
        <h1>{settings.plainMode ? 'Settings' : 'Comfort settings'}</h1>
        <p className="page-sub">Make Babel easier to read and use. Saved on this device.</p>
      </div>

      <fieldset className="panel">
        <legend className="panel__title">Text size</legend>
        <div className="size-options">
          {SIZES.map(([v, name]) => (
            <label key={v} className={`size-option ${settings.textScale === v ? 'size-option--on' : ''}`}>
              <input type="radio" name="size" checked={settings.textScale === v} onChange={() => update({ textScale: v })} />
              <span style={{ fontSize: `${v}rem` }}>Aa</span>
              <span>{name}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="panel">
        <Toggle
          label="High contrast"
          hint="Black and white with strong outlines."
          checked={settings.highContrast}
          onChange={(v) => update({ highContrast: v })}
        />
        <Toggle
          label="Reduce motion"
          hint="Stops Babel’s animations and page transitions."
          checked={settings.reduceMotion}
          onChange={(v) => update({ reduceMotion: v })}
        />
        <Toggle
          label="Plain mode"
          hint="Hides the mole and uses plain names (Inbox, Collections, Projects)."
          checked={settings.plainMode}
          onChange={(v) => update({ plainMode: v })}
        />
      </div>

      <MoleSays mood="happy">Thanks for making the library comfortable!</MoleSays>
    </section>
  )
}

function Toggle({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) {
  const id = label.toLowerCase().replace(/\s+/g, '-')
  return (
    <div className="toggle-row">
      <div>
        <label htmlFor={id} className="toggle-row__label">
          {label}
        </label>
        <p className="hint" id={`${id}-hint`}>
          {hint}
        </p>
      </div>
      <button
        id={id}
        role="switch"
        aria-checked={checked}
        aria-describedby={`${id}-hint`}
        className={`switch ${checked ? 'switch--on' : ''}`}
        onClick={() => onChange(!checked)}
      >
        <span className="switch__knob" />
        <span className="switch__text">{checked ? 'On' : 'Off'}</span>
      </button>
    </div>
  )
}
