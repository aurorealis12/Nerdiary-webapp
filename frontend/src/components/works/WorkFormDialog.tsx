import { useEffect, useRef, useState, type ChangeEvent, type SubmitEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { worksApi, workCreators, type Genre, type MediaType, type Work } from '@/api/works'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import { MEDIA_TYPE_ORDER, selectClass } from '@/components/library/constants'
import { describeApiError } from '@/utils/apiError'
import { ExternalSearch } from '@/components/works/ExternalSearch'

const MAX_COVER_SIZE = 5 * 1024 * 1024 // the same limit as in the backend
const COVER_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const MAX_CREATORS = 5

const CREATOR_LABELS: Record<MediaType, string> = {
  book: 'Autor',
  comic: 'Autor',
  movie: 'Reżyser',
  series: 'Reżyser',
  music: 'Wykonawca',
  game: 'Deweloper / studio',
}

export interface WorkFormDialogProps {
  // Set when editing your own work; empty for a new one.
  work?: Work
  initialTitle?: string
  // The tab a new work starts on (the header search opens the form, it has searched the internet already).
  initialMode?: 'external' | 'own'
  onSaved: (work: Work) => void
  onClose: () => void
}

type Mode = 'external' | 'own'

const MODES: { id: Mode; label: string }[] = [
  { id: 'external', label: 'Znajdź w internecie' },
  { id: 'own', label: 'Dodaj własne' },
]

export const WorkFormDialog = ({
  work,
  initialTitle = '',
  initialMode = 'external',
  onSaved,
  onClose,
}: WorkFormDialogProps) => {
  const fileInput = useRef<HTMLInputElement>(null)
  // A new work is first searched for in the external catalogues; editing is always the form.
  const [mode, setMode] = useState<Mode>(work ? 'own' : initialMode)
  const initialYear = work?.release_date?.slice(0, 4) ?? ''

  const [mediaType, setMediaType] = useState<MediaType>(work?.media_type ?? 'book')
  const [title, setTitle] = useState(work?.title ?? initialTitle)
  const [creators, setCreators] = useState(work ? workCreators(work).join(', ') : '')
  const [year, setYear] = useState(initialYear)
  const [description, setDescription] = useState(work?.description ?? '')
  const [genreIds, setGenreIds] = useState<number[]>(work?.genres ?? [])
  const [genres, setGenres] = useState<Genre[]>([])
  const [cover, setCover] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  useEffect(() => {
    worksApi.getGenres().then(setGenres).catch(() => setGenres([]))
  }, [])

  // A temporary address to show the chosen cover before it is sent.
  useEffect(() => {
    if (!cover) {
      setPreview(null)
      return undefined
    }
    const url = URL.createObjectURL(cover)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [cover])

  const handleFile = (e: ChangeEvent<HTMLInputElement>) => {
    const chosen = e.target.files?.[0]
    e.target.value = '' // so that the same file can be chosen again
    if (!chosen) return
    if (!COVER_TYPES.includes(chosen.type)) {
      setError('Dozwolone formaty okładki: JPEG, PNG i WebP.')
      return
    }
    if (chosen.size > MAX_COVER_SIZE) {
      setError('Okładka nie może być większa niż 5 MB.')
      return
    }
    setError(null)
    setCover(chosen)
  }

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    setError(null)

    const names = creators
      .split(',')
      .map((name) => name.trim())
      .filter(Boolean)
    if (names.length > MAX_CREATORS) {
      setError(`Możesz podać najwyżej ${MAX_CREATORS} osoby (oddziel je przecinkami).`)
      return
    }
    const trimmedYear = year.trim()
    if (trimmedYear && !/^\d{4}$/.test(trimmedYear)) {
      setError('Rok wydania powinien mieć 4 cyfry, na przykład 1959.')
      return
    }

    const data = {
      title: title.trim(),
      media_type: mediaType,
      creators: names,
      genres: genreIds,
      description: description.trim(),
      cover,
      // An unchanged year keeps the exact date that is already saved.
      ...(trimmedYear !== initialYear ? { release_date: trimmedYear ? `${trimmedYear}-01-01` : null } : {}),
    }

    setIsSubmitting(true)
    try {
      const saved = work ? await worksApi.update(work.id, data) : await worksApi.create(data)
      onSaved(saved)
      onClose()
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsSubmitting(false)
    }
  }

  const shownCover = preview ?? work?.cover ?? null

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-lg">
        <DialogTitle className="sr-only">{work ? 'Edycja dzieła' : 'Dodaj dzieło'}</DialogTitle>
        <Card className="max-h-[88vh] overflow-y-auto border-[#D5C5B2] bg-[#FAF6F0] text-[#3B2A1E]">
          <CardHeader className="space-y-3">
            <CardTitle>{work ? 'Edytuj dzieło' : 'Dodaj dzieło'}</CardTitle>
            {!work && (
              <div
                role="tablist"
                className="flex w-fit rounded-lg border border-[#D5C5B2] bg-[#F3ECE1] p-0.5 text-sm font-semibold"
              >
                {MODES.map(({ id, label }) => (
                  <button
                    key={id}
                    type="button"
                    role="tab"
                    aria-selected={mode === id}
                    onClick={() => setMode(id)}
                    className={`cursor-pointer rounded-md px-3 py-1.5 transition-colors ${
                      mode === id ? 'bg-[#6B4423] text-[#FAF6F0]' : 'text-[#4A3525] hover:bg-[#E8DEC8]'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )}
            {mode === 'own' && (
              <CardDescription>
                Własne dzieła widzisz tylko Ty. Nie trafiają do wspólnego katalogu.
              </CardDescription>
            )}
          </CardHeader>

          {mode === 'external' ? (
            <>
              <CardContent>
                <ExternalSearch
                  initialQuery={initialTitle}
                  onAdded={(added) => {
                    onSaved(added)
                    onClose()
                  }}
                />
              </CardContent>
              <CardFooter>
                <Button type="button" variant="ghost" className="flex-1" onClick={onClose}>
                  Anuluj
                </Button>
              </CardFooter>
            </>
          ) : (
          <form onSubmit={handleSubmit} className="flex flex-col gap-(--card-spacing)">

            <CardContent className="space-y-4">
              {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

              <div className="flex gap-4">
                <div className="shrink-0 space-y-2">
                  <div className="relative flex aspect-2/3 w-24 items-center justify-center overflow-hidden rounded-lg border border-[#CBB9A3] bg-[#E8DEC8] text-center text-[11px] text-[#7D6149]">
                    {shownCover ? (
                      <img src={shownCover} alt="Okładka" className="h-full w-full object-cover" />
                    ) : (
                      'Brak okładki'
                    )}
                  </div>
                  <input
                    ref={fileInput}
                    type="file"
                    accept={COVER_TYPES.join(',')}
                    onChange={handleFile}
                    className="hidden"
                  />
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="w-24"
                    onClick={() => fileInput.current?.click()}
                  >
                    {shownCover ? 'Zmień' : 'Wybierz'}
                  </Button>
                </div>

                <div className="min-w-0 flex-1 space-y-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="work-type">Typ</Label>
                    <select
                      id="work-type"
                      value={mediaType}
                      onChange={(e) => setMediaType(e.target.value as MediaType)}
                      className={`${selectClass} w-full`}
                    >
                      {MEDIA_TYPE_ORDER.map((value) => (
                        <option key={value} value={value}>
                          {MEDIA_TYPE_LABELS[value]}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="work-title">Tytuł</Label>
                    <Input
                      id="work-title"
                      required
                      autoFocus
                      maxLength={255}
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                    />
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div className="col-span-2 space-y-1.5">
                  <Label htmlFor="work-creators">{CREATOR_LABELS[mediaType]}</Label>
                  <Input
                    id="work-creators"
                    value={creators}
                    onChange={(e) => setCreators(e.target.value)}
                    placeholder="np. Frank Herbert (kilka osób po przecinku)"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="work-year">Rok</Label>
                  <Input
                    id="work-year"
                    inputMode="numeric"
                    maxLength={4}
                    value={year}
                    onChange={(e) => setYear(e.target.value)}
                    placeholder="1959"
                  />
                </div>
              </div>

              {genres.length > 0 && (
                <div className="space-y-2">
                  <Label>Gatunki</Label>
                  <div className="flex flex-wrap gap-1.5">
                    {genres.map((genre) => {
                      const active = genreIds.includes(genre.id)
                      return (
                        <button
                          key={genre.id}
                          type="button"
                          aria-pressed={active}
                          onClick={() =>
                            setGenreIds((current) =>
                              active ? current.filter((id) => id !== genre.id) : [...current, genre.id]
                            )
                          }
                          className={`cursor-pointer rounded-md border px-2 py-1 text-xs font-medium transition-colors ${
                            active
                              ? 'border-[#6B4423] bg-[#6B4423] text-[#FAF6F0]'
                              : 'border-[#D5C5B2] bg-[#F3ECE1] text-[#4A3525] hover:bg-[#E8DEC8]'
                          }`}
                        >
                          {genre.name}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}

              <div className="space-y-1.5">
                <Label htmlFor="work-description">Opis</Label>
                <Textarea
                  id="work-description"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  rows={3}
                />
              </div>
            </CardContent>

            <CardFooter className="gap-2">
              <Button type="button" variant="ghost" className="flex-1" onClick={onClose}>
                Anuluj
              </Button>
              <Button type="submit" className="flex-1" disabled={isSubmitting || !title.trim()}>
                {isSubmitting ? 'Zapisywanie...' : work ? 'Zapisz' : 'Dodaj dzieło'}
              </Button>
            </CardFooter>
          </form>
          )}
        </Card>
      </DialogContent>
    </Dialog>
  )
}
