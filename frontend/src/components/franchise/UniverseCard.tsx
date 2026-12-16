import { useEffect, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { worksApi, type WorkUniverse } from '@/api/works'
import { useAuth } from '@/contexts/AuthContext'
import { CollectionStrip } from './CollectionStrip'
import { UniverseExternal } from './UniverseExternal'

interface UniverseCardProps {
  workId: number
  onSelectMedia: (id: number) => void
  onOpenFranchise: (id: number) => void
}

// "From this universe" on the work page. Nothing is shown for a work without a series.
export const UniverseCard = ({ workId, onSelectMedia, onOpenFranchise }: UniverseCardProps) => {
  const { user } = useAuth()
  const [universe, setUniverse] = useState<WorkUniverse | null>(null)

  useEffect(() => {
    let cancelled = false
    setUniverse(null)
    worksApi
      .getUniverse(workId)
      .then((data) => {
        if (!cancelled) setUniverse(data)
      })
      .catch(() => {
        // The card is only an addition to the page, so a failure just hides it.
      })
    return () => {
      cancelled = true
    }
  }, [workId])

  if (!universe || (universe.franchises.length === 0 && universe.collections.length === 0)) return null

  return (
    <Card className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs">
      <CardHeader className="pb-2">
        <CardTitle className="text-xl font-bold text-[#3B2A1E]">
          {universe.franchises.length > 0 ? 'Z tego uniwersum' : 'Z tej serii'}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-6">
        {universe.franchises.map((franchise) => (
          <section key={franchise.id} className="space-y-3">
            <button
              type="button"
              onClick={() => onOpenFranchise(franchise.id)}
              className="flex cursor-pointer items-center gap-1 text-base font-extrabold text-[#6B4423] hover:underline"
            >
              {franchise.name}
              <ChevronRight className="h-4 w-4" />
            </button>
            {franchise.collections.map((collection) => (
              <CollectionStrip
                key={collection.id}
                collection={collection}
                currentWorkId={workId}
                onSelectMedia={onSelectMedia}
              />
            ))}
          </section>
        ))}

        {universe.collections.map((collection) => (
          <CollectionStrip
            key={collection.id}
            collection={collection}
            currentWorkId={workId}
            onSelectMedia={onSelectMedia}
          />
        ))}

        {user && <UniverseExternal universe={universe} onSelectMedia={onSelectMedia} />}
      </CardContent>
    </Card>
  )
}
