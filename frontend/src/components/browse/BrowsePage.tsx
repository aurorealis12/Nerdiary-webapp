import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Search, SlidersHorizontal, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  BROWSE_PAGE_SIZE,
  releaseYear,
  workCreators,
  worksApi,
  type BrowseGenre,
  type MediaType,
  type Work,
  type WorkOrdering,
} from '@/api/works'
import { libraryApi, type Tag } from '@/api/library'
import { useAuth } from '@/contexts/AuthContext'
import { BrowseSuggestions } from '@/components/browse/BrowseSuggestions'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { MEDIA_TYPE_ORDER, selectClass } from '@/components/library/constants'
import { describeApiError } from '@/utils/apiError'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { ExternalResults } from '@/components/browse/ExternalResults'
import { Mascot } from '@/components/layout/Mascot'

// The server is typo tolerant from 3 characters; shorter text would find too much.
const MIN_SEARCH_LENGTH = 3

type SortChoice = WorkOrdering | 'match'

// `new` is the latest release, `added` the latest added to the catalogue.
const SORT_LABELS: Record<SortChoice, string> = {
  match: 'Najlepiej dopasowane',
  popular: 'Najpopularniejsze',
  new: 'Najnowsze',
  added: 'Ostatnio dodane',
  title: 'Tytuł A–Z',
}

// Waits for a pause in typing before the value is used.
const useDebounced = <T,>(value: T, delay = 400): T => {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay)
    return () => window.clearTimeout(timer)
  }, [value, delay])
  return debounced
}

const toYear = (text: string): number | null => {
  const year = Number(text)
  return text.length === 4 && Number.isInteger(year) ? year : null
}

interface BrowsePageProps {
  initialMediaTypes?: MediaType[]
  onMediaTypesChange?: (mediaTypes: MediaType[]) => void
  onSelectMedia: (id: number) => void
}

// Book length by page count (Open Library gives the median of the editions).
type BookLength = 'short' | 'medium' | 'long'
const BOOK_LENGTHS: Record<BookLength, { label: string; min: number | null; max: number | null }> = {
  short: { label: 'Krótkie (do 200 stron)', min: null, max: 200 },
  medium: { label: 'Średnie (200–400)', min: 200, max: 400 },
  long: { label: 'Długie (ponad 400)', min: 400, max: null },
}

