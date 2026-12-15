import { useEffect, useState } from 'react'
import { Check, Inbox, MailOpen, Plus, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { libraryApi, type Recommendation } from '@/api/library'
import { notifySocialChanged } from '@/api/social'
import { WorkCover, MEDIA_TYPE_LABELS } from '@/components/media/WorkCover'
import { describeApiError } from '@/utils/apiError'

// 1 polecenie, 2 polecenia, 5 poleceń, 22 polecenia
const recommendationsLabel = (count: number) => {
  if (count === 1) return 'polecenie'
  const lastDigit = count % 10
  const lastTwo = count % 100
  return lastDigit >= 2 && lastDigit <= 4 && (lastTwo < 12 || lastTwo > 14) ? 'polecenia' : 'poleceń'
}

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('pl-PL', { day: 'numeric', month: 'long', year: 'numeric' })

interface InboxPageProps {
  onSelectMedia: (id: number) => void
  onOpenProfile: (username: string) => void
}

export const InboxPage = ({ onSelectMedia, onOpenProfile }: InboxPageProps) => {
  const [items, setItems] = useState<Recommendation[]>([])
  const [total, setTotal] = useState(0)
  const [nextPage, setNextPage] = useState<number | null>(null)
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // Recommendations whose work was added during this visit.
  const [added, setAdded] = useState<Set<number>>(new Set())
  const [busyId, setBusyId] = useState<number | null>(null)

  const load = async (page: number) => {
    setIsLoading(true)
    try {
      const data = await libraryApi.getRecommendationsPage(page, unreadOnly)
      setItems((current) => (page === 1 ? data.results : [...current, ...data.results]))
      setTotal(data.count)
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
  }, [unreadOnly])

  const replace = (updated: Recommendation) =>
    setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)))

  const run = async (id: number, action: () => Promise<void>) => {
    setBusyId(id)
    setError(null)
    try {
      await action()
      notifySocialChanged()
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setBusyId(null)
    }
  }

  const markRead = (item: Recommendation) =>
    run(item.id, async () => replace(await libraryApi.markRecommendationRead(item.id)))

  const addToLibrary = (item: Recommendation) =>
    run(item.id, async () => {
      await libraryApi.addRecommendationToLibrary(item.id)
      setAdded((current) => new Set(current).add(item.id))
      replace({ ...item, read_at: item.read_at ?? new Date().toISOString() })
    })

  const remove = (item: Recommendation) =>
    run(item.id, async () => {
      await libraryApi.deleteRecommendation(item.id)
      setItems((current) => current.filter((other) => other.id !== item.id))
      setTotal((current) => current - 1)
    })

  const openWork = (item: Recommendation) => {
    if (!item.read_at) void markRead(item)
    onSelectMedia(item.work)
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-[#3B2A1E]">Skrzynka</h1>
          <p className="text-sm text-[#7D6149]">Dzieła, które polecili Ci znajomi.</p>
        </div>
        <div className="flex rounded-lg border border-[#D5C5B2] bg-[#F3ECE1] p-0.5 text-xs font-semibold">
          {[false, true].map((value) => (
            <button
              key={String(value)}
              type="button"
              onClick={() => setUnreadOnly(value)}
              className={`cursor-pointer rounded-md px-3 py-1.5 transition-colors ${
                unreadOnly === value ? 'bg-[#6B4423] text-[#FAF6F0]' : 'text-[#4A3525] hover:bg-[#E8DEC8]'
              }`}
            >
              {value ? 'Nieprzeczytane' : 'Wszystkie'}
            </button>
          ))}
        </div>
      </div>

      {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      {isLoading && items.length === 0 ? (
        <div className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
          Ładowanie skrzynki...
        </div>
      ) : items.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center">
          <Inbox className="h-8 w-8 text-[#B59C80]" />
          <p className="font-semibold text-[#3B2A1E]">
            {unreadOnly ? 'Wszystko przeczytane' : 'Skrzynka jest pusta'}
          </p>
          <p className="max-w-sm text-sm text-[#7D6149]">
            {unreadOnly
              ? 'Nie masz nieprzeczytanych poleceń.'
              : 'Gdy ktoś ze znajomych poleci Ci książkę, film albo grę, znajdziesz to tutaj.'}
          </p>
        </div>
      ) : (
        <>
          <p className="text-xs text-[#7D6149]">
            {total} {recommendationsLabel(total)}
          </p>
          <ul className="flex flex-col gap-3">
            {items.map((item) => {
              const work = item.work_detail
              const unread = !item.read_at
              const busy = busyId === item.id
              return (
                <li
                  key={item.id}
                  className={`flex gap-4 rounded-xl border p-3 transition-colors ${
                    unread ? 'border-[#B08560] bg-[#F3E6D3] shadow-xs' : 'border-[#D5C5B2] bg-[#FAF6F0]'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => openWork(item)}
                    className="relative h-24 w-16 shrink-0 cursor-pointer overflow-hidden rounded border border-[#CBB9A3]"
                    aria-label={`Otwórz: ${work.title}`}
                  >
                    <WorkCover cover={work.cover} title={work.title} mediaType={work.media_type} />
                  </button>

                  <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                      {unread && (
                        <span className="rounded bg-[#6B4423] px-1.5 py-0.5 text-[10px] font-bold tracking-wide text-[#FAF6F0] uppercase">
                          Nowe
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => openWork(item)}
                        className="cursor-pointer truncate text-left text-sm font-bold text-[#3B2A1E] hover:underline"
                      >
                        {work.title}
                      </button>
                      <span className="text-xs text-[#7D6149]">{MEDIA_TYPE_LABELS[work.media_type]}</span>
                    </div>

                    <p className="text-xs text-[#7D6149]">
                      Od{' '}
                      <button
                        type="button"
                        onClick={() => onOpenProfile(item.sender)}
                        className="cursor-pointer font-semibold text-[#6B4423] hover:underline"
                      >
                        {item.sender}
                      </button>{' '}
                      · {formatDate(item.created_at)}
                    </p>

                    {item.message && (
                      <p className="rounded-lg bg-[#FAF6F0]/70 px-3 py-2 text-sm whitespace-pre-line text-[#4A3525] italic">
                        „{item.message}”
                      </p>
                    )}

                    <div className="mt-auto flex flex-wrap gap-1.5 pt-1">
                      {added.has(item.id) ? (
                        <span className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-semibold text-[#6B4423]">
                          <Check className="h-3.5 w-3.5" />W bibliotece
                        </span>
                      ) : (
                        <Button
                          size="sm"
                          disabled={busy}
                          onClick={() => void addToLibrary(item)}
                          className="h-7 gap-1 bg-[#6B4423] text-xs text-[#FAF6F0] hover:bg-[#54341A]"
                        >
                          <Plus className="h-3.5 w-3.5" />
                          Dodaj do biblioteki
                        </Button>
                      )}
                      {unread && (
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={busy}
                          onClick={() => void markRead(item)}
                          className="h-7 gap-1 border-[#D5C5B2] bg-[#FAF6F0] text-xs text-[#4A3525] hover:bg-[#E8DEC8]"
                        >
                          <MailOpen className="h-3.5 w-3.5" />
                          Oznacz jako przeczytane
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={busy}
                        onClick={() => void remove(item)}
                        title="Usuń polecenie"
                        className="ml-auto h-7 gap-1 text-xs text-[#7D6149] hover:bg-[#E8DEC8] hover:text-destructive"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Usuń
                      </Button>
                    </div>
                  </div>
                </li>
              )
            })}
          </ul>

          {nextPage && (
            <Button
              variant="outline"
              disabled={isLoading}
              onClick={() => void load(nextPage)}
              className="mx-auto border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
            >
              {isLoading ? 'Ładowanie...' : 'Pokaż starsze'}
            </Button>
          )}
        </>
      )}
    </div>
  )
}
