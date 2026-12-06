// Voice input via the browser's Web Speech API. Speaks into any text field.
// Note: in Chrome/Edge the browser's speech service may process audio in the cloud;
// the button's tooltip says so. Hidden entirely where the API doesn't exist (e.g. Firefox).
import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'

interface Recognition {
  lang: string
  interimResults: boolean
  continuous: boolean
  start(): void
  stop(): void
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null
  onend: (() => void) | null
  onerror: ((e: { error: string }) => void) | null
}

function getCtor(): (new () => Recognition) | null {
  const w = window as unknown as Record<string, unknown>
  return (w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null) as (new () => Recognition) | null
}

export const voiceSupported = () => typeof window !== 'undefined' && !!getCtor()

/** Mic button. Calls onText with the running transcript (prefix + what's been said so far). */
export function VoiceButton({ value, onText, label = 'Speak instead of typing' }: { value: string; onText: (t: string) => void; label?: string }) {
  const [listening, setListening] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const rec = useRef<Recognition | null>(null)
  const prefix = useRef('')

  useEffect(() => () => rec.current?.stop(), [])

  if (!voiceSupported()) return null

  function toggle() {
    if (listening) {
      rec.current?.stop()
      return
    }
    const Ctor = getCtor()!
    const r = new Ctor()
    r.lang = navigator.language || 'en-US' // people can speak in their own language
    r.interimResults = true
    r.continuous = false
    prefix.current = value ? value.replace(/\s*$/, ' ') : ''
    r.onresult = (e) => {
      let text = ''
      for (let i = 0; i < e.results.length; i++) text += e.results[i][0].transcript
      onText(prefix.current + text)
    }
    r.onerror = (e) => setError(e.error === 'not-allowed' ? 'Microphone permission was denied.' : `Voice input stopped (${e.error}).`)
    r.onend = () => setListening(false)
    rec.current = r
    setError(null)
    setListening(true)
    r.start()
  }

  return (
    <span className="voice">
      <button
        type="button"
        className={`icon-btn voice__btn ${listening ? 'voice__btn--on' : ''}`}
        aria-pressed={listening}
        aria-label={listening ? 'Stop listening' : label}
        title={`${listening ? 'Listening… click to stop' : label}. Uses your browser's speech recognition, which may process audio online.`}
        onClick={toggle}
      >
        <Icon name="mic" size={20} />
        {listening && <span className="voice__live">Listening…</span>}
      </button>
      {error && (
        <span className="voice__error" role="alert">
          {error}
        </span>
      )}
    </span>
  )
}
