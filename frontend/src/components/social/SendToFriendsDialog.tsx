import { useEffect, useState, type SubmitEvent } from 'react'
import { Check, Search, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { libraryApi } from '@/api/library'
import { socialApi, type PublicUser } from '@/api/social'
import { UserAvatar } from '@/components/profile/UserAvatar'
import { describeApiError } from '@/utils/apiError'
import { MouseLoader } from '@/components/layout/MouseLoader'

const MAX_MESSAGE = 500

interface SendToFriendsDialogProps {
  workId: number
  workTitle: string
  onClose: () => void
}

type Outcome = { username: string; error: string | null }

export const SendToFriendsDialog = ({ workId, workTitle, onClose }: SendToFriendsDialogProps) => {
  const [search, setSearch] = useState('')
  const [friends, setFriends] = useState<PublicUser[]>([])
  const [hasAnyFriends, setHasAnyFriends] = useState<boolean | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [loadError, setLoadError] = useState<string | null>(null)
  // Kept by username, so the choice survives a new search.
  const [selected, setSelected] = useState<PublicUser[]>([])
  const [message, setMessage] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [outcomes, setOutcomes] = useState<Outcome[] | null>(null)

  useEffect(() => {
    const needle = search.trim()
    let cancelled = false
    // A short pause, so typing does not send a request for every letter.
    const timer = window.setTimeout(() => {
      setIsLoading(true)
      socialApi
        .getFriends({ search: needle })
        .then((data) => {
          if (cancelled) return
          setFriends(data.results.map((friend) => friend.user))
          setLoadError(null)
          if (!needle) setHasAnyFriends(data.count > 0)
        })
        .catch((err) => !cancelled && setLoadError(describeApiError(err)))
        .finally(() => !cancelled && setIsLoading(false))
    }, needle ? 250 : 0)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [search])

  const isSelected = (user: PublicUser) => selected.some((item) => item.id === user.id)

  const toggle = (user: PublicUser) =>
    setSelected((current) =>
      current.some((item) => item.id === user.id)
        ? current.filter((item) => item.id !== user.id)
        : [...current, user]
    )

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (selected.length === 0) return
    setIsSending(true)
    const text = message.trim()
    const results = await Promise.allSettled(
      selected.map((user) =>
        libraryApi.sendRecommendation({ recipient: user.username, work: workId, message: text })
      )
    )
    setOutcomes(
      results.map((result, index) => ({
        username: selected[index].username,
        error: result.status === 'rejected' ? describeApiError(result.reason) : null,
      }))
    )
    setIsSending(false)
  }

  const failed = outcomes?.filter((outcome) => outcome.error) ?? []
  const sent = outcomes?.filter((outcome) => !outcome.error) ?? []

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-md">
        <DialogTitle className="sr-only">Wyślij znajomym: {workTitle}</DialogTitle>
        <Card className="border-[#D5C5B2] bg-[#FAF6F0] text-[#3B2A1E]">
          {outcomes ? (
            <>
              <CardHeader>
                <CardTitle>{failed.length === 0 ? 'Wysłano!' : 'Wysłano częściowo'}</CardTitle>
                <CardDescription>{workTitle}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-sm">
                {sent.length > 0 && (
                  <p className="flex items-start gap-2 text-[#4A3525]">
                    <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#6B4423]" />
                    <span>Polecenie trafiło do: {sent.map((outcome) => outcome.username).join(', ')}.</span>
                  </p>
                )}
                {failed.map((outcome) => (
                  <p key={outcome.username} className="rounded-md bg-destructive/15 p-2 text-destructive">
                    {outcome.username}: {outcome.error}
                  </p>
                ))}
              </CardContent>
              <CardFooter className="justify-end">
                <Button onClick={onClose}>Zamknij</Button>
              </CardFooter>
            </>
          ) : (
            <form onSubmit={(e) => void handleSubmit(e)} className="flex flex-col gap-(--card-spacing)">
              <CardHeader>
                <CardTitle>Wyślij znajomym</CardTitle>
                <CardDescription>{workTitle}</CardDescription>
              </CardHeader>

              <CardContent className="space-y-3">
                {loadError && (
                  <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{loadError}</div>
                )}

                {hasAnyFriends === false ? (
                  <p className="rounded-lg border border-dashed border-[#D5C5B2] p-4 text-center text-sm text-[#7D6149]">
                    Nie masz jeszcze znajomych. Znajdź ludzi w menu Społeczność → Użytkownicy, a potem polecaj im swoje odkrycia.
                  </p>
                ) : (
                  <>
                    {selected.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {selected.map((user) => (
                          <button
                            key={user.id}
                            type="button"
                            onClick={() => toggle(user)}
                            title="Usuń z wybranych"
                            className="flex cursor-pointer items-center gap-1 rounded-full bg-[#6B4423] py-0.5 pr-1.5 pl-2.5 text-xs font-semibold text-[#FAF6F0]"
                          >
                            {user.username}
                            <X className="h-3 w-3" />
                          </button>
                        ))}
                      </div>
                    )}

                    <div className="relative">
                      <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#7D6149]" />
                      <Input
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        placeholder="Szukaj wśród znajomych"
                        aria-label="Szukaj wśród znajomych"
                        className="pl-8"
                      />
                    </div>

                    <ul className="max-h-52 space-y-1 overflow-y-auto">
                      {isLoading && friends.length === 0 ? (
                        <li className="p-3 text-center text-xs"><MouseLoader label="Ładowanie znajomych..." size={28} /></li>
                      ) : friends.length === 0 ? (
                        <li className="p-3 text-center text-xs text-[#7D6149]">Nikt nie pasuje do wyszukiwania.</li>
                      ) : (
                        friends.map((user) => {
                          const checked = isSelected(user)
                          return (
                            <li key={user.id}>
                              <label
                                className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-2.5 py-1.5 text-sm transition-colors ${
                                  checked
                                    ? 'border-[#6B4423] bg-[#E8DEC8]'
                                    : 'border-transparent hover:bg-[#F3ECE1]'
                                }`}
                              >
                                <input
                                  type="checkbox"
                                  checked={checked}
                                  onChange={() => toggle(user)}
                                  aria-label={user.username}
                                  className="accent-[#6B4423]"
                                />
                                <UserAvatar username={user.username} avatar={user.avatar} className="h-7 w-7 text-xs" />
                                <span className="font-medium">{user.username}</span>
                              </label>
                            </li>
                          )
                        })
                      )}
                    </ul>

                    <Textarea
                      value={message}
                      maxLength={MAX_MESSAGE}
                      onChange={(e) => setMessage(e.target.value)}
                      rows={3}
                      placeholder="Dodaj wiadomość (opcjonalnie)"
                      aria-label="Wiadomość"
                    />
                    <p className="text-right text-[11px] text-[#7D6149]">
                      {message.length}/{MAX_MESSAGE}
                    </p>
                  </>
                )}
              </CardContent>

              <CardFooter className="justify-end gap-2">
                <Button type="button" variant="ghost" onClick={onClose}>
                  Anuluj
                </Button>
                <Button type="submit" disabled={isSending || selected.length === 0}>
                  {isSending
                    ? 'Wysyłanie...'
                    : selected.length > 1
                      ? `Wyślij (${selected.length})`
                      : 'Wyślij'}
                </Button>
              </CardFooter>
            </form>
          )}
        </Card>
      </DialogContent>
    </Dialog>
  )
}
