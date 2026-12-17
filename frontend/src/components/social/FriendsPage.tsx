import { useEffect, useState, type ReactNode } from 'react'
import { Check, Search, UserMinus, Users, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  notifySocialChanged,
  socialApi,
  type Friend,
  type FriendRequest,
  type PublicUser,
} from '@/api/social'
import { UserAvatar } from '@/components/profile/UserAvatar'
import { describeApiError } from '@/utils/apiError'
import { MouseLoader } from '@/components/layout/MouseLoader'

type Tab = 'friends' | 'requests'

const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString('pl-PL', { day: 'numeric', month: 'long', year: 'numeric' })

interface FriendsPageProps {
  onOpenProfile: (username: string) => void
}

const EmptyState = ({ title, text }: { title: string; text: string }) => (
  <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-[#D5C5B2] bg-[#F3ECE1] p-8 text-center">
    <Users className="h-8 w-8 text-[#B59C80]" />
    <p className="font-semibold text-[#3B2A1E]">{title}</p>
    <p className="max-w-sm text-sm text-[#7D6149]">{text}</p>
  </div>
)

interface PersonRowProps {
  user: PublicUser
  detail: string
  onOpenProfile: (username: string) => void
  children: ReactNode
}

const PersonRow = ({ user, detail, onOpenProfile, children }: PersonRowProps) => (
  <li className="flex items-center gap-3 rounded-xl border border-[#D5C5B2] bg-[#FAF6F0] p-3">
    <button type="button" onClick={() => onOpenProfile(user.username)} className="cursor-pointer">
      <UserAvatar username={user.username} avatar={user.avatar} className="h-10 w-10 text-sm" />
    </button>
    <div className="min-w-0 flex-1">
      <button
        type="button"
        onClick={() => onOpenProfile(user.username)}
        className="block max-w-full cursor-pointer truncate text-left text-sm font-bold text-[#3B2A1E] hover:underline"
      >
        {user.username}
      </button>
      <p className="text-xs text-[#7D6149]">{detail}</p>
    </div>
    <div className="flex shrink-0 flex-wrap justify-end gap-1.5">{children}</div>
  </li>
)

const FriendsTab = ({ onOpenProfile }: FriendsPageProps) => {
  const [search, setSearch] = useState('')
  const [friends, setFriends] = useState<Friend[]>([])
  const [total, setTotal] = useState(0)
  const [nextPage, setNextPage] = useState<number | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [confirming, setConfirming] = useState<string | null>(null)

  const load = async (page: number, needle: string) => {
    setIsLoading(true)
    try {
      const data = await socialApi.getFriends({ search: needle, page })
      setFriends((current) => (page === 1 ? data.results : [...current, ...data.results]))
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
    const needle = search.trim()
    const timer = window.setTimeout(() => void load(1, needle), needle ? 250 : 0)
    return () => window.clearTimeout(timer)
  }, [search])

  const remove = async (username: string) => {
    setError(null)
    try {
      await socialApi.removeFriend(username)
      setFriends((current) => current.filter((friend) => friend.user.username !== username))
      setTotal((current) => current - 1)
      setConfirming(null)
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="relative max-w-sm">
        <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#7D6149]" />
        <Input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Szukaj wśród znajomych"
          aria-label="Szukaj wśród znajomych"
          className="pl-8"
        />
      </div>

      {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      {isLoading && friends.length === 0 ? (
        <div className="p-6 text-center text-sm"><MouseLoader label="Ładowanie znajomych..." /></div>
      ) : friends.length === 0 ? (
        search.trim() ? (
          <EmptyState title="Brak wyników" text="Nikt z Twoich znajomych nie ma takiej nazwy." />
        ) : (
          <EmptyState
            title="Nie masz jeszcze znajomych"
            text="Znajdź ludzi w menu Społeczność → Użytkownicy i wyślij im zaproszenie. Znajomym możesz polecać dzieła."
          />
        )
      ) : (
        <>
          <p className="text-xs text-[#7D6149]">Znajomych: {total}</p>
          <ul className="flex flex-col gap-2">
            {friends.map((friend) => (
              <PersonRow
                key={friend.user.id}
                user={friend.user}
                detail={`Znajomi od ${formatDate(friend.since)}`}
                onOpenProfile={onOpenProfile}
              >
                {confirming === friend.user.username ? (
                  <>
                    <span className="self-center text-xs text-destructive">Usunąć ze znajomych?</span>
                    <Button
                      size="sm"
                      variant="destructive"
                      className="h-7 text-xs"
                      onClick={() => void remove(friend.user.username)}
                    >
                      Usuń
                    </Button>
                    <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => setConfirming(null)}>
                      Nie
                    </Button>
                  </>
                ) : (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setConfirming(friend.user.username)}
                    className="h-7 gap-1 text-xs text-[#7D6149] hover:bg-[#E8DEC8] hover:text-destructive"
                  >
                    <UserMinus className="h-3.5 w-3.5" />
                    Usuń
                  </Button>
                )}
              </PersonRow>
            ))}
          </ul>
          {nextPage && (
            <Button
              variant="outline"
              disabled={isLoading}
              onClick={() => void load(nextPage, search.trim())}
              className="mx-auto border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
            >
              {isLoading ? <MouseLoader inline size={16} /> : 'Pokaż więcej'}
            </Button>
          )}
        </>
      )}
    </div>
  )
}

const RequestsTab = ({ onOpenProfile, onCountChange }: FriendsPageProps & { onCountChange: (count: number) => void }) => {
  const [incoming, setIncoming] = useState<FriendRequest[]>([])
  const [incomingTotal, setIncomingTotal] = useState(0)
  const [outgoing, setOutgoing] = useState<FriendRequest[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // Answered during this visit: username -> what happened, so the row can say so.
  const [answered, setAnswered] = useState<Record<string, 'accepted' | 'declined'>>({})
  const [busy, setBusy] = useState<string | null>(null)

  useEffect(() => {
    // The first 20 of each; 50 sent requests is the limit, and nobody answers hundreds at once.
    Promise.all([socialApi.getRequests('incoming'), socialApi.getRequests('outgoing')])
      .then(([received, sent]) => {
        setIncoming(received.results)
        setIncomingTotal(received.count)
        setOutgoing(sent.results)
      })
      .catch((err) => setError(describeApiError(err)))
      .finally(() => setIsLoading(false))
  }, [])

  const waiting = incomingTotal - Object.keys(answered).length
  useEffect(() => {
    if (!isLoading) onCountChange(waiting)
  }, [isLoading, waiting, onCountChange])

  const answer = async (username: string, accept: boolean) => {
    setBusy(username)
    setError(null)
    try {
      await (accept ? socialApi.acceptRequest(username) : socialApi.declineRequest(username))
      setAnswered((current) => ({ ...current, [username]: accept ? 'accepted' : 'declined' }))
      notifySocialChanged()
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setBusy(null)
    }
  }

  const cancel = async (username: string) => {
    setBusy(username)
    setError(null)
    try {
      await socialApi.cancelRequest(username)
      setOutgoing((current) => current.filter((request) => request.user.username !== username))
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setBusy(null)
    }
  }

  if (isLoading) {
    return (
      <div className="p-6 text-center text-sm">
        <MouseLoader label="Ładowanie zaproszeń..." />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-bold text-[#4A3525]">Otrzymane</h2>
        {incoming.length === 0 ? (
          <EmptyState title="Brak zaproszeń" text="Nikt nie czeka na Twoją odpowiedź." />
        ) : (
          <ul className="flex flex-col gap-2">
            {incoming.map((request) => {
              const username = request.user.username
              const result = answered[username]
              return (
                <PersonRow
                  key={request.user.id}
                  user={request.user}
                  detail={`Zaproszenie z ${formatDate(request.created_at)}`}
                  onOpenProfile={onOpenProfile}
                >
                  {result ? (
                    <span className="self-center text-xs font-semibold text-[#6B4423]">
                      {result === 'accepted' ? 'Jesteście znajomymi' : 'Odrzucono'}
                    </span>
                  ) : (
                    <>
                      <Button
                        size="sm"
                        disabled={busy === username}
                        onClick={() => void answer(username, true)}
                        className="h-7 gap-1 bg-[#6B4423] text-xs text-[#FAF6F0] hover:bg-[#54341A]"
                      >
                        <Check className="h-3.5 w-3.5" />
                        Przyjmij
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={busy === username}
                        onClick={() => void answer(username, false)}
                        className="h-7 gap-1 border-[#D5C5B2] bg-[#FAF6F0] text-xs text-[#4A3525] hover:bg-[#E8DEC8]"
                      >
                        <X className="h-3.5 w-3.5" />
                        Odrzuć
                      </Button>
                    </>
                  )}
                </PersonRow>
              )
            })}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-bold text-[#4A3525]">Wysłane</h2>
        {outgoing.length === 0 ? (
          <p className="text-sm text-[#7D6149]">Nie czekasz na żadną odpowiedź.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {outgoing.map((request) => (
              <PersonRow
                key={request.user.id}
                user={request.user}
                detail={`Wysłano ${formatDate(request.created_at)}`}
                onOpenProfile={onOpenProfile}
              >
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={busy === request.user.username}
                  onClick={() => void cancel(request.user.username)}
                  className="h-7 text-xs text-[#7D6149] hover:bg-[#E8DEC8]"
                >
                  Anuluj zaproszenie
                </Button>
              </PersonRow>
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}

export const FriendsPage = ({
  onOpenProfile,
  initialTab = 'friends',
}: FriendsPageProps & { initialTab?: Tab }) => {
  const [tab, setTab] = useState<Tab>(initialTab)
  const [requestCount, setRequestCount] = useState<number | null>(null)

  useEffect(() => {
    socialApi
      .getRequestCount()
      .then((data) => setRequestCount(data.count))
      .catch(() => setRequestCount(null))
  }, [])

  const tabs: { id: Tab; label: string }[] = [
    { id: 'friends', label: 'Znajomi' },
    { id: 'requests', label: 'Zaproszenia' },
  ]

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-[#3B2A1E]">Znajomi</h1>
        <p className="text-sm text-[#7D6149]">Ludzie, którym możesz polecać dzieła.</p>
      </div>

      <div role="tablist" className="flex w-fit rounded-lg border border-[#D5C5B2] bg-[#F3ECE1] p-0.5 text-sm font-semibold">
        {tabs.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`flex cursor-pointer items-center gap-1.5 rounded-md px-4 py-1.5 transition-colors ${
              tab === id ? 'bg-[#6B4423] text-[#FAF6F0]' : 'text-[#4A3525] hover:bg-[#E8DEC8]'
            }`}
          >
            {label}
            {id === 'requests' && requestCount ? (
              <span
                className={`min-w-5 rounded-full px-1.5 text-center text-[11px] leading-5 ${
                  tab === id ? 'bg-[#FAF6F0] text-[#6B4423]' : 'bg-[#6B4423] text-[#FAF6F0]'
                }`}
              >
                {requestCount}
              </span>
            ) : null}
          </button>
        ))}
      </div>

      {tab === 'friends' ? (
        <FriendsTab onOpenProfile={onOpenProfile} />
      ) : (
        <RequestsTab onOpenProfile={onOpenProfile} onCountChange={setRequestCount} />
      )}
    </div>
  )
}
