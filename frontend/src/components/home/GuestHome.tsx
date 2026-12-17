import { useEffect, useState } from 'react'
import { Star, Users, Tags, Library, Sparkles } from 'lucide-react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { AuthForm } from '@/components/layout/AuthForm'
import { worksApi, type Work } from '@/api/works'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { MouseLoader } from '@/components/layout/MouseLoader'

const INFO_SECTIONS = [
  {
    title: 'Czym jest Nerdiary?',
    description:
      'Nerdiary to Twoje osobiste centrum kultury i rozrywki. Jedno spójne miejsce, w którym zbierzesz wszystkie obejrzane filmy, ograne tytuły, przeczytane książki oraz przesłuchane albumy muzyczne.',
    icon: Sparkles,
  },
  {
    title: 'Uzupełniaj swoją kolekcję dzieł',
    description:
      'Oznaczaj tytuły jako ukończone, w trakcie lub planowane. Śledź swoje postępy i miej zawsze pod ręką pełną historię tego, co już poznałeś i po co zamierzasz sięgnąć w najbliższym czasie.',
    icon: Library,
  },
  {
    title: 'Pisz recenzje',
    description:
      'Wystawiaj oceny w skali od 1 do 5, zapisuj własne przemyślenia po seansie lub lekturze i dziel się dłuższymi recenzjami ze społecznością Nerdiary.',
    icon: Star,
  },
  {
    title: 'Dodawaj znajomych i polecaj im dzieła',
    description:
      'Obserwuj aktywność znajomych, sprawdzaj, co ostatnio ocenili i wysyłaj im bezpośrednie rekomendacje tytułów, które koniecznie muszą poznać.',
    icon: Users,
  },
  {
    title: 'Twórz własne listy i tagi — Segreguj jak lubisz',
    description:
      'Buduj autorskie zestawienia tematyczne (np. „Najlepsze sci-fi lat 90.” albo „Książki na urlop”), oznaczaj dzieła własnymi tagami i filtruj swoją bibliotekę dokładnie według własnych zasad.',
    icon: Tags,
  },
]

const LOAD_ERROR = 'Nie udało się załadować dzieł. Sprawdź połączenie i odśwież stronę.'

interface GuestHomeProps {
  onSelectMedia?: (id: number) => void
}

