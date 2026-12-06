// Toasts with an optional Undo action. Babel never makes a change you can't take back.
import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from 'react'

interface Toast {
  id: number
  message: string
  undo?: () => void | Promise<void>
}

const Ctx = createContext<(message: string, undo?: Toast['undo']) => void>(() => {})

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const next = useRef(1)

  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])

  const show = useCallback(
    (message: string, undo?: Toast['undo']) => {
      const id = next.current++
      setToasts((t) => [...t.slice(-2), { id, message, undo }])
      window.setTimeout(() => dismiss(id), undo ? 9000 : 4500)
    },
    [dismiss],
  )

  return (
    <Ctx.Provider value={show}>
      {children}
      <div className="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className="toast">
            <span>{t.message}</span>
            {t.undo && (
              <button
                className="btn btn--small btn--light"
                onClick={async () => {
                  dismiss(t.id)
                  await t.undo?.()
                }}
              >
                Undo
              </button>
            )}
            <button className="toast__close" aria-label="Dismiss" onClick={() => dismiss(t.id)}>
              ×
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export const useToast = () => useContext(Ctx)
