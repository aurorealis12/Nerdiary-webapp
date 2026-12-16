import { useEffect, useRef, useState } from 'react'
import { Layers, Plus, Search } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { worksApi, workCreators, releaseYear, type Work } from '@/api/works'
import { useAuth } from '@/contexts/AuthContext'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { WorkFormDialog } from '@/components/works/WorkFormDialog'

const MIN_LENGTH = 2
const MAX_RESULTS = 8

interface Result {
  work: Work
  own: boolean
}

interface FranchiseResult {
  id: number
  name: string
}

interface SearchBoxProps {
  onSelectMedia: (id: number) => void
  onSelectFranchise: (id: number) => void
}

export const SearchBox = ({ onSelectMedia, onSelectFranchise }: SearchBoxProps) => {
  const { user } = useAuth()
  const container = useRef<HTMLDivElement>(null)
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<Result[]>([])
  const [franchises, setFranchises] = useState<FranchiseResult[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState(false)
  const [creating, setCreating] = useState(false)

  const term = query.trim()
  const active = term.length >= MIN_LENGTH

  // Waits for a pause in typing, and ignores answers to an outdated query.
  useEffect(() => {
    if (!active) return undefined
    let cancelled = false
    const timer = window.setTimeout(() => {
      setIsLoading(true)
      Promise.all([
        worksApi.getAll({ search: term }),
        user ? worksApi.getMine(term).catch(() => [] as Work[]) : Promise.resolve([] as Work[]),
        // Franchises are an addition to the results, so a failure here is not an error.
        worksApi.searchFranchises(term).catch(() => [] as FranchiseResult[]),
      ])
        .then(([catalogue, mine, foundFranchises]) => {
          if (cancelled) return
          setFranchises(foundFranchises.slice(0, 3))
          setResults(
            [
              ...mine.map((work) => ({ work, own: true })),
              ...catalogue.map((work) => ({ work, own: false })),
            ].slice(0, MAX_RESULTS)
          )
          setFailed(false)
        })
        .catch(() => {
          if (!cancelled) setFailed(true)
        })
        .finally(() => {
          if (!cancelled) setIsLoading(false)
        })
    }, 300)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [term, active, user])

  // Closes the results after a click outside of the box.
  useEffect(() => {
    const close = (event: MouseEvent) => {
      if (container.current && !container.current.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const choose = (id: number) => {
    setOpen(false)
    setQuery('')
    setResults([])
    setFranchises([])
    onSelectMedia(id)
  }

  const chooseFranchise = (id: number) => {
    setOpen(false)
    setQuery('')
    setResults([])
    setFranchises([])
    onSelectFranchise(id)
  }

  return (
    <div ref={container} className="relative ml-2 max-w-xs flex-1">
      <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#8C6D53]" />
      <Input
        type="search"
        value={query}
        onChange={(e) => {
          setQuery(e.target.value)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}
        placeholder="Szukaj filmów, gier, książek..."
        aria-label="Szukaj dzieł"
        className="h-9 border-[#D5C5B2] bg-[#FAF6F0] pl-9 text-sm text-[#3B2A1E] placeholder:text-[#9A7E66]"
      />

      {open && active && (
        <div className="absolute top-full left-0 z-40 mt-1.5 w-[min(28rem,90vw)] overflow-hidden rounded-xl border border-[#D5C5B2] bg-[#FAF6F0] shadow-lg">
          {failed ? (
            <p className="p-3 text-sm text-destructive">Nie udało się wyszukać. Spróbuj ponownie.</p>
          ) : isLoading && results.length === 0 ? (
            <p className="p-3 text-sm text-[#7D6149]">Szukam...</p>
          ) : results.length === 0 && franchises.length === 0 ? (
            <p className="p-3 text-sm text-[#7D6149]">Nic nie znaleziono dla „{term}”.</p>
          ) : (
            <ul className="max-h-96 divide-y divide-[#E8DEC8] overflow-y-auto">
              {franchises.map((franchise) => (
                <li key={`franchise-${franchise.id}`}>
                  <button
                    type="button"
                    onClick={() => chooseFranchise(franchise.id)}
                    className="flex w-full cursor-pointer items-center gap-3 px-3 py-2 text-left hover:bg-[#F3ECE1]"
                  >
                    <span className="flex h-12 w-8 shrink-0 items-center justify-center rounded border border-[#CBB9A3] bg-[#E8DEC8] text-[#6B4423]">
                      <Layers className="h-4 w-4" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-bold text-[#3B2A1E]">{franchise.name}</span>
                      <span className="block text-xs text-[#7D6149]">Uniwersum</span>
                    </span>
                  </button>
                </li>
              ))}
              {results.map(({ work, own }) => {
                const details = [workCreators(work).join(', '), releaseYear(work)].filter(Boolean).join(' · ')
                return (
                  <li key={work.id}>
                    <button
                      type="button"
                      onClick={() => choose(work.id)}
                      className="flex w-full cursor-pointer items-center gap-3 px-3 py-2 text-left hover:bg-[#F3ECE1]"
                    >
                      <span className="group relative h-12 w-8 shrink-0 overflow-hidden rounded border border-[#CBB9A3]">
                        <WorkCover cover={work.cover} title={work.title} mediaType={work.media_type} />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-bold text-[#3B2A1E]">{work.title}</span>
                        <span className="block truncate text-xs text-[#7D6149]">
                          {MEDIA_TYPE_LABELS[work.media_type]}
                          {details && ` · ${details}`}
                        </span>
                      </span>
                      {own && (
                        <span className="shrink-0 rounded bg-[#E8DEC8] px-1.5 py-0.5 text-[10px] font-semibold text-[#6B4423]">
                          Twoje
                        </span>
                      )}
                    </button>
                  </li>
                )
              })}
            </ul>
          )}

          {user && (
            <button
              type="button"
              onClick={() => {
                setOpen(false)
                setCreating(true)
              }}
              className="flex w-full cursor-pointer items-center gap-2 border-t border-[#D5C5B2] bg-[#F3ECE1] px-3 py-2.5 text-left text-xs font-semibold text-[#6B4423] hover:bg-[#E8DEC8]"
            >
              <Plus className="h-3.5 w-3.5" />
              Nie ma tego, czego szukasz? Znajdź w internecie lub dodaj własne
            </button>
          )}
        </div>
      )}

      {creating && (
        <WorkFormDialog
          initialTitle={term}
          onSaved={(work) => choose(work.id)}
          onClose={() => setCreating(false)}
        />
      )}
    </div>
  )
}
