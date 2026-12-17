import { useEffect, useState } from 'react'
import { BookCheck, MessageSquareText, Plus, Star, Users } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { socialApi, type Activity, type FeedItem } from '@/api/social'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { UserAvatar } from '@/components/profile/UserAvatar'
import { describeApiError } from '@/utils/apiError'
import { MouseLoader } from '@/components/layout/MouseLoader'

// Short labels without a verb, so they need no grammatical gender.
const ACTIVITY_LABELS: Record<Activity, { text: string; icon: typeof Plus }> = {
  added: { text: 'Dodane do biblioteki', icon: Plus },
  finished: { text: 'Ukończone', icon: BookCheck },
  rated: { text: 'Ocena', icon: Star },
  reviewed: { text: 'Nowa recenzja', icon: MessageSquareText },
}

const relativeTime = new Intl.RelativeTimeFormat('pl', { numeric: 'auto' })

// "5 minut temu", "wczoraj", "3 tygodnie temu"
const timeAgo = (iso: string): string => {
  const seconds = (new Date(iso).getTime() - Date.now()) / 1000
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ['minute', 60],
    ['hour', 3600],
    ['day', 86400],
    ['week', 604800],
    ['month', 2629800],
    ['year', 31557600],
  ]
  if (Math.abs(seconds) < 60) return 'przed chwilą'
  let unit: Intl.RelativeTimeFormatUnit = 'minute'
  let size = 60
  for (const [name, length] of steps) {
    if (Math.abs(seconds) < length) break
    unit = name
    size = length
  }
  return relativeTime.format(Math.round(seconds / size), unit)
}

interface FriendsFeedProps {
  onSelectMedia?: (id: number) => void
  onOpenProfile: (username: string) => void
}

/** "Co słychać u znajomych": the newest activity of the user's friends. */
export const FriendsFeed = ({ onSelectMedia, onOpenProfile }: FriendsFeedProps) => {
  const [items, setItems] = useState<FeedItem[]>([])
  const [nextPage, setNextPage] = useState<number | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = async (page: number) => {
    setIsLoading(true)
    try {
      const data = await socialApi.getFeed(page)
      setItems((current) => (page === 1 ? data.results : [...current, ...data.results]))
      setNextPage(data.next ? page + 1 : null)
      setError(null)
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    void load(1)
  }, [])

  return (
    <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
      <h2 className="mb-4 text-lg font-bold text-[#3B2A1E]">Co słychać u znajomych</h2>

      {error && <div className="mb-3 rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      {isLoading && items.length === 0 ? (
        <div className="py-4 text-center text-sm"><MouseLoader size={32} /></div>
      ) : items.length === 0 && !error ? (
        <div className="flex flex-col items-center gap-1.5 py-4 text-center">
          <Users className="h-7 w-7 text-[#B59C80]" />
          <p className="text-sm text-[#7D6149]">
            Na razie cisza. Zaproś znajomych (Społeczność → Użytkownicy), a zobaczysz tu, co czytają, oglądają i w co grają.
          </p>
        </div>
      ) : (
        <>
          <ul className="flex flex-col gap-2.5">
            {items.map((item) => {
              const work = item.work_detail
              // A rating that was taken back later: what is left is the work in the library.
              const activity = item.activity === 'rated' && !item.rating ? 'added' : item.activity
              const label = ACTIVITY_LABELS[activity]
              const Icon = label.icon
              return (
                <li key={item.id} className="flex gap-3 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-2.5">
                  <button
                    type="button"
                    onClick={() => onSelectMedia?.(work.id)}
                    className="relative h-16 w-11 shrink-0 cursor-pointer overflow-hidden rounded border border-[#CBB9A3]"
                    aria-label={`Otwórz: ${work.title}`}
                  >
                    <WorkCover cover={work.cover} title={work.title} mediaType={work.media_type} />
                  </button>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-[#7D6149]">
                      <button
                        type="button"
                        onClick={() => onOpenProfile(item.user.username)}
                        className="flex cursor-pointer items-center gap-1.5 font-semibold text-[#6B4423] hover:underline"
                      >
                        <UserAvatar username={item.user.username} avatar={item.user.avatar} className="h-5 w-5 text-[10px]" />
                        {item.user.username}
                      </button>
                      <span className="inline-flex items-center gap-1 rounded bg-[#E8DEC8] px-1.5 py-0.5 text-[11px] font-semibold text-[#6B4423]">
                        <Icon className="h-3 w-3" />
                        {label.text}
                        {activity === 'rated' ? ` ${item.rating}/5` : ''}
                      </span>
                      <span>{timeAgo(item.activity_at)}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => onSelectMedia?.(work.id)}
                      className="mt-1 block max-w-full cursor-pointer truncate text-left text-sm font-bold text-[#3B2A1E] hover:underline"
                    >
                      {work.title}
                    </button>
                    <p className="text-[11px] text-[#7D6149]">
                      {MEDIA_TYPE_LABELS[work.media_type]}
                      {work.creators.length > 0 && ` · ${work.creators.join(', ')}`}
                    </p>
                    {item.activity === 'reviewed' && item.review && (
                      <p className="mt-1 line-clamp-2 text-xs text-[#4A3525] italic">„{item.review}”</p>
                    )}
                  </div>
                </li>
              )
            })}
          </ul>
          {nextPage && (
            <div className="mt-3 text-center">
              <Button
                variant="outline"
                size="sm"
                disabled={isLoading}
                onClick={() => void load(nextPage)}
                className="border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                {isLoading ? <MouseLoader inline size={16} /> : 'Pokaż więcej'}
              </Button>
            </div>
          )}
        </>
      )}
    </section>
  )
}
