import { useCallback, useEffect, useRef, useState } from 'react'
import {
  api,
  subscribePortalEvents,
  type ActiveRunSnapshot,
  type ChatMessage,
  type ChatSession,
  type CompanionStatus,
  type PortalNotificationItem,
  type ProjectItem,
} from '../api/client'

export const PORTAL_RESUME_EVENT = 'donut:foreground-resume'

interface Options {
  enabled: boolean
  activeSessionIdRef: React.MutableRefObject<string | null>
  streamingSessionIdRef: React.MutableRefObject<string | null>
  liveMessagesCacheRef: React.MutableRefObject<Record<string, ChatMessage[]>>
  onSessionsSynced: (sessions: ChatSession[]) => void
  onProjectsSynced: (projects: ProjectItem[]) => void
  onStatusSynced: (status: CompanionStatus) => void
  onActiveMessagesSynced: (sessionId: string, messages: ChatMessage[], hadActiveRun: boolean) => void
  onReattachActiveRun: (sessionId: string, baseMessages: ChatMessage[], run: ActiveRunSnapshot) => void
  onIncomingChatMessage: (sessionId: string, message: ChatMessage) => void
  onAuthExpired: () => void
}

const RESUME_MIN_GAP_MS = 2_500
const LONG_BG_RECONNECT_MS = 12_000

