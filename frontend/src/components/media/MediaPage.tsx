import { useEffect, useState } from 'react'
import {
  Star,
  Plus,
  Send,
  MessageSquarePlus,
  Check,
  ArrowLeft,
  Pencil,
  Trash2,
  ExternalLink,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { worksApi, releaseYear, formatDuration, type MusicKind, type Work } from '@/api/works'
import { libraryApi, type LibraryEntry, type LibraryStatus } from '@/api/library'
import { EXTERNAL_SOURCE_NAMES, externalApi, type ExternalDetails } from '@/api/external'
import { useAuth } from '@/contexts/AuthContext'
import { ApiError } from '@/utils/apiError'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_ICONS, MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { EntryEditorDialog } from '@/components/library/EntryEditorDialog'
import { useLibraryMeta } from '@/components/library/useLibraryMeta'
import { WorkFormDialog } from '@/components/works/WorkFormDialog'
import { ReviewsCard } from '@/components/media/ReviewsCard'
import { ReviewDialog } from '@/components/media/ReviewDialog'
import { UniverseCard } from '@/components/franchise/UniverseCard'
import { SendToFriendsDialog } from '@/components/social/SendToFriendsDialog'
import { WorkFriendsCard } from '@/components/social/WorkFriendsCard'
import {
  NEW_ENTRY_STATUSES,
  STATUS_LABELS,
  progressForNew,
  selectClass,
} from '@/components/library/constants'
import { MouseLoader } from '@/components/layout/MouseLoader'

const MUSIC_KIND_LABELS: Record<MusicKind, string> = {
  album: 'Album',
  ep: 'EP',
  single: 'Singiel',
  compilation: 'Kompilacja',
  soundtrack: 'Ścieżka dźwiękowa',
  live: 'Album koncertowy',
}

const CREATOR_ROLES: [string, string][] = [
  ['author', 'autor'],
  ['director', 'reżyser'],
  ['artist', 'wykonawca'],
  ['developer', 'deweloper'],
]

interface MediaPageProps {
  mediaId: number
  onBack: () => void
  onSelectMedia?: (id: number) => void
  onOpenFranchise?: (id: number) => void
  onOpenProfile?: (username: string) => void
}

export const MediaPage = ({ mediaId, onBack, onSelectMedia, onOpenFranchise, onOpenProfile }: MediaPageProps) => {
  const { user } = useAuth()
  const [work, setWork] = useState<Work | null>(null)
  const [similarWorks, setSimilarWorks] = useState<Work[]>([])
  const [libraryEntry, setLibraryEntry] = useState<LibraryEntry | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [editorOpen, setEditorOpen] = useState(false)
  const [workFormOpen, setWorkFormOpen] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const { lists, setLists, tags, setTags } = useLibraryMeta(Boolean(user))

  const [hoveredRating, setHoveredRating] = useState<number | null>(null)
  // The status of the entry that a first rating creates.
  const [ratingStatus, setRatingStatus] = useState<LibraryStatus>('completed')
  // Changes when the entry is saved, so that the reviews are loaded again.
  const [reviewsVersion, setReviewsVersion] = useState(0)
  const [reviewOpen, setReviewOpen] = useState(false)
  const [sendOpen, setSendOpen] = useState(false)
  // The description and cover of an imported work, fetched live from its source (never stored).
  const [external, setExternal] = useState<ExternalDetails | null>(null)
  const [externalLoading, setExternalLoading] = useState(false)

  useEffect(() => {
    setIsLoading(true)
    setError(null)

    worksApi
      .getById(mediaId)
      .then(async (workData) => {
        setWork(workData)

        // Pobieramy podobne dzieła tego samego typu
        const related = await worksApi
          .getAll({ media_type: workData.media_type })
          .catch(() => [] as Work[])
        setSimilarWorks(related.filter((item) => item.id !== mediaId).slice(0, 8))

        // Jeśli użytkownik jest zalogowany, sprawdzamy czy ma to dzieło w bibliotece
        if (user) {
          const existing = await libraryApi.findByWork(mediaId).catch(() => null)
          setLibraryEntry(existing)
        } else {
          setLibraryEntry(null)
        }
      })
      .catch(() => setError('Nie znaleziono takiego dzieła.'))
      .finally(() => setIsLoading(false))
  }, [mediaId, user])

  const workId = work?.id
  const workSource = work?.external_source
  useEffect(() => {
    setExternal(null)
    if (!workId || !workSource) return undefined
    let cancelled = false
    setExternalLoading(true)
    externalApi
      .getDetails(workId)
      .then((data) => !cancelled && setExternal(data))
      .catch(() => !cancelled && setExternal(null))
      .finally(() => !cancelled && setExternalLoading(false))
    return () => {
      cancelled = true
    }
  }, [workId, workSource])

  const describeError = (err: unknown) =>
    err instanceof ApiError ? err.message : 'Nie udało się zapisać zmian. Spróbuj ponownie.'

  const handleDeleteWork = async () => {
    if (!work) return
    setActionError(null)
    try {
      await worksApi.remove(work.id)
      onBack()
    } catch (err) {
      setActionError(describeError(err))
      setConfirmDelete(false)
    }
  }

  const handleRate = async (ratingValue: number) => {
    if (!user || !work) return
    setActionError(null)

    try {
      if (libraryEntry) {
        // The same star again takes the rating back.
        const updated = await libraryApi.updateEntry(libraryEntry.id, {
          rating: libraryEntry.rating === ratingValue ? null : ratingValue,
        })
        setLibraryEntry(updated)
      } else {
        const created = await libraryApi.addEntry({
          work: work.id,
          status: ratingStatus,
          rating: ratingValue,
          progress: progressForNew(ratingStatus),
        })
        setLibraryEntry(created)
      }
    } catch (err) {
      setActionError(describeError(err))
    }
  }

  if (isLoading) {
    return (
      <div className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
        <MouseLoader label="Ładowanie szczegółów dzieła..." />
      </div>
    )
  }

  if (error || !work) {
    return (
      <div className="flex flex-col items-center gap-4 rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center">
        <p className="text-base font-semibold text-[#3B2A1E]">
          {error || 'Nie udało się załadować dzieła.'}
        </p>
        <Button onClick={onBack} className="bg-[#6B4423] text-[#FAF6F0] hover:bg-[#54341A]">
          Wróć na stronę główną
        </Button>
      </div>
    )
  }

  const currentUserRating = libraryEntry?.rating ?? 0
  const isOwnWork = Boolean(user && work.created_by === user.username)
  const year = releaseYear(work)
  const TypeIcon = MEDIA_TYPE_ICONS[work.media_type]
  const music = work.music
  // One row per role, for example "autor: Frank Herbert".
  const creatorRows = CREATOR_ROLES.map(([role, label]) => ({
    label,
    names: work.credits.filter((credit) => credit.role === role).map((credit) => credit.name),
  })).filter((row) => row.names.length > 0)

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Button
          variant="ghost"
          size="sm"
          onClick={onBack}
          className="gap-1.5 text-xs font-semibold text-[#6B4423] hover:bg-[#E8DEC8]"
        >
          <ArrowLeft className="h-4 w-4" />
          Powrót
        </Button>
      </div>

      {actionError && (
        <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">
          {actionError}
        </div>
      )}

      {workFormOpen && (
        <WorkFormDialog work={work} onSaved={setWork} onClose={() => setWorkFormOpen(false)} />
      )}

      {reviewOpen && (
        <ReviewDialog
          workId={work.id}
          workTitle={work.title}
          entry={libraryEntry}
          onSaved={(entry) => {
            setLibraryEntry(entry)
            setReviewsVersion((version) => version + 1)
          }}
          onClose={() => setReviewOpen(false)}
        />
      )}

      {sendOpen && (
        <SendToFriendsDialog workId={work.id} workTitle={work.title} onClose={() => setSendOpen(false)} />
      )}

      {editorOpen && (
        <EntryEditorDialog
          work={work}
          entry={libraryEntry}
          lists={lists}
          tags={tags}
          onListsChange={setLists}
          onTagsChange={setTags}
          onSaved={(entry) => {
            setLibraryEntry(entry)
            setReviewsVersion((version) => version + 1)
          }}
          onClose={() => setEditorOpen(false)}
        />
      )}

      {/* GÓRNA SEKCJA: OKŁADKA + DANE DZIEŁA + PANEL AKCJI */}
      <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-6 shadow-xs">
        <div className="grid grid-cols-1 gap-6 md:grid-cols-12">
          {/* LEWA: PLAKAT / OKŁADKA */}
          <div className="md:col-span-4 lg:col-span-3">
            <div className="group relative flex aspect-2/3 w-full flex-col justify-between overflow-hidden rounded-xl border border-[#CBB9A3] p-4 text-[#FAF6F0] shadow-sm">
              <WorkCover
                cover={(external?.available && external.cover) || work.cover}
                title={work.title}
                mediaType={work.media_type}
              />
              <div className="absolute inset-0 bg-gradient-to-b from-stone-900/30 via-transparent to-stone-950/85" />

              {work.genre_names.length > 0 && (
                <span className="relative z-10 w-fit rounded bg-[#FAF6F0]/20 px-2 py-0.5 text-xs font-semibold uppercase backdrop-blur-xs">
                  {work.genre_names[0]}
                </span>
              )}

              <div className="relative z-10 mt-auto">
                <h2 className="text-xl leading-tight font-black tracking-tight">{work.title}</h2>
                {year && (
                  <p className="mt-1 text-xs text-[#E2D6C5]">{year}</p>
                )}
              </div>
            </div>
          </div>

          {/* ŚRODEK: TYTUŁ, ROK, METADANE */}
          <div className="flex flex-col justify-between md:col-span-5 lg:col-span-6">
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-3xl font-extrabold tracking-tight text-[#3B2A1E]">
                  {work.title}
                </h1>
                <span className="inline-flex items-center gap-1 rounded-lg border border-[#CBB9A3] bg-[#FAF6F0] px-2.5 py-1 text-xs font-semibold text-[#6B4423]">
                  <TypeIcon className="h-4 w-4" />
                  {MEDIA_TYPE_LABELS[work.media_type]}
                </span>
              </div>

              <div className="mt-2 space-y-0.5 text-base font-medium text-[#5C4534]">
                {year && <p>{year}</p>}
              </div>

              <dl className="mt-6 space-y-2.5 border-t border-[#E2D6C5] pt-4 text-sm">
                <div className="grid grid-cols-1 gap-1 sm:grid-cols-3">
                  <dt className="font-medium text-[#7D6149]">kategoria</dt>
                  <dd className="font-medium text-[#3B2A1E] sm:col-span-2">
                    {MEDIA_TYPE_LABELS[work.media_type]}
                  </dd>
                </div>

                {creatorRows.map((row) => (
                  <div key={row.label} className="grid grid-cols-1 gap-1 sm:grid-cols-3">
                    <dt className="font-medium text-[#7D6149]">{row.label}</dt>
                    <dd className="font-medium text-[#3B2A1E] sm:col-span-2">{row.names.join(', ')}</dd>
                  </div>
                ))}

                {music && (
                  <div className="grid grid-cols-1 gap-1 sm:grid-cols-3">
                    <dt className="font-medium text-[#7D6149]">typ</dt>
                    <dd className="font-medium text-[#3B2A1E] sm:col-span-2">{MUSIC_KIND_LABELS[music.kind]}</dd>
                  </div>
                )}

                {music?.label && (
                  <div className="grid grid-cols-1 gap-1 sm:grid-cols-3">
                    <dt className="font-medium text-[#7D6149]">wydawnictwo</dt>
                    <dd className="font-medium text-[#3B2A1E] sm:col-span-2">{music.label}</dd>
                  </div>
                )}

                {work.genre_names.length > 0 && (
                  <div className="grid grid-cols-1 gap-1 sm:grid-cols-3">
                    <dt className="font-medium text-[#7D6149]">gatunek</dt>
                    <dd className="font-medium text-[#3B2A1E] sm:col-span-2">{work.genre_names.join(', ')}</dd>
                  </div>
                )}

              </dl>
            </div>
          </div>

          {/* PRAWA: GWIAZDKI (1–5), TAGI I PRZYCISKI AKCJI */}
          <div className="flex flex-col items-stretch justify-between rounded-xl border border-[#D5C5B2] bg-[#FAF6F0] p-4 md:col-span-3">
            <div>
              <p className="text-center text-xs font-semibold tracking-wide text-[#7D6149] uppercase">
                Twoja ocena (1–5)
              </p>
              <div className="mt-2 flex items-center justify-center gap-1">
                {Array.from({ length: 5 }).map((_, idx) => {
                  const starValue = idx + 1
                  const active = (hoveredRating ?? currentUserRating) >= starValue
                  return (
                    <button
                      key={starValue}
                      type="button"
                      disabled={!user}
                      title={
                        !user
                          ? 'Zaloguj się, aby ocenić'
                          : currentUserRating === starValue
                            ? 'Kliknij ponownie, aby usunąć ocenę'
                            : `Oceń na ${starValue}`
                      }
                      onMouseEnter={() => setHoveredRating(starValue)}
                      onMouseLeave={() => setHoveredRating(null)}
                      onClick={() => handleRate(starValue)}
                      className="cursor-pointer p-0.5 transition-transform hover:scale-110 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <Star
                        className={`h-6 w-6 ${
                          active ? 'fill-[#8C5A3C] text-[#8C5A3C]' : 'text-[#D5C5B2]'
                        }`}
                      />
                    </button>
                  )
                })}
              </div>

              {user && !libraryEntry && (
                <label className="mt-3 flex items-center justify-center gap-2 text-xs text-[#7D6149]">
                  Dodaj jako
                  <select
                    value={ratingStatus}
                    onChange={(e) => setRatingStatus(e.target.value as LibraryStatus)}
                    className={selectClass}
                  >
                    {NEW_ENTRY_STATUSES.map((value) => (
                      <option key={value} value={value}>
                        {STATUS_LABELS[value]}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              {libraryEntry?.rating && (
                <div className="mt-2 text-center">
                  <button
                    type="button"
                    onClick={() => void handleRate(libraryEntry.rating as number)}
                    className="cursor-pointer text-xs text-[#7D6149] underline-offset-2 hover:underline"
                  >
                    Usuń ocenę
                  </button>
                </div>
              )}

              {libraryEntry && libraryEntry.tag_names.length > 0 && (
                <div className="mt-4 flex flex-wrap justify-center gap-1.5">
                  {libraryEntry.tag_names.map((name) => (
                    <span
                      key={name}
                      className="rounded-md border border-[#D5C5B2] bg-[#F3ECE1] px-2 py-0.5 text-xs font-medium text-[#5C4534]"
                    >
                      #{name}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="mt-6 flex flex-col gap-2">
              <Button
                disabled={!user}
                onClick={() => setEditorOpen(true)}
                className={`w-full justify-center gap-2 text-xs font-semibold ${
                  libraryEntry
                    ? 'bg-[#4A3525] text-[#FAF6F0] hover:bg-[#3B2A1E]'
                    : 'bg-[#6B4423] text-[#FAF6F0] hover:bg-[#54341A]'
                }`}
              >
                {libraryEntry ? (
                  <>
                    <Check className="h-4 w-4" />
                    W Twojej bibliotece (edytuj)
                  </>
                ) : (
                  <>
                    <Plus className="h-4 w-4" />
                    {user ? 'Dodaj do biblioteki' : 'Zaloguj się, aby dodać'}
                  </>
                )}
              </Button>

              <Button
                variant="outline"
                // Only catalogue works can be recommended.
                disabled={!user || work.created_by !== null}
                title={work.created_by !== null ? 'Własnych dzieł nie można polecać' : undefined}
                onClick={() => setSendOpen(true)}
                className="w-full justify-center gap-2 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <Send className="h-3.5 w-3.5" />
                Wyślij znajomym
              </Button>

              <Button
                variant="outline"
                disabled={!user}
                onClick={() => setReviewOpen(true)}
                className="w-full justify-center gap-2 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" />
                {libraryEntry?.review ? 'Edytuj recenzję' : 'Dodaj recenzję'}
              </Button>

              {isOwnWork && (
                <div className="mt-1 flex flex-col gap-2 border-t border-[#E2D6C5] pt-3">
                  <p className="text-center text-[11px] text-[#7D6149]">To Twoje własne dzieło</p>
                  <Button
                    variant="outline"
                    onClick={() => setWorkFormOpen(true)}
                    className="w-full justify-center gap-2 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                    Edytuj dzieło
                  </Button>
                  {confirmDelete ? (
                    <div className="flex flex-col gap-1.5">
                      <p className="text-center text-[11px] text-destructive">
                        Usunie też Twój wpis w bibliotece. Tego nie cofniesz.
                      </p>
                      <div className="flex gap-2">
                        <Button variant="destructive" className="flex-1 text-xs" onClick={() => void handleDeleteWork()}>
                          Usuń
                        </Button>
                        <Button variant="ghost" className="flex-1 text-xs" onClick={() => setConfirmDelete(false)}>
                          Nie
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <Button
                      variant="ghost"
                      onClick={() => setConfirmDelete(true)}
                      className="w-full justify-center gap-2 text-xs font-semibold text-destructive"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Usuń dzieło
                    </Button>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {user && work.created_by === null && onOpenProfile && (
        <WorkFriendsCard key={work.id} workId={work.id} onOpenProfile={onOpenProfile} />
      )}

      <UniverseCard
        workId={work.id}
        onSelectMedia={(id) => onSelectMedia?.(id)}
        onOpenFranchise={(id) => onOpenFranchise?.(id)}
      />

      {music && music.tracks.length > 0 && (
        <Card className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs">
          <CardHeader>
            <CardTitle className="text-xl font-bold text-[#3B2A1E]">
              Lista utworów ({music.track_count}
              {music.duration_seconds ? `, ${formatDuration(music.duration_seconds)}` : ''})
            </CardTitle>
          </CardHeader>
          <CardContent>
            <ol className="divide-y divide-[#E2D6C5] text-sm">
              {music.tracks.map((track) => (
                <li key={track.number} className="flex items-baseline gap-3 py-2">
                  <span className="w-6 shrink-0 text-right text-[#7D6149]">{track.number}.</span>
                  <span className="flex-1 font-medium text-[#3B2A1E]">{track.title}</span>
                  {track.duration_seconds !== null && (
                    <span className="text-[#7D6149]">{formatDuration(track.duration_seconds)}</span>
                  )}
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      )}

      {/* ŚRODKOWA SEKCJA: OPIS DZIEŁA + OPINIE */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs lg:col-span-5">
          <CardHeader>
            <CardTitle className="text-xl font-bold text-[#3B2A1E]">
              Opis — {work.title}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="whitespace-pre-line text-sm leading-relaxed text-[#4A3525] sm:text-base">
              {work.description ||
                external?.description ||
                (externalLoading
                  ? 'Pobieranie opisu...'
                  : work.external_source && external && !external.available
                    ? 'Nie udało się teraz pobrać opisu ze źródła. Spróbuj później.'
                    : 'Brak opisu dla tego dzieła.')}
            </p>
            {work.external_source && (
              <p className="mt-4 text-xs text-[#7D6149]">
                Dane:{' '}
                {external?.source_url ? (
                  <a
                    href={external.source_url}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="inline-flex items-center gap-1 font-semibold text-[#6B4423] hover:underline"
                  >
                    {EXTERNAL_SOURCE_NAMES[work.external_source]}
                    <ExternalLink className="h-3 w-3" />
                  </a>
                ) : (
                  <span className="font-semibold">{EXTERNAL_SOURCE_NAMES[work.external_source]}</span>
                )}
              </p>
            )}
          </CardContent>
        </Card>

        <ReviewsCard
          workId={work.id}
          workTitle={work.title}
          loggedIn={Boolean(user)}
          reloadKey={reviewsVersion}
          onWriteReview={() => setReviewOpen(true)}
          onOpenProfile={onOpenProfile}
        />
      </div>

      {/* DOLNA SEKCJA: PODOBNE TYTUŁY Z /works/ */}
      {similarWorks.length > 0 && (
        <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-xl font-bold text-[#3B2A1E]">
              Może ci się spodobać (rekomendacje)
            </h2>
            <span className="text-xs font-medium text-[#7D6149]">Podobne tytuły</span>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
            {similarWorks.map((item) => (
              <article
                key={item.id}
                onClick={() => onSelectMedia?.(item.id)}
                className="group relative flex aspect-2/3 cursor-pointer flex-col justify-between overflow-hidden rounded-lg border border-[#CBB9A3] p-2.5 text-[#FAF6F0] shadow-xs transition-transform hover:-translate-y-1"
              >
                <WorkCover cover={item.cover} title={item.title} mediaType={item.media_type} />
                <div className="absolute inset-0 bg-gradient-to-b from-stone-800/40 to-stone-950/85" />

                <span className="relative z-10 w-fit rounded bg-[#FAF6F0]/20 px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-xs">
                  {MEDIA_TYPE_LABELS[item.media_type]}
                </span>
                <h3 className="relative z-10 line-clamp-2 text-xs leading-tight font-semibold text-[#FAF6F0]">
                  {item.title}
                </h3>
              </article>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}