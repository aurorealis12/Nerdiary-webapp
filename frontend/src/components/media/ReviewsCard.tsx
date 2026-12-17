import { useEffect, useState } from 'react'
import { MessageSquarePlus, Pencil, ThumbsUp } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { UserAvatar } from '@/components/profile/UserAvatar'
import { Stars } from '@/components/library/Stars'
import { worksApi, type Review, type ReviewOrdering } from '@/api/works'
import { describeApiError } from '@/utils/apiError'
import { MouseLoader } from '@/components/layout/MouseLoader'

interface ReviewsCardProps {
  workId: number
  workTitle: string
  loggedIn: boolean
  // Changes when the user saves their entry, so that their review shows up.
  reloadKey: number
  onWriteReview: () => void
  // Opens the author's profile; without it the name is plain text.
  onOpenProfile?: (username: string) => void
}

const TABS: { value: ReviewOrdering; label: string }[] = [
  { value: 'popular', label: 'Popularne' },
  { value: 'new', label: 'Nowe' },
]

const formatDate = (iso: string) => new Date(iso).toLocaleDateString('pl-PL')

export const ReviewsCard = ({
  workId,
  workTitle,
  loggedIn,
  reloadKey,
  onWriteReview,
  onOpenProfile,
}: ReviewsCardProps) => {
  const [ordering, setOrdering] = useState<ReviewOrdering>('popular')
  const [reviews, setReviews] = useState<Review[]>([])
  const [page, setPage] = useState(1)
  const [hasMore, setHasMore] = useState(false)
  const [isLoading, setIsLoading] = useState(loggedIn)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!loggedIn) return undefined
    let cancelled = false
    setIsLoading(true)
    worksApi
      .getReviews(workId, ordering)
      .then((data) => {
        if (cancelled) return
        setReviews(data.results)
        setHasMore(Boolean(data.next))
        setPage(1)
        setError(null)
      })
      .catch((err) => {
        if (!cancelled) setError(describeApiError(err))
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [workId, ordering, loggedIn, reloadKey])

  const loadMore = async () => {
    try {
      const data = await worksApi.getReviews(workId, ordering, page + 1)
      setReviews((current) => [...current, ...data.results.filter((item) => !current.some((c) => c.id === item.id))])
      setHasMore(Boolean(data.next))
      setPage(page + 1)
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  const toggleLike = async (review: Review) => {
    try {
      const state = review.liked ? await worksApi.unlikeReview(review.id) : await worksApi.likeReview(review.id)
      setReviews((current) => current.map((item) => (item.id === review.id ? { ...item, ...state } : item)))
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  const hasOwnReview = reviews.some((review) => review.is_mine)

  return (
    <Card className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs lg:col-span-7">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-xl font-bold text-[#3B2A1E]">Opinie o {workTitle}</CardTitle>
          {loggedIn && (
            <div className="flex overflow-hidden rounded-lg border border-[#D5C5B2]" role="group" aria-label="Kolejność">
              {TABS.map((tab) => (
                <button
                  key={tab.value}
                  type="button"
                  aria-pressed={ordering === tab.value}
                  onClick={() => setOrdering(tab.value)}
                  className={`cursor-pointer px-3 py-1 text-xs font-semibold transition-colors ${
                    ordering === tab.value ? 'bg-[#6B4423] text-[#FAF6F0]' : 'bg-[#FAF6F0] text-[#4A3525] hover:bg-[#E8DEC8]'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          )}
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {!loggedIn ? (
          <p className="text-sm text-[#7D6149]">Zaloguj się, aby czytać i pisać opinie.</p>
        ) : (
          <>
            {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

            {isLoading ? (
              <div className="py-2 text-center text-sm"><MouseLoader label="Ładowanie opinii..." size={32} /></div>
            ) : reviews.length === 0 ? (
              <div className="flex flex-col items-start gap-3 text-sm text-[#7D6149]">
                <p>Nikt jeszcze nie napisał recenzji tego dzieła. Możesz być pierwsza lub pierwszy.</p>
                <Button onClick={onWriteReview} className="gap-1.5 text-xs">
                  <MessageSquarePlus />
                  Napisz recenzję
                </Button>
              </div>
            ) : (
              <>
                {reviews.map((review) => (
                  <article key={review.id} className="rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <UserAvatar username={review.user.username} avatar={review.user.avatar} className="h-8 w-8 text-xs" />
                        <div>
                          <div className="flex items-center gap-2">
                            {onOpenProfile ? (
                              <button
                                type="button"
                                onClick={() => onOpenProfile(review.user.username)}
                                className="text-sm font-bold text-[#3B2A1E] hover:text-[#6B4423] hover:underline"
                              >
                                {review.user.username}
                              </button>
                            ) : (
                              <span className="text-sm font-bold text-[#3B2A1E]">{review.user.username}</span>
                            )}
                            {review.is_mine && (
                              <span className="rounded bg-[#E8DEC8] px-1.5 py-0.5 text-[10px] font-semibold text-[#6B4423]">
                                Twoja recenzja
                              </span>
                            )}
                          </div>
                          {review.rating && <Stars value={review.rating} className="h-3 w-3" />}
                        </div>
                      </div>
                      {review.is_mine && (
                        <Button variant="ghost" size="sm" onClick={onWriteReview} className="gap-1 text-xs text-[#6B4423]">
                          <Pencil />
                          Edytuj
                        </Button>
                      )}
                    </div>

                    <p className="mt-2.5 text-sm leading-relaxed whitespace-pre-line text-[#3B2A1E]">{review.review}</p>

                    <div className="mt-3 flex items-center justify-between border-t border-[#E8DEC8] pt-2 text-xs text-[#7D6149]">
                      {review.is_mine ? (
                        <span className="flex items-center gap-1">
                          <ThumbsUp className="h-3.5 w-3.5" />
                          {review.like_count}
                        </span>
                      ) : (
                        <button
                          type="button"
                          aria-pressed={review.liked}
                          onClick={() => void toggleLike(review)}
                          className={`flex cursor-pointer items-center gap-1 font-medium transition-colors ${
                            review.liked ? 'text-[#6B4423]' : 'hover:text-[#3B2A1E]'
                          }`}
                        >
                          <ThumbsUp className={`h-3.5 w-3.5 ${review.liked ? 'fill-[#6B4423]' : ''}`} />
                          Lubię to! {review.like_count}
                        </button>
                      )}
                      <span title="Data dodania dzieła do biblioteki">{formatDate(review.added_at)}</span>
                    </div>
                  </article>
                ))}

                {hasMore && (
                  <Button variant="outline" size="sm" onClick={() => void loadMore()} className="w-full">
                    Pokaż więcej
                  </Button>
                )}

                {!hasOwnReview && !hasMore && (
                  <Button variant="outline" size="sm" onClick={onWriteReview} className="gap-1.5 text-xs">
                    <MessageSquarePlus />
                    Dodaj swoją recenzję
                  </Button>
                )}
              </>
            )}
          </>
        )}
      </CardContent>
    </Card>
  )
}
