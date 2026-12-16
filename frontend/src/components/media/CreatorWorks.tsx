import { useEffect, useState } from 'react'
import { worksApi, type Work, type WorkByCreator } from '@/api/works'
import { useAuth } from '@/contexts/AuthContext'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { ExternalWorkCard } from '@/components/works/ExternalWorkCard'

interface CreatorWorksProps {
  workId: number
  // Shown when the work has no creator or nothing else of theirs is found.
  similarWorks: Work[]
  onSelectMedia?: (id: number) => void
}

const WorkTile = ({ item, onSelectMedia }: { item: Work; onSelectMedia?: (id: number) => void }) => (
  <article
    onClick={() => onSelectMedia?.(item.id)}
    className="group relative flex aspect-2/3 cursor-pointer flex-col justify-between overflow-hidden rounded-lg border border-[#CBB9A3] p-2.5 text-[#FAF6F0] shadow-xs transition-transform hover:-translate-y-1"
  >
    <WorkCover cover={item.cover} title={item.title} mediaType={item.media_type} />
    <div className="absolute inset-0 bg-gradient-to-b from-stone-800/40 to-stone-950/85" />
    <span className="relative z-10 w-fit rounded bg-[#FAF6F0]/20 px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-xs">
      {MEDIA_TYPE_LABELS[item.media_type]}
    </span>
    <h3 className="relative z-10 line-clamp-2 text-xs leading-tight font-semibold text-[#FAF6F0]">{item.title}</h3>
  </article>
)

// "Inne dzieła: <creator>" on a work page: the creator's works in our catalogue, then the ones at the
// source (TMDB, IGDB, Open Library, MusicBrainz) that nobody added yet.
export const CreatorWorks = ({ workId, similarWorks, onSelectMedia }: CreatorWorksProps) => {
  const { user } = useAuth()
  const [data, setData] = useState<WorkByCreator | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setIsLoading(true)
    setData(null)
    setError(null)
    worksApi
      .getByCreator(workId)
      .then((answer) => !cancelled && setData(answer))
      .catch(() => !cancelled && setData(null))
      .finally(() => !cancelled && setIsLoading(false))
    return () => {
      cancelled = true
    }
  }, [workId, user])

  const hasOwn = Boolean(data && (data.works.length > 0 || data.external.length > 0))
  const showSimilar = !isLoading && !hasOwn && similarWorks.length > 0
  if (!isLoading && !hasOwn && !showSimilar && !data?.unavailable) return null

  return (
    <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
      <div className="mb-4 flex items-center justify-between gap-2">
        <h2 className="text-xl font-bold text-[#3B2A1E]">
          {data?.creator && !showSimilar ? `Inne dzieła: ${data.creator}` : 'Może ci się spodobać'}
        </h2>
        <span className="text-xs font-medium text-[#7D6149]">
          {showSimilar ? 'Podobne tytuły' : 'Z katalogu i z internetu'}
        </span>
      </div>

      {error && <div className="mb-3 rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      {isLoading ? (
        <div className="py-6 text-center text-sm">
          <MouseLoader label="Szukam innych dzieł twórcy..." />
        </div>
      ) : (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
          {(showSimilar ? similarWorks : (data?.works ?? [])).map((item) => (
            <WorkTile key={item.id} item={item} onSelectMedia={onSelectMedia} />
          ))}
          {!showSimilar &&
            data?.external.map((result) => (
              <ExternalWorkCard
                key={`${result.source}:${result.external_id}`}
                result={result}
                onSelectMedia={onSelectMedia}
                onError={setError}
              />
            ))}
        </div>
      )}

      {data?.unavailable && (
        <p className="mt-3 text-xs text-[#7D6149]">Źródło w internecie nie odpowiada, pokazujemy tylko nasz katalog.</p>
      )}
    </section>
  )
}
