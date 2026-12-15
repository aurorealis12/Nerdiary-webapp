import { useEffect, useState } from 'react'
import { MessageSquareText } from 'lucide-react'
import { socialApi, type FriendEntry } from '@/api/social'
import { STATUS_LABELS } from '@/components/library/constants'
import { Stars } from '@/components/library/Stars'
import { UserAvatar } from '@/components/profile/UserAvatar'

interface WorkFriendsCardProps {
  workId: number
  onOpenProfile: (username: string) => void
}

/** "Znajomi, którzy to mają". Shows nothing until at least one friend has the work. */
export const WorkFriendsCard = ({ workId, onOpenProfile }: WorkFriendsCardProps) => {
  const [friends, setFriends] = useState<FriendEntry[]>([])
  const [total, setTotal] = useState(0)

  useEffect(() => {
    let cancelled = false
    socialApi
      .getWorkFriends(workId)
      .then((data) => {
        if (cancelled) return
        setFriends(data.results)
        setTotal(data.count)
      })
      // A hint, not the content of the page: without it the page works as before.
      .catch(() => !cancelled && setFriends([]))
    return () => {
      cancelled = true
    }
  }, [workId])

  if (friends.length === 0) return null

  return (
    <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
      <h2 className="mb-3 text-lg font-bold text-[#3B2A1E]">
        Znajomi, którzy to mają <span className="text-sm font-medium text-[#7D6149]">({total})</span>
      </h2>
      <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {friends.map((entry) => (
          <li key={entry.id}>
            <button
              type="button"
              onClick={() => onOpenProfile(entry.user.username)}
              className="flex w-full cursor-pointer items-center gap-3 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-2.5 text-left transition-colors hover:border-[#8C5A3C]"
            >
              <UserAvatar username={entry.user.username} avatar={entry.user.avatar} className="h-9 w-9 text-sm" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-bold text-[#3B2A1E]">{entry.user.username}</p>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-[#7D6149]">
                  <span className="rounded bg-[#E8DEC8] px-1.5 py-0.5 font-semibold text-[#6B4423]">
                    {STATUS_LABELS[entry.status]}
                  </span>
                  {entry.rating !== null && <Stars value={entry.rating} className="h-3 w-3" />}
                  {entry.has_review && (
                    <span className="inline-flex items-center gap-0.5" title="Napisano recenzję">
                      <MessageSquareText className="h-3 w-3" />
                      recenzja
                    </span>
                  )}
                </div>
              </div>
            </button>
          </li>
        ))}
      </ul>
      {total > friends.length && (
        <p className="mt-2 text-xs text-[#7D6149]">i {total - friends.length} więcej</p>
      )}
    </section>
  )
}
