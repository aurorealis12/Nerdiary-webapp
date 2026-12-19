import { useEffect, useState } from 'react'
import { Globe, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  EXTERNAL_SOURCE_NAMES,
  MIN_EXTERNAL_QUERY,
  externalApi,
  type ExternalResult,
  type ExternalSource,
} from '@/api/external'
import type { MediaType } from '@/api/works'
import { useAuth } from '@/contexts/AuthContext'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { LazyWorkFormDialog as WorkFormDialog } from '@/components/works/LazyWorkFormDialog'
import { describeApiError } from '@/utils/apiError'

interface ExternalResultsProps {
  term: string // already debounced; shorter than 3 characters: the popular works are shown
  mediaTypes: MediaType[]
  genreNames: string[]
  yearFrom: number | null
  yearTo: number | null
  pagesMin: number | null // books only
  pagesMax: number | null
  // Works already shown from our catalogue, not repeated here.
  shownIds: number[]
  onSelectMedia: (id: number) => void
}

// "Z internetu" on the browse page: the same search in TMDB, IGDB, Open Library and MusicBrainz, or,
// before anything is typed, the most popular works there (of the chosen types and genres).
// One click adds the work to the catalogue (or opens it, when somebody added it already).
export const ExternalResults = ({
  term,
  mediaTypes,
  genreNames,
  yearFrom,
  yearTo,
  pagesMin,
  pagesMax,
  shownIds,
  onSelectMedia,
}: ExternalResultsProps) => {
  const { user } = useAuth()
  const [results, setResults] = useState<ExternalResult[]>([])
  const [unavailable, setUnavailable] = useState<ExternalSource[]>([])
  // The filters the shown results were fetched for: other filters mean a request is on its way.
  const [loadedKey, setLoadedKey] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [importing, setImporting] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)

  const active = Boolean(user)
  const searching = term.length >= MIN_EXTERNAL_QUERY
  // One chosen type gets more results from its source; otherwise every source gives a few.
  const searchType: MediaType | 'all' = mediaTypes.length === 1 ? mediaTypes[0] : 'all'
  // Stable values for the effect (arrays are new on every render).
  const typesKey = mediaTypes.join(',')
  const genresKey = genreNames.join('\n')
  const requestKey = JSON.stringify([
    searching ? term : '', searchType, typesKey, genresKey, yearFrom, yearTo, pagesMin, pagesMax,
  ])
  const isLoading = active && loadedKey !== requestKey

  useEffect(() => {
    if (!active) return undefined
    let cancelled = false
    setError(null)
    const request = searching
      ? externalApi.search(term, searchType)
      : externalApi.popular(
          typesKey ? (typesKey.split(',') as MediaType[]) : [],
          genresKey ? genresKey.split('\n') : [],
          { year_from: yearFrom, year_to: yearTo, pages_min: pagesMin, pages_max: pagesMax }
        )
    request
      .then((data) => {
        if (cancelled) return
        setResults(data.results)
        setUnavailable(data.unavailable ?? [])
        setLoadedKey(requestKey)
      })
      .catch((err) => {
        if (cancelled) return
        setResults([])
        setUnavailable([])
        setError(describeApiError(err))
        setLoadedKey(requestKey)
      })
    return () => {
      cancelled = true
    }
  }, [active, searching, term, searchType, typesKey, genresKey, yearFrom, yearTo, pagesMin, pagesMax, requestKey])

  if (!active) return null

  const shown = results.filter((result) => {
    if (result.work_id && shownIds.includes(result.work_id)) return false
    if (mediaTypes.length > 0 && !mediaTypes.includes(result.media_type)) return false
    const year = result.release_date ? Number(result.release_date.slice(0, 4)) : null
    if (yearFrom && (year === null || year < yearFrom)) return false
    if (yearTo && (year === null || year > yearTo)) return false
    if ((pagesMin || pagesMax) && (result.media_type === 'book' || result.media_type === 'comic')) {
      if (result.pages === null) return false
      if (pagesMin && result.pages < pagesMin) return false
      if (pagesMax && result.pages > pagesMax) return false
    }
    return true
  })

  const choose = async (result: ExternalResult) => {
    if (result.work_id) {
      onSelectMedia(result.work_id)
      return
    }
    const key = `${result.source}:${result.external_id}`
    setImporting(key)
    setError(null)
    try {
      const work = await externalApi.importWork(result)
      onSelectMedia(work.id)
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setImporting(null)
    }
  }

  return (
    <section className="space-y-3 border-t border-[#D5C5B2] pt-5">
      <div>
        <h2 className="flex items-center gap-2 text-lg font-bold text-[#3B2A1E]">
          <Globe className="h-5 w-5 text-[#6B4423]" />
          {searching ? 'Z internetu' : 'Popularne w internecie'}
          {isLoading && shown.length > 0 && <MouseLoader inline label="" size={20} />}
        </h2>
        <p className="text-xs text-[#7D6149]">
          {searching
            ? 'Kliknij, aby dodać dzieło do katalogu. Filtry gatunków, twórców i tagów dotyczą tylko naszego katalogu.'
            : 'Najpopularniejsze dzieła wybranych typów i gatunków w TMDB, IGDB i Open Library (książki bez wybranych lat: z ostatnich 10 lat). Kliknij, aby dodać.'}
        </p>
      </div>

      {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      {isLoading && shown.length === 0 ? (
        <div className="py-6 text-center text-sm">
          <MouseLoader label={searching ? 'Szukam w internecie...' : 'Pobieram popularne...'} />
        </div>
      ) : shown.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-[#B8A48C] bg-[#F3ECE1] p-6 text-center text-sm text-[#7D6149]">
          {!error && (
            <p>
              {searching
                ? 'Nic więcej nie znaleźliśmy w internecie.'
                : mediaTypes.length > 0 && mediaTypes.every((type) => type === 'music')
                  ? 'MusicBrainz nie podaje, co jest popularne. Wpisz tytuł albo wykonawcę, żeby wyszukać muzykę.'
                  : 'Nie znaleźliśmy popularnych dzieł dla tych filtrów.'}
            </p>
          )}
          <Button type="button" size="sm" onClick={() => setCreating(true)} className="gap-1.5">
            <Plus className="h-4 w-4" />
            Dodaj ręcznie
          </Button>
        </div>
      ) : (
        <ul
          className={`grid grid-cols-2 gap-4 transition-opacity sm:grid-cols-3 xl:grid-cols-5 ${
            isLoading ? 'opacity-60' : ''
          }`}
        >
          {shown.map((result) => {
            const key = `${result.source}:${result.external_id}`
            return (
              <li key={key}>
                <button
                  type="button"
                  disabled={importing !== null}
                  onClick={() => choose(result)}
                  className="group flex w-full cursor-pointer flex-col gap-2 text-left disabled:cursor-wait"
                >
                  <div className="relative aspect-2/3 w-full overflow-hidden rounded-lg border border-dashed border-[#B8A48C] shadow-xs transition-transform group-hover:-translate-y-1">
                    <WorkCover cover={result.cover || null} title={result.title} mediaType={result.media_type} />
                    <span className="absolute top-2 left-2 z-10 rounded bg-stone-950/55 px-1.5 py-0.5 text-[10px] font-semibold text-[#FAF6F0] backdrop-blur-xs">
                      {MEDIA_TYPE_LABELS[result.media_type]}
                    </span>
                    <span className="absolute right-2 bottom-2 z-10 rounded bg-[#FAF6F0]/90 px-1.5 py-0.5 text-[10px] font-semibold text-[#6B4423]">
                      {importing === key
                        ? 'Dodawanie...'
                        : result.work_id
                          ? 'W katalogu'
                          : `+ ${EXTERNAL_SOURCE_NAMES[result.source]}`}
                    </span>
                  </div>
                  <div className="min-w-0">
                    <h3 className="line-clamp-2 text-sm leading-tight font-semibold text-[#3B2A1E] group-hover:text-[#6B4423]">
                      {result.title}
                    </h3>
                    <p className="mt-0.5 truncate text-xs text-[#7D6149]">
                      {[result.creators.slice(0, 2).join(', '), result.release_date?.slice(0, 4)]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                  </div>
                </button>
              </li>
            )
          })}
        </ul>
      )}

      {unavailable.length > 0 && (
        <p className="text-xs text-[#7D6149]">
          Niedostępne teraz: {unavailable.map((source) => EXTERNAL_SOURCE_NAMES[source]).join(', ')}.
        </p>
      )}

      {shown.length > 0 && (
        <p className="text-center text-xs text-[#7D6149]">
          Nie ma tego, czego szukasz?{' '}
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="cursor-pointer font-semibold text-[#6B4423] underline-offset-2 hover:underline"
          >
            Dodaj ręcznie
          </button>
        </p>
      )}

      {creating && (
        <WorkFormDialog
          initialTitle={searching ? term : ''}
          initialMode="own"
          onSaved={(work) => onSelectMedia(work.id)}
          onClose={() => setCreating(false)}
        />
      )}
    </section>
  )
}
