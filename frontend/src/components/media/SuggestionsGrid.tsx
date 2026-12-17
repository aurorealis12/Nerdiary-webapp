import type { WorkSuggestion } from '@/api/works'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { suggestionReason } from '@/utils/suggestions'

interface SuggestionsGridProps {
  items: WorkSuggestion[]
  onSelectMedia?: (id: number) => void
  reason?: (item: WorkSuggestion) => string
  className?: string
}

// Covers of suggested works, each with the reason it is suggested underneath.
export const SuggestionsGrid = ({
  items,
  onSelectMedia,
  reason = suggestionReason,
  className = 'grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-6',
}: SuggestionsGridProps) => (
  <div className={className}>
    {items.map((item) => (
      <div key={item.work.id} className="flex flex-col gap-1.5">
        <article
          onClick={() => onSelectMedia?.(item.work.id)}
          title={reason(item)}
          className="group relative flex aspect-2/3 cursor-pointer flex-col justify-between overflow-hidden rounded-lg border border-[#CBB9A3] p-2 text-[#FAF6F0] shadow-xs transition-transform hover:-translate-y-1"
        >
          <WorkCover cover={item.work.cover} title={item.work.title} mediaType={item.work.media_type} />
          <div className="absolute inset-0 bg-gradient-to-b from-stone-800/40 to-stone-950/85" />
          <span className="relative z-10 w-fit rounded bg-[#FAF6F0]/20 px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-xs">
            {MEDIA_TYPE_LABELS[item.work.media_type]}
          </span>
          <h3 className="relative z-10 line-clamp-2 text-xs leading-tight font-semibold text-[#FAF6F0]">
            {item.work.title}
          </h3>
        </article>
        <p className="line-clamp-2 text-[10px] leading-tight text-[#7D6149]">{reason(item)}</p>
      </div>
    ))}
  </div>
)
