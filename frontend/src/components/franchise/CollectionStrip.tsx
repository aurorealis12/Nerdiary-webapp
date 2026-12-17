import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import type { Collection } from '@/api/works'

interface CollectionStripProps {
  collection: Collection
  // The work that is open now, so that it is marked.
  currentWorkId?: number
  onSelectMedia: (id: number) => void
}

// One series: a row of covers in the order of the series.
export const CollectionStrip = ({ collection, currentWorkId, onSelectMedia }: CollectionStripProps) => {
  if (collection.entries.length === 0) return null

  return (
    <div>
      <h3 className="mb-2 flex items-baseline gap-2 text-sm font-bold text-[#3B2A1E]">
        {collection.name}
        {collection.kind && <span className="text-xs font-medium text-[#7D6149]">{collection.kind}</span>}
      </h3>

      <ul className="flex gap-3 overflow-x-auto pb-2">
        {collection.entries.map(({ position, work }) => {
          const current = work.id === currentWorkId
          return (
            <li key={work.id} className="w-24 shrink-0">
              <button
                type="button"
                onClick={() => onSelectMedia(work.id)}
                aria-current={current ? 'true' : undefined}
                className="block w-full cursor-pointer text-left"
              >
                <span
                  className={`group relative block aspect-2/3 w-full overflow-hidden rounded-lg border shadow-xs transition-transform hover:-translate-y-0.5 ${
                    current ? 'border-[#6B4423] ring-2 ring-[#6B4423]' : 'border-[#CBB9A3]'
                  }`}
                >
                  <WorkCover cover={work.cover} title={work.title} mediaType={work.media_type} />
                  {position && (
                    <span className="absolute top-1 left-1 rounded bg-stone-950/70 px-1.5 py-0.5 text-[10px] font-bold text-[#FAF6F0]">
                      {position}
                    </span>
                  )}
                </span>
                <span className="mt-1 line-clamp-2 block text-xs leading-tight font-semibold text-[#3B2A1E]">
                  {work.title}
                </span>
                <span className="block text-[10px] text-[#7D6149]">{MEDIA_TYPE_LABELS[work.media_type]}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
