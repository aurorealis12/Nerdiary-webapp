import { ArrowLeft, ExternalLink } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

// An approved TMDB logo, linked from TMDB's "Logos & Attribution" page, unmodified.
const TMDB_LOGO =
  'https://www.themoviedb.org/assets/v4/logos/v2/blue_long_2-9665a76b1ae401a510ec1e0ca40ddcb3b0cfe45f1d51b77a308fea0845885648.svg'

interface Source {
  name: string
  url: string
  what: string
  notice: string
  logo?: string
}

// The attributions the sources ask for (backend/EXTERNAL_SOURCES.md).
const SOURCES: Source[] = [
  {
    name: 'TMDB (The Movie Database)',
    url: 'https://www.themoviedb.org',
    what: 'Filmy i seriale: tytuły, daty, twórcy, gatunki, opisy i plakaty.',
    notice:
      'This product uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.',
    logo: TMDB_LOGO,
  },
  {
    name: 'IGDB',
    url: 'https://www.igdb.com',
    what: 'Gry: tytuły, daty premier, studia, gatunki, opisy i okładki.',
    notice: 'Dane o grach pochodzą z IGDB.com (Twitch).',
  },
  {
    name: 'Open Library',
    url: 'https://openlibrary.org',
    what: 'Książki i komiksy: tytuły, autorzy, lata wydania, opisy i okładki.',
    notice: 'Dane o książkach pochodzą z Open Library (Internet Archive).',
  },
  {
    name: 'MusicBrainz',
    url: 'https://musicbrainz.org',
    what: 'Muzyka: albumy, wykonawcy, daty wydania i gatunki.',
    notice:
      'Podstawowe dane MusicBrainz są udostępnione na licencji CC0, a przypisania gatunków na licencji CC BY-NC-SA 3.0.',
  },
  {
    name: 'Cover Art Archive',
    url: 'https://coverartarchive.org',
    what: 'Okładki albumów muzycznych (tylko linkujemy, nie kopiujemy plików).',
    notice: 'Okładki należą do ich właścicieli praw autorskich.',
  },
]

interface DataSourcesPageProps {
  onBack: () => void
}

export const DataSourcesPage = ({ onBack }: DataSourcesPageProps) => (
  <div className="flex flex-col gap-5">
    <div className="flex items-start gap-3">
      <Button variant="ghost" size="icon" aria-label="Wróć" onClick={onBack}>
        <ArrowLeft className="h-5 w-5" />
      </Button>
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-[#3B2A1E]">Źródła danych</h1>
        <p className="text-sm text-[#7D6149]">
          Dzieła z katalogu pochodzą z otwartych serwisów. Zapisujemy tylko podstawowe dane, a opisy i okładki
          pobieramy na bieżąco ze źródła. Nerdiary jest projektem niekomercyjnym.
        </p>
      </div>
    </div>

    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      {SOURCES.map((source) => (
        <Card key={source.name} className="border-[#D5C5B2] bg-[#F3ECE1] text-[#3B2A1E] shadow-xs">
          <CardHeader>
            <CardTitle className="flex items-center justify-between gap-3 text-lg">
              <a
                href={source.url}
                target="_blank"
                rel="noreferrer noopener"
                className="inline-flex items-center gap-1.5 hover:underline"
              >
                {source.name}
                <ExternalLink className="h-4 w-4" />
              </a>
              {source.logo && (
                <img src={source.logo} alt="Logo TMDB" className="h-3 w-auto shrink-0" referrerPolicy="no-referrer" />
              )}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm text-[#4A3525]">
            <p>{source.what}</p>
            <p className="text-xs text-[#7D6149]">{source.notice}</p>
          </CardContent>
        </Card>
      ))}
    </div>
  </div>
)
