import { useEffect, useState } from 'react'
import { ArrowLeft, Search, Star } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { libraryApi, type LibraryEntry, type LibraryStatus } from '@/api/library'
import type { MediaType } from '@/api/works'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { STATUS_LABELS, STATUS_ORDER } from '@/components/library/constants'
import { describeApiError } from '@/utils/apiError'
import { plainText, worksLabel } from '@/utils/text'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { MediaTypeChips } from '@/components/media/MediaTypeChips'

interface UserLibraryProps {
  username: string
  onBack: () => void
  onSelectMedia?: (id: number) => void
}

// Another user's library, read only. The API leaves out their private works and the entries
// on their hidden lists.
export const UserLibrary = ({ username, onBack, onSelectMedia }: UserLibraryProps) => {
  const [entries, setEntries] = useState<LibraryEntry[] | null>(null)
  // All entries on the server; more than `entries` only when loading stopped at the page limit.
  const [total, setTotal] = useState(0)
  const [error, setError] = useState<string | null>(null)
  const [status, setStatus] = useState<LibraryStatus | null>(null)
  const [mediaTypes, setMediaTypes] = useState<MediaType[]>([])
  const [query, setQuery] = useState('')

  useEffect(() => {
    let cancelled = false
    libraryApi
      .getUserLibrary(username)
      .then((loaded) => {
        if (cancelled) return
        setEntries(loaded.entries)
        setTotal(loaded.total)
      })
      .catch((err) => {
        if (!cancelled) setError(describeApiError(err))
      })
    return () => {
      cancelled = true
    }
  }, [username])

  const all = entries ?? []
  const countFor = (value: LibraryStatus | null) =>
    value === null ? all.length : all.filter((entry) => entry.status === value).length

  // Accents are ignored, like in the own library search.
  const needle = plainText(query.trim())
  const shown = all.filter(
    (entry) =>
      (status === null || entry.status === status) &&
      (mediaTypes.length === 0 || mediaTypes.includes(entry.work_detail.media_type)) &&
      (needle === '' || plainText([entry.work_detail.title, ...entry.work_detail.creators].join(' ')).includes(needle))
  )

  const tabs: { value: LibraryStatus | null; label: string }[] = [
    { value: null, label: 'Wszystko' },
    ...STATUS_ORDER.map((value) => ({ value, label: STATUS_LABELS[value] })),
  ]

  return (
    <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold text-[#3B2A1E]">Biblioteka</h2>
        <Button
          variant="outline"
          size="sm"
          onClick={onBack}
          className="h-8 gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Wróć do profilu
        </Button>
      </div>

      {error ? (
        <p className="py-6 text-center text-sm text-[#7D6149]">{error}</p>
      ) : entries === null ? (
        <div className="py-6 text-center text-sm"><MouseLoader label="Ładowanie biblioteki..." /></div>
      ) : entries.length === 0 ? (
        <p className="py-6 text-center text-sm text-[#7D6149]">Biblioteka jest jeszcze pusta.</p>
      ) : (
        <>
          {total > entries.length && (
            <p role="status" className="mb-3 rounded-md border border-[#D5C5B2] bg-[#FAF6F0] p-3 text-sm text-[#4A3525]">
              Biblioteka jest bardzo duża: pokazujemy pierwsze {entries.length} z {total} wpisów.
            </p>
          )}
          <div className="mb-3 flex flex-wrap gap-1.5" role="tablist" aria-label="Status">
            {tabs.map((tab) => {
              const active = status === tab.value
              return (
                <button
                  key={tab.label}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setStatus(tab.value)}
                  className={`rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
                    active
                      ? 'border-[#6B4423] bg-[#6B4423] text-[#FAF6F0]'
                      : 'border-[#D5C5B2] bg-[#FAF6F0] text-[#4A3525] hover:bg-[#E8DEC8]'
                  }`}
                >
                  {tab.label} <span className="opacity-75">{countFor(tab.value)}</span>
                </button>
              )
            })}
          </div>

          <div className="mb-4 flex flex-wrap items-center gap-2">
            <label className="relative min-w-48 flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#9A7E66]" />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Szukaj w bibliotece..."
                aria-label="Szukaj w bibliotece"
                className="h-8 w-full rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] pr-2 pl-8 text-xs text-[#3B2A1E] outline-none placeholder:text-[#9A7E66] focus-visible:ring-2 focus-visible:ring-[#6B4423]/40"
              />
            </label>
            <div className="w-full">
              <MediaTypeChips value={mediaTypes} onChange={setMediaTypes} />
            </div>
          </div>

          <p className="mb-3 text-xs text-[#7D6149]">{worksLabel(shown.length)}</p>

          {shown.length === 0 ? (
            <p className="py-6 text-center text-sm text-[#7D6149]">Nic nie pasuje do wybranych filtrów.</p>
          ) : (
            <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
              {shown.map((entry) => (
                <li key={entry.id}>
                  <button
                    type="button"
                    onClick={() => onSelectMedia?.(entry.work)}
                    className="group flex w-full flex-col gap-1.5 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-2 text-left transition-all hover:border-[#8C5A3C] hover:shadow-xs"
                  >
                    <div className="relative aspect-2/3 w-full overflow-hidden rounded-md border border-[#CBB9A3]">
                      <WorkCover
                        cover={entry.work_detail.cover}
                        title={entry.work_detail.title}
                        mediaType={entry.work_detail.media_type}
                      />
                    </div>
                    <span className="line-clamp-2 text-sm font-bold text-[#3B2A1E] group-hover:text-[#6B4423]">
                      {entry.work_detail.title}
                    </span>
                    <span className="text-[11px] text-[#7D6149]">
                      {MEDIA_TYPE_LABELS[entry.work_detail.media_type]} · {STATUS_LABELS[entry.status]}
                    </span>
                    {entry.rating !== null && (
                      <span className="flex items-center gap-0.5" role="img" aria-label={`Ocena: ${entry.rating} na 5`}>
                        {[1, 2, 3, 4, 5].map((n) => (
                          <Star
                            key={n}
                            className={`h-3 w-3 ${n <= (entry.rating ?? 0) ? 'fill-[#C08552] text-[#C08552]' : 'text-[#CBB9A3]'}`}
                          />
                        ))}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </section>
  )
}
