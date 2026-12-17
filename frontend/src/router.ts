import { useMemo, useSyncExternalStore } from 'react'
import type { LibraryStatus } from '@/api/library'
import type { MediaType } from '@/api/works'

// A small router on top of the History API: every screen has its own address, so refresh,
// Back and Forward work. Paths are Polish, values in them have no diacritics.

export type Route =
  | { name: 'home' }
  | { name: 'work'; id: number }
  | { name: 'library'; status: LibraryStatus | null }
  | { name: 'browse'; mediaTypes: MediaType[] }
  | { name: 'profile'; username: string; library: boolean }
  | { name: 'franchise'; id: number }
  | { name: 'universe'; query: string }
  | { name: 'community' }
  | { name: 'friends' }
  | { name: 'inbox' }
  | { name: 'sources' }
  | { name: 'reset'; uid: string; token: string }
  | { name: 'notFound' }

const STATUS_SLUGS: Record<LibraryStatus, string> = {
  planned: 'planowane',
  in_progress: 'w-trakcie',
  completed: 'ukonczone',
  dropped: 'porzucone',
}

const TYPE_SLUGS: Record<MediaType, string> = {
  book: 'ksiazka',
  movie: 'film',
  series: 'serial',
  music: 'muzyka',
  game: 'gra',
  comic: 'komiks',
}

const fromSlug = <T extends string>(slugs: Record<T, string>, slug: string): T | null =>
  (Object.keys(slugs) as T[]).find((value) => slugs[value] === slug) ?? null

const toId = (text: string | undefined): number | null =>
  text !== undefined && /^\d+$/.test(text) ? Number(text) : null

export const parseRoute = (pathname: string, search: string): Route => {
  const params = new URLSearchParams(search)
  const parts = pathname
    .split('/')
    .filter(Boolean)
    .map((part) => {
      try {
        return decodeURIComponent(part)
      } catch {
        return part
      }
    })
  const [first, second, third] = parts

  switch (parts.length === 0 ? '' : first) {
    case '':
      return { name: 'home' }
    case 'dzielo': {
      const id = toId(second)
      return id !== null && parts.length === 2 ? { name: 'work', id } : { name: 'notFound' }
    }
    case 'biblioteka': {
      if (parts.length === 1) return { name: 'library', status: null }
      const status = fromSlug(STATUS_SLUGS, second)
      return status && parts.length === 2 ? { name: 'library', status } : { name: 'notFound' }
    }
    case 'przegladaj': {
      if (parts.length !== 1) return { name: 'notFound' }
      const mediaTypes = (params.get('typ') ?? '')
        .split(',')
        .map((slug) => fromSlug(TYPE_SLUGS, slug))
        .filter((type): type is MediaType => type !== null)
      return { name: 'browse', mediaTypes }
    }
    case 'profil':
      if (parts.length === 2) return { name: 'profile', username: second, library: false }
      if (parts.length === 3 && third === 'biblioteka') return { name: 'profile', username: second, library: true }
      return { name: 'notFound' }
    case 'uniwersum': {
      if (parts.length === 2) {
        const id = toId(second)
        return id !== null ? { name: 'franchise', id } : { name: 'notFound' }
      }
      const query = params.get('nazwa')?.trim()
      return parts.length === 1 && query ? { name: 'universe', query } : { name: 'notFound' }
    }
    case 'reset-hasla':
      // The link from the password reset email: FRONTEND_URL/reset-hasla?uid=...&token=...
      return parts.length === 1
        ? { name: 'reset', uid: params.get('uid') ?? '', token: params.get('token') ?? '' }
        : { name: 'notFound' }
  }

  if (parts.length === 1) {
    if (first === 'spolecznosc') return { name: 'community' }
    if (first === 'znajomi') return { name: 'friends' }
    if (first === 'skrzynka') return { name: 'inbox' }
    if (first === 'zrodla-danych') return { name: 'sources' }
  }
  return { name: 'notFound' }
}

export const paths = {
  home: () => '/',
  work: (id: number) => `/dzielo/${id}`,
  library: (status: LibraryStatus | null = null) => (status ? `/biblioteka/${STATUS_SLUGS[status]}` : '/biblioteka'),
  browse: (mediaTypes: MediaType[] = []) =>
    mediaTypes.length > 0 ? `/przegladaj?typ=${mediaTypes.map((type) => TYPE_SLUGS[type]).join(',')}` : '/przegladaj',
  profile: (username: string) => `/profil/${encodeURIComponent(username)}`,
  profileLibrary: (username: string) => `/profil/${encodeURIComponent(username)}/biblioteka`,
  franchise: (id: number) => `/uniwersum/${id}`,
  universe: (query: string) => `/uniwersum?${new URLSearchParams({ nazwa: query })}`,
  community: () => '/spolecznosc',
  friends: () => '/znajomi',
  inbox: () => '/skrzynka',
  sources: () => '/zrodla-danych',
}

// Each history entry remembers its place in this tab's history (`index`, so "back" knows
// whether there is a page of ours to go back to) and a `key` that is new for every visit.
interface EntryState {
  index: number
  key: string
}

const newKey = () => Math.random().toString(36).slice(2, 10)

const readState = (): EntryState => {
  const state = window.history.state as Partial<EntryState> | null
  return { index: state?.index ?? 0, key: state?.key ?? 'start' }
}

// The first entry (opened from outside, or refreshed) has no state of ours yet.
if (typeof window !== 'undefined' && !(window.history.state as Partial<EntryState> | null)?.key) {
  window.history.replaceState({ ...readState(), key: newKey() }, '')
}

const listeners = new Set<() => void>()
const notify = () => listeners.forEach((listener) => listener())

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  window.addEventListener('popstate', listener)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('popstate', listener)
  }
}

const getSnapshot = () => `${window.location.pathname}${window.location.search}#${readState().key}`

// Opens an address. `replace` changes the current entry (a filter, a redirect) and keeps its key,
// so the page on it is not mounted anew.
export const navigate = (path: string, { replace = false } = {}) => {
  const current = readState()
  if (replace) {
    window.history.replaceState(current, '', path)
  } else {
    window.history.pushState({ index: current.index + 1, key: newKey() }, '', path)
  }
  notify()
}

// The "Wróć" buttons: back in history if the previous entry is ours, otherwise to `fallback`.
export const goBack = (fallback: string = paths.home()) => {
  if (readState().index > 0) window.history.back()
  else navigate(fallback, { replace: true })
}

export const useRoute = () => {
  const snapshot = useSyncExternalStore(subscribe, getSnapshot)
  return useMemo(() => {
    const hashAt = snapshot.lastIndexOf('#')
    const url = new URL(snapshot.slice(0, hashAt), window.location.origin)
    return { route: parseRoute(url.pathname, url.search), visit: snapshot.slice(hashAt + 1) }
  }, [snapshot])
}
