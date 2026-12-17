import { useEffect, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { worksApi, type Franchise } from '@/api/works'
import { describeApiError } from '@/utils/apiError'
import { CollectionStrip } from './CollectionStrip'
import { worksLabel } from '@/utils/text'
import { MouseLoader } from '@/components/layout/MouseLoader'

interface FranchisePageProps {
  franchiseId: number
  onBack: () => void
  onSelectMedia: (id: number) => void
}

export const FranchisePage = ({ franchiseId, onBack, onSelectMedia }: FranchisePageProps) => {
  const [franchise, setFranchise] = useState<Franchise | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setFranchise(null)
    setError(null)
    worksApi
      .getFranchise(franchiseId)
      .then((data) => {
        if (!cancelled) setFranchise(data)
      })
      .catch((err) => {
        if (!cancelled) setError(describeApiError(err))
      })
    return () => {
      cancelled = true
    }
  }, [franchiseId])

  const total = franchise?.collections.reduce((sum, collection) => sum + collection.entries.length, 0) ?? 0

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
      ) : !franchise ? (
        <div className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
          <MouseLoader label="Ładowanie uniwersum..." />
        </div>
      ) : (
        <section className="space-y-6 rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-6 shadow-xs">
          <div>
            <h1 className="text-3xl font-extrabold tracking-tight text-[#3B2A1E]">{franchise.name}</h1>
            <p className="text-sm text-[#7D6149]">
              {worksLabel(total)} w {franchise.collections.length}{' '}
              {franchise.collections.length === 1 ? 'serii' : 'seriach'}
            </p>
          </div>

          {franchise.collections.map((collection) => (
            <CollectionStrip key={collection.id} collection={collection} onSelectMedia={onSelectMedia} />
          ))}
        </section>
      )}
    </div>
  )
}