export const GuestHome = ({ onSelectMedia }: GuestHomeProps) => {
  const [authModalOpen, setAuthModalOpen] = useState(false)
  const [authDefaultTab, setAuthDefaultTab] = useState<'login' | 'register'>('login')
  const [popularWorks, setPopularWorks] = useState<Work[]>([])
  const [recentlyAdded, setRecentlyAdded] = useState<Work[]>([])
  const [isLoadingWorks, setIsLoadingWorks] = useState(true)
  // A section whose list could not be loaded says so instead of "no works".
  const [popularFailed, setPopularFailed] = useState(false)
  const [addedFailed, setAddedFailed] = useState(false)

  useEffect(() => {
    let cancelled = false
    // Popular: in the most libraries. Recently added: the newest works in the catalogue.
    // `null` marks a list that failed to load.
    Promise.all([
      worksApi
        .browse({ ordering: 'popular' })
        .then((data) => data.results.slice(0, 10))
        .catch(() => null),
      worksApi
        .browse({ ordering: 'added' })
        .then((data) => data.results.slice(0, 8))
        .catch(() => null),
    ])
      .then(([popular, added]) => {
        if (cancelled) return
        setPopularWorks(popular ?? [])
        setRecentlyAdded(added ?? [])
        setPopularFailed(popular === null)
        setAddedFailed(added === null)
      })
      .finally(() => !cancelled && setIsLoadingWorks(false))
    return () => {
      cancelled = true
    }
  }, [])

  const openAuthModal = (tab: 'login' | 'register') => {
    setAuthDefaultTab(tab)
    setAuthModalOpen(true)
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Welcome banner (call to action) */}
      <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] px-6 py-5 shadow-xs">
        <h1 className="text-center text-lg font-bold text-[#3B2A1E] sm:text-xl">
          Załóż swoją wirtualną bibliotekę z Nerdiary już dzisiaj!
        </h1>
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-[#E2D6C5] pt-3 text-sm">
          <button
            type="button"
            onClick={() => openAuthModal('login')}
            className="cursor-pointer font-semibold text-[#6B4423] underline-offset-4 hover:underline"
          >
            Zaloguj się.
          </button>
          <span className="text-[#6E543E]">
            Nie masz konta?{' '}
            <button
              type="button"
              onClick={() => openAuthModal('register')}
              className="cursor-pointer font-semibold text-[#6B4423] underline-offset-4 hover:underline"
            >
              Zarejestruj się
            </button>
          </span>
        </div>
      </section>

      {/* Section 1: popular works */}
      <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xl font-bold text-[#3B2A1E]">Popularne dzieła</h2>
          <span className="text-xs font-medium text-[#7D6149]">Najczęściej w bibliotekach</span>
        </div>

        {isLoadingWorks ? (
          <div className="py-6 text-center text-sm"><MouseLoader label="Ładowanie katalogu..." /></div>
        ) : popularWorks.length === 0 ? (
          <p role={popularFailed ? 'alert' : undefined} className="py-6 text-center text-sm text-[#7D6149]">
            {popularFailed ? LOAD_ERROR : 'Brak dzieł w bazie.'}
          </p>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 lg:grid-cols-10">
            {popularWorks.map((item, index) => (
              <article
                key={item.id}
                onClick={() => onSelectMedia?.(item.id)}
                className="group relative flex aspect-2/3 cursor-pointer flex-col justify-between overflow-hidden rounded-lg border border-[#CBB9A3] p-2 text-[#FAF6F0] shadow-xs transition-transform hover:-translate-y-1"
              >
                <WorkCover cover={item.cover} title={item.title} mediaType={item.media_type} />
                <div className="absolute inset-0 bg-gradient-to-b from-stone-800/40 to-stone-950/85" />

                <div className="relative z-10 flex items-center justify-between">
                  <span className="rounded bg-[#FAF6F0]/20 px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-xs">
                    {MEDIA_TYPE_LABELS[item.media_type]}
                  </span>
                </div>

                <div className="relative z-10">
                  <span className="block text-lg leading-none font-black text-[#FAF6F0]/90 drop-shadow">
                    {index + 1}
                  </span>
                  <h3 className="mt-1 line-clamp-2 text-[11px] leading-tight font-medium text-[#FAF6F0]">
                    {item.title}
                  </h3>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {/* Section 2: recently added */}
      <section className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-5 shadow-xs">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-xl font-bold text-[#3B2A1E]">Ostatnio dodane</h2>
          <span className="text-xs font-medium text-[#7D6149]">Nowości w katalogu</span>
        </div>

        {isLoadingWorks ? (
          <div className="py-6 text-center text-sm"><MouseLoader label="Ładowanie nowości..." /></div>
        ) : recentlyAdded.length === 0 ? (
          <p role={addedFailed ? 'alert' : undefined} className="py-6 text-center text-sm text-[#7D6149]">
            {addedFailed ? LOAD_ERROR : 'Brak dzieł w bazie.'}
          </p>
        ) : (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-8">
            {recentlyAdded.map((item) => (
              <article
                key={item.id}
                onClick={() => onSelectMedia?.(item.id)}
                className="group relative flex aspect-2/3 cursor-pointer flex-col justify-between overflow-hidden rounded-lg border border-[#CBB9A3] p-2.5 text-[#FAF6F0] shadow-xs transition-transform hover:-translate-y-1"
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

      {/* About the app */}
      <div className="flex flex-col gap-4">
        {INFO_SECTIONS.map(({ title, description, icon: Icon }) => (
          <Card
            key={title}
            className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs transition-colors hover:border-[#B69D82]"
          >
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2.5 text-xl font-bold text-[#3B2A1E]">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#E4D7C5] text-[#6B4423]">
                  <Icon className="h-4 w-4" />
                </div>
                {title}
              </CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm leading-relaxed text-[#5C4534] sm:text-base">{description}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Dialog open={authModalOpen} onOpenChange={setAuthModalOpen}>
        <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-md">
          <DialogTitle className="sr-only">Logowanie lub rejestracja</DialogTitle>
          <AuthForm defaultTab={authDefaultTab} />
        </DialogContent>
      </Dialog>
    </div>
  )
}