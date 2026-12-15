import { useEffect, useState } from 'react'
import { libraryApi } from '@/api/library'
import { SOCIAL_CHANGED_EVENT, socialApi } from '@/api/social'

const REFRESH_MS = 60_000

export interface SocialCounts {
  unreadRecommendations: number
  friendRequests: number
}

const EMPTY: SocialCounts = { unreadRecommendations: 0, friendRequests: 0 }

/** The numbers for the header badges. Refreshed every minute, on focus and after social actions. */
export const useSocialCounts = (enabled: boolean): SocialCounts => {
  const [counts, setCounts] = useState<SocialCounts>(EMPTY)

  useEffect(() => {
    if (!enabled) {
      setCounts(EMPTY)
      return
    }
    let cancelled = false
    const refresh = () => {
      // A hidden tab does not need fresh numbers; focus refreshes them.
      if (document.visibilityState === 'hidden') return
      Promise.all([libraryApi.getUnreadRecommendationsCount(), socialApi.getRequestCount()])
        .then(([unread, requests]) => {
          if (!cancelled) setCounts({ unreadRecommendations: unread.count, friendRequests: requests.count })
        })
        .catch(() => {
          // The badges are a hint; a failed refresh keeps the last numbers.
        })
    }
    refresh()
    const timer = window.setInterval(refresh, REFRESH_MS)
    window.addEventListener('focus', refresh)
    window.addEventListener(SOCIAL_CHANGED_EVENT, refresh)
    return () => {
      cancelled = true
      window.clearInterval(timer)
      window.removeEventListener('focus', refresh)
      window.removeEventListener(SOCIAL_CHANGED_EVENT, refresh)
    }
  }, [enabled])

  return counts
}
