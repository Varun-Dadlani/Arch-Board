import { useEffect } from 'react'
import { FiX } from 'react-icons/fi'

export default function Toast({ notification, onDismiss }) {
  useEffect(() => {
    if (!notification) return undefined
    const timeout = window.setTimeout(onDismiss, notification.kind === 'error' ? 8000 : 5000)
    return () => window.clearTimeout(timeout)
  }, [notification, onDismiss])

  if (!notification) return null

  return (
    <div className="toast-layer">
      <div className={`toast toast--${notification.kind}`}>
        <span role={notification.kind === 'error' ? 'alert' : 'status'}>{notification.message}</span>
        <button type="button" aria-label="Dismiss notification" onClick={onDismiss}>
          <FiX aria-hidden="true" />
        </button>
      </div>
    </div>
  )
}
