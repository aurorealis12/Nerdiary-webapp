import { useState } from 'react'
import { EXTERNAL_SOURCE_NAMES, externalApi, type ExternalResult } from '@/api/external'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { describeApiError } from '@/utils/apiError'

interface ExternalWorkCardProps {
  result: ExternalResult
  onSelectMedia?: (id: number) => void
  onError?: (message: string) => void
}

// A work from TMDB, IGDB, Open Library or MusicBrainz: a click adds it to the catalogue and opens it
// (or just opens it, when somebody added it already). The dashed border tells it from our own works.
export const ExternalWorkCard = ({ result, onSelectMedia, onError }: ExternalWorkCardProps) => {
  const [importing, setImporting] = useState(false)

  const choose = async () => {
    if (result.work_id) {
      onSelectMedia?.(result.work_id)
      return
    }
    setImporting(true)
    try {
      const work = await externalApi.importWork(result)
      onSelectMedia?.(work.id)
    } catch (err) {
      onError?.(describeApiError(err))
    } finally {
      setImporting(false)
    }
  }

  return (
    <button
      type="button"
      disabled={importing}
      onClick={choose}
      className="group flex w-full cursor-pointer flex-col gap-1.5 text-left disabled:cursor-wait"
    >
      <div className="relative aspect-2/3 w-full overflow-hidden rounded-lg border border-dashed border-[#B8A48C] shadow-xs transition-transform group-hover:-translate-y-1">
        <WorkCover cover={result.cover || null} title={result.title} mediaType={result.media_type} />
        <span className="absolute top-2 left-2 z-10 rounded bg-stone-950/55 px-1.5 py-0.5 text-[10px] font-semibold text-[#FAF6F0] backdrop-blur-xs">
          {MEDIA_TYPE_LABELS[result.media_type]}
        </span>
        <span className="absolute right-2 bottom-2 z-10 rounded bg-[#FAF6F0]/90 px-1.5 py-0.5 text-[10px] font-semibold text-[#6B4423]">
          {importing ? 'Dodawanie...' : result.work_id ? 'W katalogu' : `+ ${EXTERNAL_SOURCE_NAMES[result.source]}`}
        </span>
      </div>
      <div className="min-w-0">
        <h3 className="line-clamp-2 text-xs leading-tight font-semibold text-[#3B2A1E] group-hover:text-[#6B4423]">
          {result.title}
        </h3>
        {result.release_date && <p className="text-[11px] text-[#7D6149]">{result.release_date.slice(0, 4)}</p>}
      </div>
    </button>
  )
}