export function usePortalRealtime({
  enabled,
  activeSessionIdRef,
  streamingSessionIdRef,
  liveMessagesCacheRef,
  onSessionsSynced,
  onProjectsSynced,
  onStatusSynced,
  onActiveMessagesSynced,
  onReattachActiveRun,
  onIncomingChatMessage,
  onAuthExpired,
}: Options) {
  const [notifications, setNotifications] = useState<PortalNotificationItem[]>([])
  const [sseNonce, setSseNonce] = useState(0)

  const hiddenAtRef = useRef<number | null>(null)
  const lastSyncAtRef = useRef<number>(0)
  const syncInFlightRef = useRef(false)
  const sseConnectedRef = useRef(false)

  const upsertNotification = useCallback((item: PortalNotificationItem) => {
    setNotifications((prev) => {
      const filtered = prev.filter((n) => n.id !== item.id)
      return [item, ...filtered].slice(0, 20)
    })
  }, [])

  const refreshNotifications = useCallback(async () => {
    try {
      const res = await api.listNotifications(12)
      setNotifications(res.notifications)
    } catch {
      // ignore transient error
    }
  }, [])

  const dismissNotification = useCallback(async (id: string) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id))
    try {
      await api.dismissNotification(id)
    } catch {
      // ignore
    }
  }, [])

  const dismissAllNotifications = useCallback(async () => {
    setNotifications([])
    try {
      await api.dismissAllNotifications()
    } catch {
      // ignore
    }
  }, [])

  const syncAfterResume = useCallback(
    async (force = false) => {
      if (!enabled || syncInFlightRef.current) return
      const now = Date.now()
      if (!force && now - lastSyncAtRef.current < RESUME_MIN_GAP_MS) return
      syncInFlightRef.current = true
      lastSyncAtRef.current = now

      try {
        // Verify session cookie is still valid after long background sleep
        await api.me()
      } catch (err) {
        const msg = err instanceof Error ? err.message : ''
        if (msg.includes('401') || msg.includes('登录') || msg.includes('未登录')) {
          onAuthExpired()
          syncInFlightRef.current = false
          return
        }
      }

      try {
        const [sessRes, projRes, notifRes, statusRes] = await Promise.allSettled([
          api.listSessions(),
          api.listProjects(),
          api.listNotifications(12),
          api.getStatus(),
        ])
        if (sessRes.status === 'fulfilled') onSessionsSynced(sessRes.value.sessions)
        if (projRes.status === 'fulfilled') onProjectsSynced(projRes.value.projects)
        if (notifRes.status === 'fulfilled') setNotifications(notifRes.value.notifications)
        if (statusRes.status === 'fulfilled') onStatusSynced(statusRes.value)

        // Refresh active chat session (and recover any run interrupted while backgrounded)
        const sid = activeSessionIdRef.current
        if (sid) {
          try {
            const msgRes = await api.getMessages(sid)
            if (activeSessionIdRef.current === sid) {
              if (msgRes.active_run && !msgRes.active_run.finished) {
                if (streamingSessionIdRef.current !== sid) {
                  onReattachActiveRun(sid, msgRes.messages, msgRes.active_run)
                }
              } else {
                liveMessagesCacheRef.current[sid] = msgRes.messages
                onActiveMessagesSynced(sid, msgRes.messages, false)
              }
            }
          } catch {
            // ignore transient single-session error
          }
        }

        window.dispatchEvent(new CustomEvent(PORTAL_RESUME_EVENT))
      } finally {
        syncInFlightRef.current = false
      }
    },
    [
      enabled,
      activeSessionIdRef,
      streamingSessionIdRef,
      liveMessagesCacheRef,
      onSessionsSynced,
      onProjectsSynced,
      onStatusSynced,
      onActiveMessagesSynced,
      onReattachActiveRun,
      onAuthExpired,
    ],
  )

  // Initial notifications pull when logged in
  useEffect(() => {
    if (!enabled) {
      setNotifications([])
      return
    }
    refreshNotifications()
  }, [enabled, refreshNotifications])

  // Persistent per-user SSE listener with exponential backoff reconnect
  useEffect(() => {
    if (!enabled) return
    let stopped = false
    let backoffMs = 1500
    let reconnectTimer: number | null = null
    let activeController: AbortController | null = null

    const connect = async () => {
      if (stopped) return
      activeController = new AbortController()
      try {
        const status = await subscribePortalEvents((ev) => {
          if (ev.type === 'connected') {
            sseConnectedRef.current = true
            backoffMs = 1500
          } else if (ev.type === 'banner') {
            upsertNotification(ev.notification)
          } else if (ev.type === 'banner_dismissed') {
            setNotifications((prev) => prev.filter((n) => n.id !== ev.id))
          } else if (ev.type === 'banner_dismissed_all') {
            setNotifications([])
          } else if (ev.type === 'chat_message') {
            onIncomingChatMessage(ev.session_id, ev.message)
          }
        }, activeController.signal)
        sseConnectedRef.current = false
        if (status === 401) {
          onAuthExpired()
          return
        }
      } catch {
        sseConnectedRef.current = false
      }
      if (stopped) return
      reconnectTimer = window.setTimeout(() => {
        backoffMs = Math.min(20_000, Math.round(backoffMs * 1.6))
        connect()
      }, backoffMs)
    }

    connect()

    return () => {
      stopped = true
      sseConnectedRef.current = false
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer)
      activeController?.abort()
    }
  }, [enabled, sseNonce, upsertNotification, onIncomingChatMessage, onAuthExpired])

  // Foreground resume / bfcache pageshow / network reconnect auto-refresh
  useEffect(() => {
    if (!enabled) return

    const handleResume = (forceReconnect = false) => {
      const hiddenFor = hiddenAtRef.current ? Date.now() - hiddenAtRef.current : 0
      hiddenAtRef.current = null
      const shouldForce = forceReconnect || hiddenFor >= LONG_BG_RECONNECT_MS || !sseConnectedRef.current
      if (shouldForce) {
        setSseNonce((n) => n + 1)
      }
      void syncAfterResume(shouldForce)
    }

    const onVisibility = () => {
      if (document.visibilityState === 'hidden') {
        hiddenAtRef.current = Date.now()
      } else if (document.visibilityState === 'visible') {
        handleResume(false)
      }
    }

    const onPageShow = (e: PageTransitionEvent) => {
      if (e.persisted) {
        handleResume(true)
      }
    }

    const onFocus = () => {
      if (document.visibilityState === 'visible') {
        void syncAfterResume(false)
      }
    }

    const onOnline = () => handleResume(true)

    document.addEventListener('visibilitychange', onVisibility)
    window.addEventListener('pageshow', onPageShow)
    window.addEventListener('focus', onFocus)
    window.addEventListener('online', onOnline)
    return () => {
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('pageshow', onPageShow)
      window.removeEventListener('focus', onFocus)
      window.removeEventListener('online', onOnline)
    }
  }, [enabled, syncAfterResume])

  return {
    notifications,
    dismissNotification,
    dismissAllNotifications,
    refreshNotifications,
    syncAfterResume,
  }
}
