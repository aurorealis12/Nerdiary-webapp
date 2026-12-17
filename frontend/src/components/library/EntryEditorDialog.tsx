import { useState, type SubmitEvent } from 'react'
import { Plus, Star } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import {
  libraryApi,
  type LibraryEntry,
  type LibraryStatus,
  type Ownership,
  type Tag,
  type UserList,
} from '@/api/library'
import type { WorkSummary } from '@/api/works'
import { describeApiError } from '@/utils/apiError'
import {
  OWNERSHIP_LABELS,
  OWNERSHIP_ORDER,
  STATUS_LABELS,
  STATUS_ORDER,
  canReview,
  selectClass,
} from './constants'

interface EntryEditorDialogProps {
  work: Pick<WorkSummary, 'id' | 'title'>
  // null when the work is not in the library yet: saving adds it.
  entry: LibraryEntry | null
  lists: UserList[]
  tags: Tag[]
  onListsChange: (lists: UserList[]) => void
  onTagsChange: (tags: Tag[]) => void
  // The saved entry, or null when it was removed from the library.
  onSaved: (entry: LibraryEntry | null) => void
  onClose: () => void
}

const toggle = (ids: number[], id: number) =>
  ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]

export const EntryEditorDialog = ({
  work,
  entry,
  lists,
  tags,
  onListsChange,
  onTagsChange,
  onSaved,
  onClose,
}: EntryEditorDialogProps) => {
  const [status, setStatus] = useState<LibraryStatus>(entry?.status ?? 'planned')
  const [ownership, setOwnership] = useState<Ownership>(entry?.ownership ?? '')
  const [rating, setRating] = useState<number | null>(entry?.rating ?? null)
  const [progress, setProgress] = useState(entry?.progress ?? 0)
  const [startedOn, setStartedOn] = useState(entry?.started_on ?? '')
  const [finishedOn, setFinishedOn] = useState(entry?.finished_on ?? '')
  const [review, setReview] = useState(entry?.review ?? '')
  const [selectedLists, setSelectedLists] = useState<number[]>(entry?.lists ?? [])
  const [selectedTags, setSelectedTags] = useState<number[]>(entry?.tags ?? [])
  const [newList, setNewList] = useState('')
  const [newTag, setNewTag] = useState('')
  const [confirmRemove, setConfirmRemove] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  // "Finished" and 100% go together, as on the server (LIBRARY_API.md, `progress`).
  const changeStatus = (value: LibraryStatus) => {
    setStatus(value)
    if (value === 'completed') setProgress(100)
    else if (status === 'completed' && progress === 100) setProgress(0)
  }

  const changeProgress = (value: number) => {
    setProgress(value)
    if (value === 100) setStatus('completed')
    else if (status === 'completed') setStatus('in_progress')
  }

  const addList = async () => {
    const name = newList.trim()
    if (!name) return
    setError(null)
    try {
      const created = await libraryApi.createList(name, true)
      onListsChange([...lists, created].sort((a, b) => a.name.localeCompare(b.name, 'pl')))
      setSelectedLists((current) => [...current, created.id])
      setNewList('')
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  const addTag = async () => {
    const name = newTag.trim()
    if (!name) return
    setError(null)
    try {
      const created = await libraryApi.createTag(name)
      onTagsChange([...tags, created].sort((a, b) => a.name.localeCompare(b.name, 'pl')))
      setSelectedTags((current) => [...current, created.id])
      setNewTag('')
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    setError(null)
    setIsSubmitting(true)
    const final = canReview(status)
    const data = {
      status,
      ownership,
      rating: final ? rating : null,
      progress,
      review: final ? review.trim() : '',
      lists: selectedLists,
      tags: selectedTags,
      started_on: startedOn || null,
      finished_on: final ? finishedOn || null : null,
    }
    try {
      const saved = entry
        ? await libraryApi.updateEntry(entry.id, data)
        : await libraryApi.addEntry({ work: work.id, ...data })
      onSaved(saved)
      onClose()
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleRemove = async () => {
    if (!entry) return
    setError(null)
    setIsSubmitting(true)
    try {
      await libraryApi.deleteEntry(entry.id)
      onSaved(null)
      onClose()
    } catch (err) {
      setError(describeApiError(err))
      setIsSubmitting(false)
    }
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-lg">
        <DialogTitle className="sr-only">Wpis w bibliotece: {work.title}</DialogTitle>
        <Card className="max-h-[88vh] overflow-y-auto border-[#D5C5B2] bg-[#FAF6F0] text-[#3B2A1E]">
          <form onSubmit={handleSubmit} className="flex flex-col gap-(--card-spacing)">
            <CardHeader>
              <CardTitle>{entry ? 'Edytuj wpis' : 'Dodaj do biblioteki'}</CardTitle>
              <p className="text-sm font-medium text-[#6B4423]">{work.title}</p>
            </CardHeader>

            <CardContent className="space-y-5">
              {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="entry-status">Status</Label>
                  <select
                    id="entry-status"
                    value={status}
                    onChange={(e) => changeStatus(e.target.value as LibraryStatus)}
                    className={`${selectClass} w-full`}
                  >
                    {STATUS_ORDER.map((value) => (
                      <option key={value} value={value}>
                        {STATUS_LABELS[value]}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="entry-ownership">Posiadanie</Label>
                  <select
                    id="entry-ownership"
                    value={ownership}
                    onChange={(e) => setOwnership(e.target.value as Ownership)}
                    className={`${selectClass} w-full`}
                  >
                    <option value="">Nie określono</option>
                    {OWNERSHIP_ORDER.map((value) => (
                      <option key={value} value={value}>
                        {OWNERSHIP_LABELS[value]}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {!canReview(status) && (
                <p className="rounded-md bg-[#F3ECE1] p-2.5 text-xs text-[#7D6149]">
                  {entry && (entry.rating || entry.review || entry.finished_on)
                    ? 'Ocena, recenzja i data ukończenia zostaną usunięte: można je mieć tylko przy dziele ukończonym albo porzuconym.'
                    : 'Ocenę, recenzję i datę ukończenia dodasz, gdy dzieło będzie ukończone albo porzucone.'}
                </p>
              )}

              {canReview(status) && (
                <div className="space-y-1.5">
                  <Label>Ocena</Label>
                  <div className="flex items-center gap-1">
                    {Array.from({ length: 5 }).map((_, index) => {
                      const value = index + 1
                      return (
                        <button
                          key={value}
                          type="button"
                          title={rating === value ? 'Usuń ocenę' : `Oceń na ${value}`}
                          onClick={() => setRating(rating === value ? null : value)}
                          className="cursor-pointer p-0.5 transition-transform hover:scale-110"
                        >
                          <Star
                            className={`h-6 w-6 ${
                              (rating ?? 0) >= value ? 'fill-[#8C5A3C] text-[#8C5A3C]' : 'text-[#D5C5B2]'
                            }`}
                          />
                        </button>
                      )
                    })}
                    {rating !== null && <span className="ml-2 text-xs text-[#7D6149]">{rating}/5</span>}
                  </div>
                </div>
              )}

              <div className="space-y-1.5">
                <Label htmlFor="entry-progress">Postęp: {progress}%</Label>
                <input
                  id="entry-progress"
                  type="range"
                  min={0}
                  max={100}
                  step={5}
                  value={progress}
                  onChange={(e) => changeProgress(Number(e.target.value))}
                  className="w-full accent-[#6B4423]"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="entry-started">Rozpoczęto</Label>
                  <Input
                    id="entry-started"
                    type="date"
                    value={startedOn}
                    onChange={(e) => setStartedOn(e.target.value)}
                  />
                </div>
                {canReview(status) && (
                  <div className="space-y-1.5">
                    <Label htmlFor="entry-finished">{status === 'dropped' ? 'Porzucono' : 'Ukończono'}</Label>
                    <Input
                      id="entry-finished"
                      type="date"
                      value={finishedOn}
                      onChange={(e) => setFinishedOn(e.target.value)}
                    />
                  </div>
                )}
              </div>

              <div className="space-y-2">
                <Label>Listy</Label>
                <div className="flex flex-wrap gap-1.5">
                  {lists.map((list) => {
                    const active = selectedLists.includes(list.id)
                    return (
                      <button
                        key={list.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSelectedLists((current) => toggle(current, list.id))}
                        className={`cursor-pointer rounded-md border px-2 py-1 text-xs font-medium transition-colors ${
                          active
                            ? 'border-[#6B4423] bg-[#6B4423] text-[#FAF6F0]'
                            : 'border-[#D5C5B2] bg-[#F3ECE1] text-[#4A3525] hover:bg-[#E8DEC8]'
                        }`}
                      >
                        {list.name}
                      </button>
                    )
                  })}
                  {lists.length === 0 && <span className="text-xs text-[#7D6149]">Brak list. Utwórz pierwszą:</span>}
                </div>
                <div className="flex gap-1.5">
                  <Input
                    value={newList}
                    maxLength={50}
                    onChange={(e) => setNewList(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        void addList()
                      }
                    }}
                    placeholder="Nowa lista..."
                    aria-label="Nazwa nowej listy"
                    className="h-8"
                  />
                  <Button type="button" variant="outline" size="icon" onClick={() => void addList()} title="Dodaj listę" aria-label="Dodaj listę">
                    <Plus />
                  </Button>
                </div>
              </div>

              <div className="space-y-2">
                <Label>Tagi</Label>
                <div className="flex flex-wrap gap-1.5">
                  {tags.map((tag) => {
                    const active = selectedTags.includes(tag.id)
                    return (
                      <button
                        key={tag.id}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSelectedTags((current) => toggle(current, tag.id))}
                        className={`cursor-pointer rounded-md border px-2 py-1 text-xs font-medium transition-colors ${
                          active
                            ? 'border-[#6B4423] bg-[#6B4423] text-[#FAF6F0]'
                            : 'border-[#D5C5B2] bg-[#F3ECE1] text-[#4A3525] hover:bg-[#E8DEC8]'
                        }`}
                      >
                        #{tag.name}
                      </button>
                    )
                  })}
                  {tags.length === 0 && <span className="text-xs text-[#7D6149]">Brak tagów. Utwórz pierwszy:</span>}
                </div>
                <div className="flex gap-1.5">
                  <Input
                    value={newTag}
                    maxLength={50}
                    onChange={(e) => setNewTag(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault()
                        void addTag()
                      }
                    }}
                    placeholder="Nowy tag..."
                    aria-label="Nazwa nowego tagu"
                    className="h-8"
                  />
                  <Button type="button" variant="outline" size="icon" onClick={() => void addTag()} title="Dodaj tag" aria-label="Dodaj tag">
                    <Plus />
                  </Button>
                </div>
              </div>

              {canReview(status) && (
                <div className="space-y-1.5">
                  <Label htmlFor="entry-review">Recenzja</Label>
                  <Textarea
                    id="entry-review"
                    value={review}
                    onChange={(e) => setReview(e.target.value)}
                    rows={3}
                  />
                  <p className="text-[11px] text-[#7D6149]">
                    Recenzję widzą inni zalogowani użytkownicy: na stronie dzieła i w Twoim profilu.
                  </p>
                </div>
              )}
            </CardContent>

            <CardFooter className="flex-wrap gap-2">
              {entry &&
                (confirmRemove ? (
                  <>
                    <Button type="button" variant="destructive" disabled={isSubmitting} onClick={() => void handleRemove()}>
                      Na pewno usunąć?
                    </Button>
                    <Button type="button" variant="ghost" onClick={() => setConfirmRemove(false)}>
                      Nie
                    </Button>
                  </>
                ) : (
                  <Button type="button" variant="ghost" onClick={() => setConfirmRemove(true)}>
                    Usuń z biblioteki
                  </Button>
                ))}
              <div className="ml-auto flex gap-2">
                <Button type="button" variant="ghost" onClick={onClose}>
                  Anuluj
                </Button>
                <Button type="submit" disabled={isSubmitting}>
                  {isSubmitting ? 'Zapisywanie...' : 'Zapisz'}
                </Button>
              </div>
            </CardFooter>
          </form>
        </Card>
      </DialogContent>
    </Dialog>
  )
}
