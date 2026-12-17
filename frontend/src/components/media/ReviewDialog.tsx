import { useState, type SubmitEvent } from 'react'
import { Star } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/textarea'
import { libraryApi, type LibraryEntry, type LibraryStatus } from '@/api/library'
import { FINAL_STATUSES, STATUS_LABELS, canReview, progressForNew, selectClass } from '@/components/library/constants'
import { describeApiError } from '@/utils/apiError'

interface ReviewDialogProps {
  workId: number
  workTitle: string
  // null when the work is not in the library yet: saving adds it with the chosen status.
  entry: LibraryEntry | null
  onSaved: (entry: LibraryEntry) => void
  onClose: () => void
}

// Only the rating and the text. Everything else about the entry is in the full editor.
export const ReviewDialog = ({ workId, workTitle, entry, onSaved, onClose }: ReviewDialogProps) => {
  const [rating, setRating] = useState<number | null>(entry?.rating ?? null)
  const [review, setReview] = useState(entry?.review ?? '')
  const [status, setStatus] = useState<LibraryStatus>('completed')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const save = async (text: string) => {
    setError(null)
    setIsSubmitting(true)
    try {
      // A review needs a finished or abandoned work: the chosen status comes with it.
      const statusChange =
        entry && !canReview(entry.status)
          ? { status, progress: status === 'completed' ? 100 : entry.progress }
          : {}
      const saved = entry
        ? await libraryApi.updateEntry(entry.id, { ...statusChange, rating, review: text })
        : await libraryApi.addEntry({ work: workId, status, progress: progressForNew(status), rating, review: text })
      onSaved(saved)
      onClose()
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleSubmit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    void save(review.trim())
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-md">
        <DialogTitle className="sr-only">Recenzja: {workTitle}</DialogTitle>
        <Card className="border-[#D5C5B2] bg-[#FAF6F0] text-[#3B2A1E]">
          <form onSubmit={handleSubmit} className="flex flex-col gap-(--card-spacing)">
            <CardHeader>
              <CardTitle>{entry?.review ? 'Edytuj recenzję' : 'Dodaj recenzję'}</CardTitle>
              <CardDescription>{workTitle}</CardDescription>
            </CardHeader>

            <CardContent className="space-y-4">
              {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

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
                        className={`h-7 w-7 ${(rating ?? 0) >= value ? 'fill-[#8C5A3C] text-[#8C5A3C]' : 'text-[#D5C5B2]'}`}
                      />
                    </button>
                  )
                })}
              </div>

              <Textarea
                autoFocus
                value={review}
                maxLength={5000}
                onChange={(e) => setReview(e.target.value)}
                rows={5}
                placeholder="Co myślisz o tym dziele?"
                aria-label="Treść recenzji"
              />

              {(!entry || !canReview(entry.status)) && (
                <label className="flex items-center gap-2 text-xs text-[#7D6149]">
                  {entry ? 'Recenzja dotyczy dzieła ukończonego albo porzuconego. Oznacz jako' : 'Dodaj do biblioteki jako'}
                  <select
                    value={status}
                    onChange={(e) => setStatus(e.target.value as LibraryStatus)}
                    className={selectClass}
                  >
                    {FINAL_STATUSES.map((value) => (
                      <option key={value} value={value}>
                        {STATUS_LABELS[value]}
                      </option>
                    ))}
                  </select>
                </label>
              )}

              <p className="text-[11px] text-[#7D6149]">Recenzję widzą inni zalogowani użytkownicy.</p>
            </CardContent>

            <CardFooter className="flex-wrap gap-2">
              {entry?.review && (
                <Button type="button" variant="ghost" disabled={isSubmitting} onClick={() => void save('')}>
                  Usuń recenzję
                </Button>
              )}
              <div className="ml-auto flex gap-2">
                <Button type="button" variant="ghost" onClick={onClose}>
                  Anuluj
                </Button>
                <Button type="submit" disabled={isSubmitting || !review.trim()}>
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
