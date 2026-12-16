import { useEffect, useState } from 'react'
import { ArrowLeft, Globe } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { EXTERNAL_SOURCE_NAMES, externalApi, type ExternalUniverse } from '@/api/external'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { ExternalWorkCard } from '@/components/works/ExternalWorkCard'
import { describeApiError } from '@/utils/apiError'

const GROUP_TITLES: Record<string, string> = {
  movie: 'Filmy',
  series: 'Seriale',
  game: 'Gry',
  book: 'Książki',
}

interface ExternalUniversePageProps {
  query: string
  onBack: () => void
  onSelectMedia: (id: number) => void
}

// A universe put together from the sources by its name: the film series (TMDB), the game series (IGDB),
// and series and books of that name. Nothing is stored until somebody adds a work.
export const ExternalUniversePage = ({ query, onBack, onSelectMedia }: ExternalUniversePageProps) => {
  const [universe, setUniverse] = useState<ExternalUniverse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setUniverse(null)
    setError(null)
    externalApi
      .universe(query)
      .then((data) => !cancelled && setUniverse(data))
      .catch((err) => !cancelled && setError(describeApiError(err)))
    return () => {
      cancelled = true
    }
  }, [query])

  return (
    <div className="flex flex-col gap-4">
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

      {error ? (
        <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>
      ) : !universe ? (
        <div className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
          <MouseLoader label="Zbieram uniwersum z internetu..." />
        </div>
      ) : !universe.found ? (
        <div className="rounded-xl border border-dashed border-[#B8A48C] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
          Nie znaleźliśmy w internecie serii o nazwie „{query}”.
        </div>
      ) : (
        <section className="space-y-6 rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-6 shadow-xs">
          <div>
            <h1 className="flex items-center gap-2 text-2xl font-extrabold text-[#3B2A1E]">
              <Globe className="h-6 w-6 text-[#6B4423]" />
              Uniwersum: {universe.name}
            </h1>
            <p className="mt-1 text-xs text-[#7D6149]">
              Zebrane z TMDB, IGDB i Open Library po nazwie. Serie filmów i gier są dokładne, seriale i książki
              dobieramy po tytule, więc może trafić się coś spoza uniwersum. Kliknij dzieło, aby dodać je do katalogu.
            </p>
          </div>

          {universe.groups.map((group) => (
            <div key={group.media_type} className="space-y-3">
              <h2 className="text-lg font-bold text-[#3B2A1E]">
                {GROUP_TITLES[group.media_type] ?? group.media_type}
                {group.name && <span className="ml-2 text-sm font-normal text-[#7D6149]">seria „{group.name}”</span>}
              </h2>
              <div className="grid grid-cols-3 gap-3 sm:grid-cols-5 lg:grid-cols-7">
                {group.results.map((result) => (
                  <ExternalWorkCard
                    key={`${result.source}:${result.external_id}`}
                    result={result}
                    onSelectMedia={onSelectMedia}
                    onError={setError}
                  />
                ))}
              </div>
            </div>
          ))}

          {universe.unavailable.length > 0 && (
            <p className="text-xs text-[#7D6149]">
              Niedostępne teraz: {universe.unavailable.map((source) => EXTERNAL_SOURCE_NAMES[source]).join(', ')}.
            </p>
          )}
        </section>
      )}
    </div>
  )
}
