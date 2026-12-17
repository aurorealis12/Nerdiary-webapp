import { act, createElement } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { goBack, navigate, parseRoute, paths, useRoute, type Route } from './router'

const parse = (address: string) => {
  const url = new URL(address, 'http://localhost')
  return parseRoute(url.pathname, url.search)
}

describe('parseRoute', () => {
  it.each<[string, Route]>([
    ['/', { name: 'home' }],
    ['/dzielo/12', { name: 'work', id: 12 }],
    ['/dzielo/12/', { name: 'work', id: 12 }],
    ['/biblioteka', { name: 'library', status: null }],
    ['/biblioteka/w-trakcie', { name: 'library', status: 'in_progress' }],
    ['/przegladaj', { name: 'browse', mediaTypes: [] }],
    ['/przegladaj?typ=gra,ksiazka', { name: 'browse', mediaTypes: ['game', 'book'] }],
    ['/przegladaj?typ=gra,cos', { name: 'browse', mediaTypes: ['game'] }],
    ['/profil/ania', { name: 'profile', username: 'ania', library: false }],
    ['/profil/ania/biblioteka', { name: 'profile', username: 'ania', library: true }],
    ['/profil/J%C3%B3zef', { name: 'profile', username: 'Józef', library: false }],
    ['/uniwersum/3', { name: 'franchise', id: 3 }],
    ['/uniwersum?nazwa=Wied%C5%BAmin', { name: 'universe', query: 'Wiedźmin' }],
    ['/spolecznosc', { name: 'community' }],
    ['/znajomi', { name: 'friends' }],
    ['/skrzynka', { name: 'inbox' }],
    ['/zrodla-danych', { name: 'sources' }],
    ['/reset-hasla?uid=MQ&token=abc-123', { name: 'reset', uid: 'MQ', token: 'abc-123' }],
  ])('%s', (address, route) => {
    expect(parse(address)).toEqual(route)
  })

  it.each([
    '/nie-ma',
    '/dzielo',
    '/dzielo/abc',
    '/dzielo/-1',
    '/dzielo/12/extra',
    '/biblioteka/cos',
    '/przegladaj/gry',
    '/profil',
    '/profil/ania/listy',
    '/uniwersum',
    '/uniwersum?nazwa=%20',
    '/uniwersum/x',
    '/znajomi/ania',
  ])('%s is not found', (address) => {
    expect(parse(address)).toEqual({ name: 'notFound' })
  })

  it('does not break on a badly encoded address', () => {
    expect(parse('/profil/%E0%A4%A')).toEqual({ name: 'profile', username: '%E0%A4%A', library: false })
  })
})

describe('paths', () => {
  it.each<[string, Route]>([
    [paths.home(), { name: 'home' }],
    [paths.work(7), { name: 'work', id: 7 }],
    [paths.library(), { name: 'library', status: null }],
    [paths.library('dropped'), { name: 'library', status: 'dropped' }],
    [paths.browse(['movie', 'series']), { name: 'browse', mediaTypes: ['movie', 'series'] }],
    [paths.profile('ala ma/kota'), { name: 'profile', username: 'ala ma/kota', library: false }],
    [paths.profileLibrary('ania'), { name: 'profile', username: 'ania', library: true }],
    [paths.franchise(5), { name: 'franchise', id: 5 }],
    [paths.universe('Gwiezdne wojny & co'), { name: 'universe', query: 'Gwiezdne wojny & co' }],
    [paths.community(), { name: 'community' }],
    [paths.friends(), { name: 'friends' }],
    [paths.inbox(), { name: 'inbox' }],
    [paths.sources(), { name: 'sources' }],
  ])('%s leads back to its route', (path, route) => {
    expect(parse(path)).toEqual(route)
  })

  it('writes every library status as a Polish slug', () => {
    expect(paths.library('planned')).toBe('/biblioteka/planowane')
    expect(paths.library('completed')).toBe('/biblioteka/ukonczone')
  })
})

describe('navigation', () => {
  let container: HTMLDivElement
  let root: ReturnType<typeof createRoot>
  let seen: { route: Route; visit: string }[]

  const Probe = () => {
    seen.push(useRoute())
    return null
  }

  const current = () => seen.at(-1)!

  beforeEach(() => {
    window.history.replaceState(null, '', '/')
    seen = []
    container = document.createElement('div')
    root = createRoot(container)
    // React warns about act() outside a test environment unless this is set.
    ;(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true
    act(() => root.render(createElement(Probe)))
  })

  afterEach(() => {
    act(() => root.unmount())
    vi.restoreAllMocks()
  })

  it('shows the new route after navigate()', () => {
    act(() => navigate(paths.work(4)))
    expect(window.location.pathname).toBe('/dzielo/4')
    expect(current().route).toEqual({ name: 'work', id: 4 })
  })

  it('gives each visit a new key, but keeps it when replacing', () => {
    act(() => navigate(paths.browse()))
    const visit = current().visit
    act(() => navigate(paths.browse(['game']), { replace: true }))
    expect(current().route).toEqual({ name: 'browse', mediaTypes: ['game'] })
    expect(current().visit).toBe(visit)
    act(() => navigate(paths.browse()))
    expect(current().visit).not.toBe(visit)
  })

  it('counts its own history entries', () => {
    const start = (window.history.state as { index?: number } | null)?.index ?? 0
    act(() => navigate(paths.inbox()))
    act(() => navigate(paths.friends()))
    expect(window.history.state.index).toBe(start + 2)
    act(() => navigate(paths.community(), { replace: true }))
    expect(window.history.state.index).toBe(start + 2)
  })

  it('goes back in history when the previous entry is ours', () => {
    act(() => navigate(paths.inbox()))
    const back = vi.spyOn(window.history, 'back').mockImplementation(() => {})
    goBack()
    expect(back).toHaveBeenCalledOnce()
  })

  it('goes to the fallback when the app was opened on this page', () => {
    window.history.replaceState({ index: 0, key: 'first' }, '', paths.work(9))
    const back = vi.spyOn(window.history, 'back')
    act(() => goBack(paths.library()))
    expect(back).not.toHaveBeenCalled()
    expect(window.location.pathname).toBe('/biblioteka')
    expect(current().route).toEqual({ name: 'library', status: null })
  })

  it('follows Back and Forward of the browser', () => {
    act(() => navigate(paths.sources()))
    act(() => {
      window.history.replaceState(window.history.state, '', paths.friends())
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(current().route).toEqual({ name: 'friends' })
  })
})
