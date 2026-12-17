import { useEffect, useState } from 'react'
import { Sparkles } from 'lucide-react'
import type { MediaType, WorkSuggestion } from '@/api/works'
import { worksApi } from '@/api/works'
import { SuggestionsGrid } from '@/components/media/SuggestionsGrid'

interface BrowseSuggestionsProps {
  mediaType: MediaType | null // one chosen type, or every type
  onSelectMedia: (id: number) => void
}

// "Dla Ciebie" on the browse page: suggestions from your ratings, of the chosen type.
// Only works found by taste are shown here; popular and new works have their own sections.
export const BrowseSuggestions = ({ mediaType, onSelectMedia }: BrowseSuggestionsProps) => {
  const [items, setItems] = useState<WorkSuggestion[]>([])

  useEffect(() => {
    let cancelled = false
    worksApi
      .getSuggested({ type: mediaType ?? undefined, limit: 6 })
      .then((data) => !cancelled && setItems(data.filter((item) => item.reason !== 'popular' && item.reason !== 'new')))
      .catch(() => !cancelled && setItems([]))
    return () => {
      cancelled = true
    }
  }, [mediaType])

  if (items.length === 0) return null

  return (
    <section className="space-y-3 rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-4">
      <h2 className="flex items-center gap-2 text-lg font-bold text-[#3B2A1E]">
        <Sparkles className="h-5 w-5 text-[#6B4423]" />
        Dla Ciebie
        <span className="text-xs font-medium text-[#7D6149]">na podstawie Twoich ocen</span>
      </h2>
      <SuggestionsGrid items={items} onSelectMedia={onSelectMedia} />
    </section>
  )
}