export const BrowsePage = ({ initialMediaTypes = [], onSelectMedia, onMediaTypesChange }: BrowsePageProps) => {
  const { user } = useAuth()

  const [query, setQuery] = useState('')
  const [mediaTypes, setMediaTypes] = useState<MediaType[]>(initialMediaTypes)
  const [genreKeys, setGenreKeys] = useState<string[]>([])
  const [yearFrom, setYearFrom] = useState('')
  const [yearTo, setYearTo] = useState('')
  const [length, setLength] = useState<BookLength | null>(null)
  const [creator, setCreator] = useState('')
  const [tagId, setTagId] = useState<number | null>(null)
  // null: chosen automatically (the best match when searching, else the most popular).
  const [sort, setSort] = useState<SortChoice | null>(null)

  const [genres, setGenres] = useState<BrowseGenre[]>([])
  const [tags, setTags] = useState<Tag[]>([])
  const [works, setWorks] = useState<Work[]>([])
  const [count, setCount] = useState(0)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filtersOpen, setFiltersOpen] = useState(false)

  const term = useDebounced(query.trim())
  const searching = term.length >= MIN_SEARCH_LENGTH
  const debouncedCreator = useDebounced(creator.trim())
  const debouncedYearFrom = useDebounced(yearFrom)
  const debouncedYearTo = useDebounced(yearTo)

  // "Best match" only makes sense with a search; without one it falls back to popularity.
  const effectiveSort: SortChoice =
    sort === null || (sort === 'match' && !searching) ? (searching ? 'match' : 'popular') : sort

  // Genres of the chosen types only; a genre left out by a type change no longer filters.
  const chosenGenres = genres.filter((genre) => genreKeys.includes(genre.key))
  const genreIds = chosenGenres.flatMap((genre) => genre.ids)

  // Book length only counts while every chosen type is a book or a comic.
  const booksOnly = mediaTypes.length > 0 && mediaTypes.every((type) => type === 'book' || type === 'comic')
  const pages = booksOnly && length ? BOOK_LENGTHS[length] : { min: null, max: null }

  const filters = {
    search: searching ? term : undefined,
    media_types: mediaTypes,
    // Chosen genres none of our works has: no catalogue work matches (id 0 does not exist).
    genres: chosenGenres.length > 0 && genreIds.length === 0 ? [0] : genreIds,
    year_from: toYear(debouncedYearFrom),
    year_to: toYear(debouncedYearTo),
    pages_min: pages.min,
    pages_max: pages.max,
    creator: debouncedCreator || undefined,
    tag: user ? tagId : null,
    ordering: effectiveSort === 'match' ? undefined : effectiveSort,
  }
  const filtersKey = JSON.stringify(filters)

  // A change of the filters starts again from the first page, without an extra request.
  const [pageState, setPageState] = useState({ key: filtersKey, page: 1 })
  const page = pageState.key === filtersKey ? pageState.page : 1
  const pageCount = Math.max(1, Math.ceil(count / BROWSE_PAGE_SIZE))

  const typesKey = mediaTypes.join(',')
  useEffect(() => {
    let cancelled = false
    worksApi
      .getBrowseGenres(typesKey ? (typesKey.split(',') as MediaType[]) : [])
      .then((data) => {
        if (!cancelled) setGenres(data)
      })
      .catch(() => {
        if (!cancelled) setGenres([])
      })
    return () => {
      cancelled = true
    }
  }, [typesKey])

  useEffect(() => {
    if (!user) return undefined
    let cancelled = false
    libraryApi
      .getTags()
      .then((loaded) => {
        if (!cancelled) setTags(loaded)
      })
      .catch(() => {
        // Tags are an extra filter; the page works without them.
      })
    return () => {
      cancelled = true
    }
  }, [user])

  // `filtersKey` stands for all of the filters. Answers to outdated filters are ignored.
  useEffect(() => {
    let cancelled = false
    setIsLoading(true)
    worksApi
      .browse({ ...(JSON.parse(filtersKey) as typeof filters), page })
      .then((data) => {
        if (cancelled) return
        setWorks(data.results)
        setCount(data.count)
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
  }, [filtersKey, page])

  const goToPage = (next: number) => {
    setPageState({ key: filtersKey, page: next })
    document.querySelector('main')?.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const toggle = <T,>(values: T[], value: T): T[] =>
    values.includes(value) ? values.filter((item) => item !== value) : [...values, value]

  const hasFilters =
    query.trim() !== '' ||
    mediaTypes.length > 0 ||
    chosenGenres.length > 0 ||
    yearFrom !== '' ||
    yearTo !== '' ||
    (booksOnly && length !== null) ||
    creator.trim() !== '' ||
    tagId !== null

  const changeMediaTypes = (next: MediaType[]) => {
    setMediaTypes(next)
    onMediaTypesChange?.(next)
  }

  const resetFilters = () => {
    setQuery('')
    changeMediaTypes([])
    setGenreKeys([])
    setYearFrom('')
    setYearTo('')
    setLength(null)
    setCreator('')
    setTagId(null)
  }

  const tooShort = query.trim().length > 0 && query.trim().length < MIN_SEARCH_LENGTH
  const yearInvalid = [yearFrom, yearTo].some((text) => text !== '' && toYear(text) === null)

  const chipClass = (active: boolean) =>
    `rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
      active
        ? 'border-[#6B4423] bg-[#6B4423] text-[#FAF6F0] hover:bg-[#54341A]'
        : 'border-[#D5C5B2] bg-[#FAF6F0] text-[#4A3525] hover:bg-[#E8DEC8]'
    }`

  const filterPanel = (
    <div className="flex flex-col gap-5 rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-4">
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-xs font-bold tracking-wide text-[#7D6149] uppercase">Typ</legend>
        <div className="flex flex-wrap gap-1.5">
          {MEDIA_TYPE_ORDER.map((value) => (
            <button
              key={value}
              type="button"
              aria-pressed={mediaTypes.includes(value)}
              onClick={() => changeMediaTypes(toggle(mediaTypes, value))}
              className={chipClass(mediaTypes.includes(value))}
            >
              {MEDIA_TYPE_LABELS[value]}
            </button>
          ))}
        </div>
      </fieldset>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-xs font-bold tracking-wide text-[#7D6149] uppercase">Rok wydania</legend>
        <div className="flex items-center gap-2">
          <Input
            inputMode="numeric"
            maxLength={4}
            value={yearFrom}
            onChange={(e) => setYearFrom(e.target.value.replace(/\D/g, ''))}
            placeholder="od"
            aria-label="Rok wydania od"
            className="h-8 border-[#D5C5B2] bg-[#FAF6F0] text-sm"
          />
          <span className="text-[#8C6D53]">–</span>
          <Input
            inputMode="numeric"
            maxLength={4}
            value={yearTo}
            onChange={(e) => setYearTo(e.target.value.replace(/\D/g, ''))}
            placeholder="do"
            aria-label="Rok wydania do"
            className="h-8 border-[#D5C5B2] bg-[#FAF6F0] text-sm"
          />
        </div>
        {yearInvalid && <p className="text-xs text-[#8C6D53]">Wpisz rok czterema cyframi, np. 1999.</p>}
      </fieldset>

      {booksOnly && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-xs font-bold tracking-wide text-[#7D6149] uppercase">Długość</legend>
          <div className="flex flex-wrap gap-1.5">
            {(Object.keys(BOOK_LENGTHS) as BookLength[]).map((value) => (
              <button
                key={value}
                type="button"
                aria-pressed={length === value}
                onClick={() => setLength((current) => (current === value ? null : value))}
                className={chipClass(length === value)}
              >
                {BOOK_LENGTHS[value].label}
              </button>
            ))}
          </div>
          {length && (
            <p className="text-xs text-[#8C6D53]">Tylko książki ze znaną liczbą stron.</p>
          )}
        </fieldset>
      )}

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-xs font-bold tracking-wide text-[#7D6149] uppercase">
          Autor, reżyser, artysta
        </legend>
        <Input
          type="search"
          value={creator}
          onChange={(e) => setCreator(e.target.value)}
          placeholder="np. Sapkowski"
          aria-label="Twórca"
          className="h-8 border-[#D5C5B2] bg-[#FAF6F0] text-sm"
        />
      </fieldset>

      {user && tags.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-xs font-bold tracking-wide text-[#7D6149] uppercase">Moje tagi</legend>
          <select
            value={tagId ?? ''}
            onChange={(e) => setTagId(e.target.value ? Number(e.target.value) : null)}
            aria-label="Mój tag"
            className={`${selectClass} w-full`}
          >
            <option value="">Dowolny</option>
            {tags.map((tag) => (
              <option key={tag.id} value={tag.id}>
                #{tag.name}
              </option>
            ))}
          </select>
        </fieldset>
      )}

      {genres.length > 0 && (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-xs font-bold tracking-wide text-[#7D6149] uppercase">Gatunki</legend>
          <ul className="flex max-h-72 flex-col gap-1 overflow-y-auto pr-1">
            {genres.map((genre) => (
              <li key={genre.key}>
                <label className="flex cursor-pointer items-center gap-2 rounded-md px-1.5 py-1 text-sm text-[#3B2A1E] hover:bg-[#E8DEC8]">
                  <input
                    type="checkbox"
                    checked={genreKeys.includes(genre.key)}
                    onChange={() => setGenreKeys((current) => toggle(current, genre.key))}
                    className="h-3.5 w-3.5 accent-[#6B4423]"
                  />
                  {genre.name}
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      )}
    </div>
  )

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="flex items-center gap-3 text-2xl font-extrabold tracking-tight text-[#3B2A1E]">
          Przeglądaj
          {mediaTypes.length === 1 && <Mascot key={mediaTypes[0]} mediaType={mediaTypes[0]} className="h-16 w-auto" />}
        </h1>
        <Button
          variant="outline"
          size="sm"
          onClick={() => setFiltersOpen((open) => !open)}
          aria-expanded={filtersOpen}
          className="gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8] lg:hidden"
        >
          <SlidersHorizontal />
          Filtry
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <aside className={`lg:col-span-3 ${filtersOpen ? '' : 'hidden lg:block'}`}>{filterPanel}</aside>

        <section className="flex flex-col gap-4 lg:col-span-9">
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-3">
            <div className="relative min-w-48 flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#8C6D53]" />
              <Input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Szukaj po tytule lub twórcy..."
                aria-label="Szukaj w katalogu"
                className="h-8 border-[#D5C5B2] bg-[#FAF6F0] pl-8 text-sm"
              />
            </div>
            <select
              value={effectiveSort}
              onChange={(e) => setSort(e.target.value as SortChoice)}
              aria-label="Sortowanie"
              className={selectClass}
            >
              {(Object.keys(SORT_LABELS) as SortChoice[])
                .filter((choice) => choice !== 'match' || searching)
                .map((choice) => (
                  <option key={choice} value={choice}>
                    {SORT_LABELS[choice]}
                  </option>
                ))}
            </select>
          </div>

          {tooShort && (
            <p className="-mt-2 text-xs text-[#8C6D53]">Wpisz co najmniej {MIN_SEARCH_LENGTH} litery, aby wyszukać.</p>
          )}

          {user && !searching && page === 1 && mediaTypes.length <= 1 && (
            <BrowseSuggestions mediaType={mediaTypes[0] ?? null} onSelectMedia={onSelectMedia} />
          )}

          <div className="flex items-baseline justify-between">
            <h2 className="text-lg font-bold text-[#3B2A1E]">
              Wyniki <span className="text-sm font-medium text-[#7D6149]">({count})</span>
              {isLoading && works.length > 0 && <MouseLoader inline label="" size={20} className="ml-2" />}
            </h2>
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={resetFilters} className="gap-1 text-xs text-[#6B4423]">
                <X />
                Wyczyść filtry
              </Button>
            )}
          </div>

          {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

          {isLoading && works.length === 0 ? (
            <div className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
              <MouseLoader label="Ładowanie katalogu..." />
            </div>
          ) : works.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#B8A48C] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
              {hasFilters ? 'Nic nie pasuje do wybranych filtrów.' : 'Katalog jest jeszcze pusty.'}
            </div>
          ) : (
            <ul
              className={`grid grid-cols-2 gap-4 transition-opacity sm:grid-cols-3 xl:grid-cols-5 ${
                isLoading ? 'opacity-60' : ''
              }`}
            >
              {works.map((work) => {
                const creators = workCreators(work)
                const year = releaseYear(work)
                return (
                  <li key={work.id}>
                    <button
                      type="button"
                      onClick={() => onSelectMedia(work.id)}
                      className="group flex w-full flex-col gap-2 text-left"
                    >
                      <div className="relative aspect-2/3 w-full overflow-hidden rounded-lg border border-[#CBB9A3] shadow-xs transition-transform group-hover:-translate-y-1">
                        <WorkCover cover={work.cover} title={work.title} mediaType={work.media_type} />
                        <span className="absolute top-2 left-2 z-10 rounded bg-stone-950/55 px-1.5 py-0.5 text-[10px] font-semibold text-[#FAF6F0] backdrop-blur-xs">
                          {MEDIA_TYPE_LABELS[work.media_type]}
                        </span>
                      </div>
                      <div className="min-w-0">
                        <h3 className="line-clamp-2 text-sm leading-tight font-semibold text-[#3B2A1E] group-hover:text-[#6B4423]">
                          {work.title}
                        </h3>
                        <p className="mt-0.5 truncate text-xs text-[#7D6149]">
                          {[creators.join(', '), year].filter(Boolean).join(' · ')}
                        </p>
                      </div>
                    </button>
                  </li>
                )
              })}
            </ul>
          )}

          {pageCount > 1 && (
            <nav className="flex items-center justify-center gap-3" aria-label="Strony wyników">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1 || isLoading}
                onClick={() => goToPage(page - 1)}
                className="gap-1 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <ChevronLeft />
                Poprzednia
              </Button>
              <span className="text-xs text-[#7D6149]">
                Strona {page} z {pageCount}
              </span>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= pageCount || isLoading}
                onClick={() => goToPage(page + 1)}
                className="gap-1 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                Następna
                <ChevronRight />
              </Button>
            </nav>
          )}

          {page === 1 && (
            <ExternalResults
              term={term}
              mediaTypes={mediaTypes}
              genreNames={chosenGenres.map((genre) => genre.name)}
              yearFrom={toYear(debouncedYearFrom)}
              yearTo={toYear(debouncedYearTo)}
              pagesMin={pages.min}
              pagesMax={pages.max}
              shownIds={works.map((work) => work.id)}
              onSelectMedia={onSelectMedia}
            />
          )}
        </section>
      </div>
    </div>
  )
}
