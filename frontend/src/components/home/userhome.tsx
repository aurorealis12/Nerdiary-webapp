import { useEffect, useState } from 'react'
import { Star, Bookmark, FolderHeart, Sparkles, ChevronRight, Eye, EyeOff, } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { apiClient } from "@/api/client";
import { worksApi, type Work, type PaginatedResponse } from "@/api/works";
import { libraryApi, type LibraryEntry } from '@/api/library'
import { WorkCover, MEDIA_TYPE_LABELS } from '@/components/media/WorkCover'

interface UserHomeProps {
  onSelectMedia?: (id: number) => void
}

export const UserHome = ({ onSelectMedia }: UserHomeProps) => {
  const [showProgressBar, setShowProgressBar] = useState(true)
  const [entries, setEntries] = useState<LibraryEntry[]>([])
  const [works, setWorks] = useState<Work[]>([])
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      libraryApi.getMyLibrary().catch(() => [] as LibraryEntry[]),
      worksApi.getAll().catch(() => [] as Work[]),
    ])
      .then(([libraryData, worksData]) => {
        setEntries(libraryData)
        setWorks(worksData)
      })
      .finally(() => setIsLoading(false))
  }, [])

  // Dopasowujemy pełny obiekt dzieła z /works/, jeśli /library/ zwraca samo ID w polu `work`
  const resolveWork = (entry: LibraryEntry): Work | undefined => {
    if (typeof entry.work === 'object' && entry.work !== null) {
      return entry.work
    }
    return works.find((w) => w.id === entry.work)
  }

  // 4 ostatnio aktualizowane pozycje w bibliotece
  const recentActivities = [...entries]
    .sort((a, b) => b.id - a.id)
    .slice(0, 4)

  // Rekomendacje: dzieła z /works/, których użytkownik jeszcze nie ma w bibliotece
  const libraryWorkIds = new Set(
    entries.map((e) => (typeof e.work === 'object' ? e.work.id : e.work))
  )
  const recommendations = works
    .filter((w) => !libraryWorkIds.has(w.id))
    .slice(0, 6)

  // Dynamiczne liczniki list statusów z API
  const libraryLists = [
    {
      id: 'in_progress',
      name: 'Aktualne',
      count: entries.filter((e) => e.status === 'in_progress').length,
    },
    {
      id: 'planned',
      name: 'Następne',
      count: entries.filter((e) => e.status === 'planned').length,
    },
    {
      id: 'completed',
      name: 'Skończone',
      count: entries.filter((e) => e.status === 'completed').length,
    },
    {
      id: 'dropped',
      name: 'Porzucone',
      count: entries.filter((e) => e.status === 'dropped').length,
    },
  ]

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* LEWA KOLUMNA: OSTATNIA AKTYWNOŚĆ + REKOMENDACJE */}
      <div className="flex flex-col gap-6 lg:col-span-8">
        {/* OSTATNIA AKTYWNOŚĆ */}
        <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <h1 className="text-xl font-bold text-[#3B2A1E]">Ostatnia aktywność</h1>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setShowProgressBar((prev) => !prev)}
              className="h-7 gap-1.5 text-xs text-[#6E543E] hover:bg-[#E8DEC8] hover:text-[#3B2A1E]"
            >
              {showProgressBar ? (
                <>
                  <EyeOff className="h-3.5 w-3.5" />
                  Ukryj pasek postępu
                </>
              ) : (
                <>
                  <Eye className="h-3.5 w-3.5" />
                  Pokaż pasek postępu
                </>
              )}
            </Button>
          </div>

          {isLoading ? (
            <p className="py-6 text-center text-sm text-[#7D6149]">Ładowanie aktywności...</p>
          ) : recentActivities.length === 0 ? (
            <p className="py-6 text-center text-sm text-[#7D6149]">
              Twoja biblioteka jest jeszcze pusta. Wybierz dzieło z rekomendacji poniżej, aby je dodać!
            </p>
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {recentActivities.map((entry) => {
                const work = resolveWork(entry)
                if (!work) return null

                return (
                  <article
                    key={entry.id}
                    onClick={() => onSelectMedia?.(work.id)}
                    className="group flex cursor-pointer gap-3.5 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-3 transition-all hover:border-[#8C5A3C] hover:shadow-xs"
                  >
                    {/* Miniatura okładki po lewej */}
                    <div className="relative flex aspect-2/3 w-22 shrink-0 flex-col justify-between overflow-hidden rounded-md border border-[#CBB9A3] p-1.5 text-[#FAF6F0]">
                      <WorkCover
                        cover={work.cover}
                        title={work.title}
                        mediaType={work.media_type}
                      />
                      <div className="absolute inset-0 bg-gradient-to-b from-stone-900/30 to-stone-950/80" />
                      <span className="relative z-10 w-fit rounded bg-[#FAF6F0]/20 px-1 py-0.5 text-[9px] font-semibold backdrop-blur-xs">
                        {MEDIA_TYPE_LABELS[work.media_type]}
                      </span>
                      <span className="relative z-10 line-clamp-2 text-[10px] leading-tight font-bold">
                        {work.title}
                      </span>
                    </div>

                    {/* Szczegóły po prawej */}
                    <div className="flex min-w-0 flex-1 flex-col justify-between">
                      <div>
                        <h2 className="truncate text-base font-bold text-[#3B2A1E] group-hover:text-[#6B4423]">
                          {work.title}
                        </h2>
                        <div className="mt-1 space-y-0.5 text-[11px] leading-tight text-[#7D6149]">
                          {entry.started_at && (
                            <p>
                              Data rozpoczęcia:{' '}
                              {new Date(entry.started_at).toLocaleDateString('pl-PL')}
                            </p>
                          )}
                          {entry.updated_at && (
                            <p>
                              Ostatnia aktywność:{' '}
                              {new Date(entry.updated_at).toLocaleDateString('pl-PL')}
                            </p>
                          )}
                        </div>
                      </div>

                      {/* Pasek postępu (0–100) */}
                      {showProgressBar && (
                        <div className="my-2">
                          <div className="h-3.5 w-full overflow-hidden rounded-full border border-[#CBB9A3] bg-[#E8DEC8]">
                            <div
                              className="flex h-full items-center bg-[#6B4423] px-2 text-[9px] font-bold text-[#FAF6F0] transition-all"
                              style={{ width: `${entry.progress}%` }}
                            >
                              {entry.progress}%
                            </div>
                          </div>
                        </div>
                      )}

                      {/* Gwiazdki (1–5 lub null) + Tagi */}
                      <div className="mt-1 space-y-1.5">
                        <div className="flex items-center gap-0.5">
                          {Array.from({ length: 5 }).map((_, i) => (
                            <Star
                              key={i}
                              className={`h-3.5 w-3.5 ${
                                entry.rating != null && i < entry.rating
                                  ? 'fill-[#8C5A3C] text-[#8C5A3C]'
                                  : 'text-[#D5C5B2]'
                              }`}
                            />
                          ))}
                        </div>

                        {entry.tags && entry.tags.length > 0 && (
                          <div className="flex flex-wrap gap-1">
                            {entry.tags.map((tag) => (
                              <span
                                key={tag.id}
                                className="rounded border border-[#D5C5B2] bg-[#F3ECE1] px-1.5 py-0.5 text-[10px] font-medium text-[#5C4534]"
                              >
                                #{tag.name}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </section>

        {/* MOŻE CI SIĘ SPODOBAĆ (REKOMENDACJE Z /works/) */}
        <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-bold text-[#3B2A1E]">
              Może ci się spodobać (rekomendacje)
            </h2>
            <span className="text-xs font-medium text-[#7D6149]">Odkryj z katalogu</span>
          </div>

          {recommendations.length === 0 ? (
            <p className="py-4 text-center text-sm text-[#7D6149]">
              Brak nowych propozycji do wyświetlenia.
            </p>
          ) : (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-6">
              {recommendations.map((item) => (
                <article
                  key={item.id}
                  onClick={() => onSelectMedia?.(item.id)}
                  className="group relative flex aspect-2/3 cursor-pointer flex-col justify-between overflow-hidden rounded-lg border border-[#CBB9A3] p-2 text-[#FAF6F0] shadow-xs transition-transform hover:-translate-y-1"
                >
                  <WorkCover cover={item.cover} title={item.title} mediaType={item.media_type} />
                  <div className="absolute inset-0 bg-gradient-to-b from-stone-800/40 to-stone-950/85" />
                  <span className="relative z-10 w-fit rounded bg-[#FAF6F0]/20 px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-xs">
                    {MEDIA_TYPE_LABELS[item.media_type]}
                  </span>
                  <h3 className="relative z-10 line-clamp-2 text-xs leading-tight font-semibold text-[#FAF6F0]">
                    {item.title}
                  </h3>
                </article>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* PRAWA KOLUMNA: BIBLIOTEKA */}
      <aside className="relative flex flex-col justify-between rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs lg:col-span-4">
        <div>
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-xl font-bold text-[#3B2A1E]">Biblioteka</h2>
            <span className="rounded-full bg-[#E4D7C5] px-2.5 py-0.5 text-xs font-semibold text-[#6B4423]">
              {entries.length} dzieł
            </span>
          </div>

          <div className="max-h-[460px] space-y-2 overflow-y-auto pr-1">
            {libraryLists.map((list) => (
              <button
                key={list.id}
                type="button"
                className="group flex w-full cursor-pointer items-center justify-between rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] px-3.5 py-2.5 text-left transition-colors hover:border-[#8C5A3C] hover:bg-[#EFE6D8]"
              >
                <div className="flex items-center gap-2.5">
                  {list.id === 'dropped' ? (
                    <FolderHeart className="h-4 w-4 shrink-0 text-[#8C5A3C]" />
                  ) : (
                    <Bookmark className="h-4 w-4 shrink-0 text-[#6B4423]" />
                  )}
                  <span className="text-sm font-medium text-[#3B2A1E]">{list.name}</span>
                </div>

                <div className="flex items-center gap-1.5 text-xs text-[#7D6149]">
                  <span>{list.count}</span>
                  <ChevronRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </div>
              </button>
            ))}
          </div>
        </div>

        <div className="mt-5 flex items-center justify-between rounded-lg border border-dashed border-[#CBB9A3] bg-[#FAF6F0]/70 px-3 py-2 text-xs text-[#6E543E]">
          <span className="flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5 text-[#8C5A3C]" />
            Maskotka Nerdiary pilnuje Twoich półek
          </span>
          <span className="text-lg transition-transform duration-300 hover:scale-125 hover:rotate-12 select-none">
            🦔
          </span>
        </div>
      </aside>
    </div>
  )
}