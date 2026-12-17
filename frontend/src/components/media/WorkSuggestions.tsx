import { useEffect, useState } from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { worksApi, type WorkSuggestion } from '@/api/works'
import { SuggestionsGrid } from '@/components/media/SuggestionsGrid'
import { workPageReason } from '@/utils/suggestions'

interface WorkSuggestionsProps {
  workId: number
  onSelectMedia?: (id: number) => void
}

// "Może ci się spodobać" on a work page (logged in): works like this one and works liked by its fans,
// without the ones like works you rated low. Hidden when there is nothing to suggest.
export const WorkSuggestions = ({ workId, onSelectMedia }: WorkSuggestionsProps) => {
  const [items, setItems] = useState<WorkSuggestion[]>([])

  useEffect(() => {
    let cancelled = false
    worksApi
      .getSuggested({ work: workId, limit: 6 })
      .then((data) => !cancelled && setItems(data))
      .catch(() => !cancelled && setItems([]))
    return () => {
      cancelled = true
    }
  }, [workId])

  if (items.length === 0) return null

  return (
    <Card className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs">
      <CardHeader className="pb-2">
        <CardTitle className="text-xl font-bold text-[#3B2A1E]">Może ci się spodobać</CardTitle>
        <p className="text-xs text-[#7D6149]">Podobne dzieła i to, co lubią osoby, którym podobało się to dzieło.</p>
      </CardHeader>
      <CardContent>
        <SuggestionsGrid items={items} onSelectMedia={onSelectMedia} reason={workPageReason} />
      </CardContent>
    </Card>
  )
}
