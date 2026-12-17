import { useEffect, useState, type ReactNode } from 'react'
import { KeyRound, Library, Settings, Star } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { usersApi, type UserProfile } from '@/api/users'
import type { LibraryEntry, LibraryStatus } from '@/api/library'
import { useAuth } from '@/contexts/AuthContext'
import { ApiError, describeApiError } from '@/utils/apiError'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { EditProfileDialog } from './EditProfileDialog'
import { AccountSettingsDialog } from './AccountSettingsDialog'
import { MediaTypePie } from './MediaTypePie'
import { UserLibrary } from './UserLibrary'
import { UserAvatar } from './UserAvatar'
import { FriendButton } from '@/components/social/FriendButton'
import { MouseLoader } from '@/components/layout/MouseLoader'

const STATUS_LABELS: Record<LibraryStatus, string> = {
  planned: 'Planowane',
  in_progress: 'W trakcie',
  completed: 'Ukończone',
  dropped: 'Porzucone',
}

const formatDate = (iso: string, long = false) =>
  new Date(iso).toLocaleDateString('pl-PL', long ? { day: 'numeric', month: 'long', year: 'numeric' } : undefined)

const Rating = ({ value }: { value: number | null }) => {
  if (value === null) return <span className="text-xs text-[#9A7E66]">Brak oceny</span>
  return (
    <span className="flex items-center gap-0.5" role="img" aria-label={`Ocena: ${value} na 5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Star
          key={n}
          className={`h-3.5 w-3.5 ${n <= value ? 'fill-[#C08552] text-[#C08552]' : 'text-[#CBB9A3]'}`}
        />
      ))}
    </span>
  )
}

const Cover = ({ entry }: { entry: LibraryEntry }) => (
  <div className="relative aspect-2/3 w-16 shrink-0 overflow-hidden rounded-md border border-[#CBB9A3]">
    <WorkCover cover={entry.work_detail.cover} title={entry.work_detail.title} mediaType={entry.work_detail.media_type} />
  </div>
)

const Panel = ({ title, children }: { title: string; children: ReactNode }) => (
  <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
    <h2 className="mb-4 text-xl font-bold text-[#3B2A1E]">{title}</h2>
    {children}
  </section>
)

interface ProfilePageProps {
  username: string
  onSelectMedia?: (id: number) => void
  // Called after the user renamed themselves, so the page can be opened under the new name.
  onUsernameChanged?: (username: string) => void
  // Another user's whole library, shown in place of the activity column.
  showLibrary?: boolean
  onShowLibrary?: (show: boolean) => void
}

export const ProfilePage = ({
  username,
  onSelectMedia,
  onUsernameChanged,
  showLibrary = false,
  onShowLibrary,
}: ProfilePageProps) => {
  const { user } = useAuth()
  const [profile, setProfile] = useState<UserProfile | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [editing, setEditing] = useState(false)
  const [accountSettings, setAccountSettings] = useState(false)

  useEffect(() => {
    let cancelled = false
    usersApi
      .getProfile(username)
      .then((data) => {
        if (cancelled) return
        setProfile(data)
        setError(null)
      })
      .catch((err) => {
        if (cancelled) return
        setError(err instanceof ApiError && err.status === 404 ? 'Nie znaleziono użytkownika.' : describeApiError(err))
      })
    return () => {
      cancelled = true
    }
  }, [username, reloadKey])

  if (error) {
    return <p className="py-12 text-center text-sm text-[#7D6149]">{error}</p>
  }
  if (!profile) {
    return (
      <div className="py-12 text-center text-sm">
        <MouseLoader label="Ładowanie profilu..." />
      </div>
    )
  }

  const isOwn = user?.username === profile.username

  const openWork = (entry: LibraryEntry) => onSelectMedia?.(entry.work)

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* LEWA KOLUMNA: ZDJĘCIE I DANE */}
      <aside className="flex flex-col gap-6 lg:col-span-4">
        <section className="flex flex-col items-center rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-6 text-center shadow-xs">
          <UserAvatar username={profile.username} avatar={profile.avatar} className="h-36 w-36 text-6xl" />
          <h1 className="mt-4 text-2xl font-bold break-all text-[#3B2A1E]">{profile.username}</h1>

          <dl className="mt-5 w-full space-y-2 border-t border-[#E2D6C5] pt-4 text-left text-sm">
            <div className="flex justify-between gap-3">
              <dt className="text-[#7D6149]">Data dołączenia</dt>
              <dd className="font-medium text-[#3B2A1E]">{formatDate(profile.date_joined, true)}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-[#7D6149]">Wielkość biblioteki</dt>
              <dd className="font-medium text-[#3B2A1E]">{profile.library_size}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-[#7D6149]">Ukończone</dt>
              <dd className="font-medium text-[#3B2A1E]">{profile.completed_count}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-[#7D6149]">Znajomi</dt>
              <dd className="font-medium text-[#3B2A1E]">{profile.friend_count}</dd>
            </div>
          </dl>

          {!isOwn && (
            <FriendButton
              username={profile.username}
              relation={profile.relation}
              allowRemove
              className="mt-5 w-full"
              onChange={(relation) => {
                const delta = relation === 'friends' ? 1 : profile.relation === 'friends' ? -1 : 0
                setProfile({ ...profile, relation, friend_count: profile.friend_count + delta })
              }}
            />
          )}

          {!isOwn && profile.library_size > 0 && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => onShowLibrary?.(true)}
              className="mt-2 h-8 w-full gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
            >
              <Library className="h-3.5 w-3.5" />
              Zobacz bibliotekę
            </Button>
          )}

          {isOwn && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setEditing(true)}
              className="mt-5 h-8 w-full gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
            >
              <Settings className="h-3.5 w-3.5" />
              Edytuj profil
            </Button>
          )}
          {isOwn && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setAccountSettings(true)}
              className="mt-2 h-8 w-full gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
            >
              <KeyRound className="h-3.5 w-3.5" />
              Ustawienia konta
            </Button>
          )}
        </section>
      </aside>

      {/* PRAWA KOLUMNA: AKTYWNOŚĆ, RECENZJE, STATYSTYKI (albo cała biblioteka) */}
      <div className="flex flex-col gap-6 lg:col-span-8">
        {showLibrary && !isOwn ? (
          <UserLibrary username={profile.username} onBack={() => onShowLibrary?.(false)} onSelectMedia={onSelectMedia} />
        ) : (
          <>
            <Panel title="Ostatnia aktywność">
              {profile.recent_activity.length === 0 ? (
                <p className="py-6 text-center text-sm text-[#7D6149]">Biblioteka jest jeszcze pusta.</p>
              ) : (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  {profile.recent_activity.map((entry) => (
                    <article
                      key={entry.id}
                      onClick={() => openWork(entry)}
                      className="group flex cursor-pointer gap-3.5 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-3 transition-all hover:border-[#8C5A3C] hover:shadow-xs"
                    >
                      <Cover entry={entry} />
                      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                        <h3 className="truncate text-base font-bold text-[#3B2A1E] group-hover:text-[#6B4423]">
                          {entry.work_detail.title}
                        </h3>
                        <p className="text-[11px] text-[#7D6149]">
                          {MEDIA_TYPE_LABELS[entry.work_detail.media_type]} · {STATUS_LABELS[entry.status]}
                        </p>
                        <Rating value={entry.rating} />
                        <p className="text-[11px] text-[#7D6149]">Dodano: {formatDate(entry.added_at)}</p>
                        {entry.tag_names.length > 0 && (
                          <div className="flex flex-wrap gap-1">
                            {entry.tag_names.map((tag) => (
                              <span key={tag} className="rounded bg-[#E8DEC8] px-1.5 py-0.5 text-[10px] text-[#6E543E]">
                                #{tag}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </Panel>

            <Panel title="Ostatnie recenzje">
              {profile.recent_reviews.length === 0 ? (
                <p className="py-6 text-center text-sm text-[#7D6149]">Brak recenzji.</p>
              ) : (
                <div className="space-y-4">
                  {profile.recent_reviews.map((entry) => (
                    <article
                      key={entry.id}
                      onClick={() => openWork(entry)}
                      className="group flex cursor-pointer gap-3.5 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-3 transition-all hover:border-[#8C5A3C] hover:shadow-xs"
                    >
                      <Cover entry={entry} />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                          <h3 className="font-bold text-[#3B2A1E] group-hover:text-[#6B4423]">
                            {entry.work_detail.title}
                          </h3>
                          <span className="text-[11px] text-[#7D6149]">{formatDate(entry.added_at)}</span>
                        </div>
                        <div className="mt-1 flex items-center gap-2">
                          <Rating value={entry.rating} />
                          <span className="text-[11px] text-[#7D6149]">{STATUS_LABELS[entry.status]}</span>
                        </div>
                        <p className="mt-2 line-clamp-4 text-sm leading-relaxed whitespace-pre-line text-[#4A3525]">
                          {entry.review}
                        </p>
                      </div>
                    </article>
                  ))}
                </div>
              )}
            </Panel>

            <Panel title="Biblioteka według typów">
              <MediaTypePie counts={profile.counts_by_type} />
            </Panel>
          </>
        )}
      </div>

      {accountSettings && (
        <AccountSettingsDialog
          onClose={() => setAccountSettings(false)}
          onUsernameChanged={(newName) => {
            setAccountSettings(false)
            onUsernameChanged?.(newName)
          }}
        />
      )}
      {editing && <EditProfileDialog onClose={() => setEditing(false)} onSaved={() => setReloadKey((key) => key + 1)} />}
    </div>
  )
}
