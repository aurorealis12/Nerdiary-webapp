import { useEffect, useState } from 'react'
import { Globe } from 'lucide-react'
import { externalApi, type ExternalResult } from '@/api/external'
import type { WorkUniverse } from '@/api/works'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { ExternalWorkCard } from '@/components/works/ExternalWorkCard'

// Titles compared without case and accents ("Wiedzmin" = "Wiedźmin").
const normalize = (text: string) =>
  text
    .toLowerCase()
    .replace(/ł/g, 'l')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .trim()

interface UniverseExternalProps {
  universe: WorkUniverse
  onSelectMedia: (id: number) => void
}

// "Więcej z internetu" under a universe: the sources searched by the universe's name (or the series'
// name), without the works that are already in it. Logged-in users only, like every external search.
export const UniverseExternal = ({ universe, onSelectMedia }: UniverseExternalProps) => {
  const [results, setResults] = useState<ExternalResult[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const name = universe.franchises[0]?.name ?? universe.collections[0]?.name ?? ''

  useEffect(() => {
    if (name.length < 3) return undefined
    let cancelled = false
    setIsLoading(true)
    externalApi
      .search(name, 'all')
      .then((data) => !cancelled && setResults(data.results))
      .catch(() => !cancelled && setResults([]))
      .finally(() => !cancelled && setIsLoading(false))
    return () => {
      cancelled = true
    }
  }, [name])

  const collections = [...universe.franchises.flatMap((f) => f.collections), ...universe.collections]
  const works = collections.flatMap((collection) => collection.entries.map((entry) => entry.work))
  const ids = new Set(works.map((work) => work.id))
  const titles = new Set(works.map((work) => normalize(work.title)))
  const shown = results.filter(
    (result) =>
      result.media_type !== 'music' &&
      !(result.work_id && ids.has(result.work_id)) &&
      !titles.has(normalize(result.title))
  )

  if (name.length < 3 || (!isLoading && shown.length === 0)) return null

  return (
    <section className="space-y-3 border-t border-[#D5C5B2] pt-4">
      <h3 className="flex items-center gap-2 text-sm font-bold text-[#3B2A1E]">
        <Globe className="h-4 w-4 text-[#6B4423]" />
        Więcej z internetu
        <span className="text-xs font-normal text-[#7D6149]">kliknij, aby dodać do katalogu</span>
      </h3>
      {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}
      {isLoading ? (
        <div className="py-4 text-center text-sm">
          <MouseLoader label="Szukam w internecie..." />
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-3 sm:grid-cols-5 lg:grid-cols-7">
          {shown.map((result) => (
            <ExternalWorkCard
              key={`${result.source}:${result.external_id}`}
              result={result}
              onSelectMedia={onSelectMedia}
              onError={setError}
            />
          ))}
        </div>
      )}
    </section>
  )
}
