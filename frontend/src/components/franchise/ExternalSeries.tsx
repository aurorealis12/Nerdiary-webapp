import { useEffect, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { EXTERNAL_SOURCE_NAMES, externalApi, type WorkSeries } from '@/api/external'
import { ExternalWorkCard } from '@/components/works/ExternalWorkCard'

interface ExternalSeriesProps {
  workId: number
  onSelectMedia: (id: number) => void
  onOpenUniverse: (name: string) => void
}

// "Z tej serii" for a work that nobody put into a series here: the source knows its series
// (TMDB film collections, IGDB game series), so it is shown without anything set up by hand.
export const ExternalSeries = ({ workId, onSelectMedia, onOpenUniverse }: ExternalSeriesProps) => {
  const [series, setSeries] = useState<WorkSeries | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setSeries(null)
    externalApi
      .getSeries(workId)
      .then((data) => !cancelled && setSeries(data))
      .catch(() => !cancelled && setSeries(null))
    return () => {
      cancelled = true
    }
  }, [workId])

  if (!series?.name || !series.source) return null

  return (
    <Card className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs">
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 pb-2">
        <div>
          <CardTitle className="text-xl font-bold text-[#3B2A1E]">Z tej serii: {series.name}</CardTitle>
          <p className="mt-1 text-xs text-[#7D6149]">
            Według {EXTERNAL_SOURCE_NAMES[series.source]}. Kliknij, aby otworzyć albo dodać do katalogu.
          </p>
        </div>
        <button
          type="button"
          onClick={() => onOpenUniverse(series.name as string)}
          className="flex cursor-pointer items-center gap-1 text-sm font-bold text-[#6B4423] hover:underline"
        >
          Całe uniwersum
          <ChevronRight className="h-4 w-4" />
        </button>
      </CardHeader>
      <CardContent className="space-y-3">
        {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}
        <ol className="grid grid-cols-3 gap-3 sm:grid-cols-5 lg:grid-cols-7">
          {series.results.map((result, index) => (
            <li
              key={`${result.source}:${result.external_id}`}
              className={`relative ${result.work_id === workId ? 'rounded-lg ring-2 ring-[#6B4423] ring-offset-2 ring-offset-[#F3ECE1]' : ''}`}
            >
              <span className="absolute -top-1.5 -left-1.5 z-20 rounded bg-stone-950/80 px-1.5 py-0.5 text-[10px] font-bold text-[#FAF6F0]">
                {index + 1}
              </span>
              {result.work_id === workId ? (
                <div className="pointer-events-none">
                  <ExternalWorkCard result={result} />
                </div>
              ) : (
                <ExternalWorkCard result={result} onSelectMedia={onSelectMedia} onError={setError} />
              )}
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}
