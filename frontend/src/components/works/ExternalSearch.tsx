import { useState, type SubmitEvent } from 'react'
import { ExternalLink, Search } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  EXTERNAL_SOURCE_NAMES,
  MIN_EXTERNAL_QUERY,
  SOURCE_BY_TYPE,
  externalApi,
  type ExternalResult,
} from '@/api/external'
import { worksApi, type MediaType, type Work } from '@/api/works'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { MEDIA_TYPE_ORDER, selectClass } from '@/components/library/constants'
import { WorkCover } from '@/components/media/WorkCover'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { describeApiError } from '@/utils/apiError'

interface ExternalSearchProps {
  initialQuery?: string
  onAdded: (work: Work) => void
}

// "Znajdź w internecie": search an external catalogue and add a work with one click.
export const ExternalSearch = ({ initialQuery = '', onAdded }: ExternalSearchProps) => {
  const [mediaType, setMediaType] = useState<MediaType>('book')
  const [query, setQuery] = useState(initialQuery)
  const [results, setResults] = useState<ExternalResult[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isSearching, setIsSearching] = useState(false)
  // The result being added (source + id), so only its button shows progress.
  const [adding, setAdding] = useState<string | null>(null)

  const source = SOURCE_BY_TYPE[mediaType]
  const trimmed = query.trim()

  const handleSearch = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (trimmed.length < MIN_EXTERNAL_QUERY) {
      setError(`Wpisz co najmniej ${MIN_EXTERNAL_QUERY} znaki.`)
      return
    }
    setError(null)
    setIsSearching(true)
    try {
      const data = await externalApi.search(trimmed, mediaType)
      setResults(data.results)
    } catch (err) {
      setResults(null)
      setError(describeApiError(err))
    } finally {
      setIsSearching(false)
    }
  }

  const handleAdd = async (result: ExternalResult) => {
    const key = `${result.source}:${result.external_id}`
    setError(null)
    setAdding(key)
    try {
      // A work already in the catalogue is only opened.
      const work = result.work_id ? await worksApi.getById(result.work_id) : await externalApi.importWork(result)
      onAdded(work)
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setAdding(null)
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={handleSearch} className="space-y-3">
        <div className="grid grid-cols-3 gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="external-type">Typ</Label>
            <select
              id="external-type"
              value={mediaType}
              onChange={(e) => {
                setMediaType(e.target.value as MediaType)
                setResults(null)
              }}
              className={`${selectClass} w-full`}
            >
              {MEDIA_TYPE_ORDER.map((value) => (
                <option key={value} value={value}>
                  {MEDIA_TYPE_LABELS[value]}
                </option>
              ))}
            </select>
          </div>
          <div className="col-span-2 space-y-1.5">
            <Label htmlFor="external-query">Tytuł</Label>
            <div className="flex gap-2">
              <Input
                id="external-query"
                autoFocus
                maxLength={100}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="np. Diuna"
              />
              <Button type="submit" size="icon" aria-label="Szukaj" disabled={isSearching}>
                {isSearching ? <MouseLoader inline label="" size={18} /> : <Search className="h-4 w-4" />}
              </Button>
            </div>
          </div>
        </div>
        <p className="text-xs text-[#7D6149]">
          Szukamy w serwisie {EXTERNAL_SOURCE_NAMES[source]}. Dodane dzieło trafia do wspólnego katalogu, a jego
          opis pobieramy na bieżąco ze źródła.
        </p>
      </form>

      {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      {results !== null && results.length === 0 && (
        <p className="py-4 text-center text-sm text-[#7D6149]">
          Nic nie znaleźliśmy. Spróbuj innego tytułu albo dodaj dzieło ręcznie.
        </p>
      )}

      {results !== null && results.length > 0 && (
        <ul className="divide-y divide-[#E0D3C1] rounded-lg border border-[#D5C5B2] bg-[#F3ECE1]">
          {results.map((result) => {
            const key = `${result.source}:${result.external_id}`
            const year = result.release_date?.slice(0, 4)
            return (
              <li key={key} className="flex items-center gap-3 p-2.5">
                <div className="relative aspect-2/3 w-12 shrink-0 overflow-hidden rounded-md bg-[#E8DEC8]">
                  <WorkCover cover={result.cover || null} title={result.title} mediaType={result.media_type} />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-[#3B2A1E]">{result.title}</p>
                  <p className="truncate text-xs text-[#7D6149]">
                    {[year, result.creators.slice(0, 2).join(', '), result.original_title]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                  {result.source_url && (
                    <a
                      href={result.source_url}
                      target="_blank"
                      rel="noreferrer noopener"
                      className="inline-flex items-center gap-1 text-[11px] text-[#6B4423] hover:underline"
                    >
                      {EXTERNAL_SOURCE_NAMES[result.source]}
                      <ExternalLink className="h-3 w-3" />
                    </a>
                  )}
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant={result.work_id ? 'outline' : 'default'}
                  disabled={adding !== null}
                  onClick={() => handleAdd(result)}
                >
                  {adding === key ? 'Dodawanie...' : result.work_id ? 'Otwórz' : 'Dodaj'}
                </Button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
