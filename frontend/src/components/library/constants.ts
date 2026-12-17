import type { LibraryStatus, Ownership } from '@/api/library'
import type { MediaType } from '@/api/works'

export const STATUS_LABELS: Record<LibraryStatus, string> = {
  in_progress: 'Aktualne',
  planned: 'Następne',
  completed: 'Skończone',
  dropped: 'Porzucone',
}

// What a work can be when it is added by rating or reviewing it. "Next" is left out: a rating
// means that the person has already been through (some of) it.
export const NEW_ENTRY_STATUSES: LibraryStatus[] = ['completed', 'in_progress', 'dropped']

// A rating, a review and the end date belong to a finished or abandoned work only (the server checks it too).
export const FINAL_STATUSES: LibraryStatus[] = ['completed', 'dropped']
export const canReview = (status: LibraryStatus): boolean => FINAL_STATUSES.includes(status)

export const progressForNew = (status: LibraryStatus): number => (status === 'completed' ? 100 : 0)

// The order of the sections in the lists panel.
export const STATUS_ORDER: LibraryStatus[] = ['in_progress', 'planned', 'completed', 'dropped']

export const OWNERSHIP_LABELS: Record<Exclude<Ownership, ''>, string> = {
  owned: 'Posiadam',
  borrowed: 'Pożyczone',
  wishlist: 'Chcę mieć',
  subscription: 'Subskrypcja',
}

export const OWNERSHIP_ORDER = Object.keys(OWNERSHIP_LABELS) as Exclude<Ownership, ''>[]

export const MEDIA_TYPE_ORDER: MediaType[] = ['book', 'movie', 'series', 'music', 'game', 'comic']

// Offered when the user has no lists yet. One click creates the list.
export const SUGGESTED_LISTS = ['Ulubione', 'Do polecenia', 'Klasyki', 'Na wakacje']

export const selectClass =
  'h-8 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] px-2 text-xs font-medium text-[#3B2A1E] outline-none focus-visible:ring-2 focus-visible:ring-[#6B4423]/40'
