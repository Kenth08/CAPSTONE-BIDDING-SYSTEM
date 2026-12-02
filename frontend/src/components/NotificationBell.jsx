import { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { Bell, BellOff, Check, CheckCheck, Circle } from 'lucide-react'
import {
  apiListNotifications, apiMarkNotificationsRead, apiMarkNotificationRead,
  apiMarkNotificationUnread, apiNotificationStream,
} from '../api'
import { linkForRole } from '../utils/workspace'
import { toast } from './ui/Toaster'
import './NotificationBell.css'

// Action verbs that follow an actor name (e.g. "pacia company submitted a bid on ...")
// so the actor can be bolded along with quoted project names and (CODE) references.
const ACTOR_VERBS = ['submitted a bid on', 'updated their bid on', 're-submitted']
const ENTITY_RE = new RegExp(
  `^[^.]+?(?=\\s+(?:${ACTOR_VERBS.join('|')}))|"[^"]+"|\\([A-Z][A-Z0-9-]*\\)`,
  'g'
)

function highlightMessage(message) {
  const parts = []
  let lastIndex = 0
  let match
  ENTITY_RE.lastIndex = 0
  while ((match = ENTITY_RE.exec(message)) !== null) {
    if (match.index > lastIndex) parts.push(message.slice(lastIndex, match.index))
    parts.push(<strong key={match.index}>{match[0]}</strong>)
    lastIndex = match.index + match[0].length
  }
  if (lastIndex < message.length) parts.push(message.slice(lastIndex))
  return parts
}

// How long to wait before trying the live stream again after it failed, and how
// often to poll meanwhile (the fallback when the stream is busy or blocked).
const RETRY_MS = 30_000
const FALLBACK_POLL_MS = 15_000

// Shared bell used by every dashboard. New notifications arrive in REAL TIME:
// the server pushes an event over Server-Sent Events (backend procurement/realtime.py)
// the moment one is created, and the list, unread badge and a toast update with
// no page reload. If the stream can't be opened, the bell polls instead.
export default function NotificationBell() {
  const [items, setItems] = useState([])
  const [open, setOpen] = useState(false)
  const [live, setLive] = useState(false)
  const navigate = useNavigate()
  const latestSeen = useRef(null)   // newest id already shown, so only new ones toast

  const load = useCallback(() => apiListNotifications().then((rows) => {
    setItems(rows)
    if (rows.length && latestSeen.current === null) latestSeen.current = rows[0].id
    return rows
  }).catch(() => []), [])

  // Toast notifications that arrived since the last one we showed.
  const announce = useCallback((fresh = []) => {
    const newer = fresh.filter((n) => latestSeen.current === null || n.id > latestSeen.current)
    if (!newer.length) return
    latestSeen.current = Math.max(...newer.map((n) => n.id))
    newer.slice(0, 3).reverse().forEach((n) => toast.info(n.message))
  }, [])

  useEffect(() => {
    let stopped = false
    let controller = null
    let pollTimer = null
    let retryTimer = null

    const poll = () => load().then((rows) => announce(rows.filter((n) => !n.is_read)))

    const connect = async () => {
      if (stopped || document.hidden) return
      controller = new AbortController()
      try {
        await apiNotificationStream({
          signal: controller.signal,
          onEvent: (name, data) => {
            if (name === 'hello') setLive(true)
            if (name === 'notifications') {
              announce(data.new || [])
              load()
            }
          },
        })
        // The server ends each stream after ~25 s: reconnect straight away.
        if (!stopped) connect()
      } catch (err) {
        if (stopped || err.name === 'AbortError') return
        setLive(false)
        // Busy, offline or blocked: poll until the stream can be tried again.
        poll()
        clearInterval(pollTimer)
        pollTimer = setInterval(() => { if (!document.hidden) poll() }, FALLBACK_POLL_MS)
        clearTimeout(retryTimer)
        retryTimer = setTimeout(() => { clearInterval(pollTimer); connect() }, RETRY_MS)
      }
    }

    // A hidden tab holds no connection; coming back catches up and reconnects.
    const onVisibility = () => {
      if (document.hidden) {
        controller?.abort()
        setLive(false)
      } else {
        load()
        connect()
      }
    }

    load()
    connect()
    document.addEventListener('visibilitychange', onVisibility)
    return () => {
      stopped = true
      controller?.abort()
      clearInterval(pollTimer)
      clearTimeout(retryTimer)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [load, announce])

  const unread = items.filter(n => !n.is_read).length

  // Esc closes the panel.
  useEffect(() => {
    if (!open) return
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false) }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  const setRead = (n, value) => {
    setItems(prev => prev.map(x => x.id === n.id ? { ...x, is_read: value } : x))
    const call = value ? apiMarkNotificationRead : apiMarkNotificationUnread
    call(n.id).catch(() => setItems(prev => prev.map(x => x.id === n.id ? { ...x, is_read: !value } : x)))
  }

  const markAll = () => {
    apiMarkNotificationsRead()
      .then(() => setItems(prev => prev.map(n => ({ ...n, is_read: true }))))
      .catch(() => {})
  }

  const go = (n) => {
    if (!n.is_read) setRead(n, true)
    setOpen(false)
    if (n.link) navigate(linkForRole(n.link))
  }

  return (
    <div className="nbell-wrap">
      <button
        className={`nbell-btn${open ? ' is-open' : ''}`}
        onClick={() => setOpen(o => !o)}
        aria-label={unread > 0 ? `Notifications, ${unread} unread` : 'Notifications'}
        aria-expanded={open}
        aria-haspopup="dialog"
      >
        <Bell size={18} />
        {unread > 0 && <span className="nbell-badge" aria-hidden="true">{unread > 9 ? '9+' : unread}</span>}
      </button>
      {open && (
        <>
          <div className="nbell-backdrop" onClick={() => setOpen(false)} />
          <div className="nbell-dropdown" role="dialog" aria-label="Notifications">
            <div className="nbell-head">
              <span>
                Notifications
                {unread > 0 && <span className="nbell-count">{unread} unread</span>}
              </span>
              <span className="nbell-head-actions">
                <span className={`nbell-live${live ? ' is-live' : ''}`} title={live ? 'Live: new notifications appear instantly' : 'Reconnecting…'}>
                  <Circle size={7} aria-hidden="true" /> {live ? 'Live' : 'Offline'}
                </span>
                {unread > 0 && (
                  <button type="button" className="nbell-markall" onClick={markAll}>
                    <CheckCheck size={13} aria-hidden="true" /> Mark all read
                  </button>
                )}
              </span>
            </div>
            {items.length === 0 ? (
              <div className="nbell-empty">
                <span className="nbell-empty-icon" aria-hidden="true"><BellOff size={18} /></span>
                <span className="nbell-empty-title">You're all caught up</span>
                <span>No notifications yet.</span>
              </div>
            ) : (
              <div className="nbell-list">
                {items.map(n => (
                  <div key={n.id} className={`nbell-item${n.is_read ? '' : ' unread'}`}>
                    <button type="button" className={`nbell-main${n.link ? ' clickable' : ''}`} onClick={() => go(n)}>
                      <span className="nbell-dot" aria-hidden="true" />
                      <span className="nbell-body">
                        <span className="nbell-msg">{highlightMessage(n.message)}</span>
                        <span className="nbell-time">{new Date(n.created_at).toLocaleString('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: 'numeric', minute: '2-digit' })}</span>
                      </span>
                    </button>
                    <button
                      type="button"
                      className="nbell-toggle"
                      onClick={() => setRead(n, !n.is_read)}
                      title={n.is_read ? 'Mark as unread' : 'Mark as read'}
                      aria-label={n.is_read ? 'Mark as unread' : 'Mark as read'}
                    >
                      {n.is_read ? <Circle size={12} /> : <Check size={14} />}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
