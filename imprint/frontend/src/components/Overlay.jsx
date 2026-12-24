import { useEffect, useRef } from 'react'
import './Overlay.css'

/** A modal card above the page. Without onClose it cannot be dismissed. */
export default function Overlay({ label, onClose, children }) {
  const dialog = useRef(null)

  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])

  return (
    <dialog
      ref={dialog}
      className="overlay"
      aria-label={label}
      onKeyDown={(event) => {
        if (event.key !== 'Escape') return
        event.preventDefault()
        onClose?.()
      }}
    >
      {children}
    </dialog>
  )
}
