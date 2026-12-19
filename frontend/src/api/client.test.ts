import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, describeApiError } from '../utils/apiError'
import { apiClient } from './client'

const jsonResponse = (status: number, body?: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

const fetchMock = vi.fn<typeof fetch>()

const lastRequest = () => {
  const [url, init] = fetchMock.mock.calls.at(-1)!
  return { url: String(url), init: init!, headers: init!.headers as Record<string, string> }
}

const failWith = (status: number, body?: unknown) => {
  fetchMock.mockResolvedValueOnce(jsonResponse(status, body))
  return apiClient('/x/').then(
    () => {
      throw new Error('expected an ApiError')
    },
    (error: unknown) => error as ApiError,
  )
}

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
  document.cookie = 'csrftoken=abc123; path=/'
})

afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
  document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/'
})

describe('apiClient', () => {
  it('sends a GET to the API with cookies and no CSRF token', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, { id: 1 }))
    await expect(apiClient('/works/1/')).resolves.toEqual({ id: 1 })
    const { url, init, headers } = lastRequest()
    expect(url).toMatch(/\/works\/1\/$/)
    expect(init.credentials).toBe('include')
    expect(headers['Content-Type']).toBe('application/json')
    expect(headers['X-CSRFToken']).toBeUndefined()
  })

  it('adds the CSRF token from the cookie to unsafe methods', async () => {
    for (const method of ['POST', 'patch', 'DELETE']) {
      fetchMock.mockResolvedValueOnce(jsonResponse(200, {}))
      await apiClient('/tags/', { method, body: '{}' })
      expect(lastRequest().headers['X-CSRFToken']).toBe('abc123')
    }
  })

  it('leaves the Content-Type to the browser for FormData', async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(200, {}))
    await apiClient('/auth/avatar/', { method: 'POST', body: new FormData() })
    expect(lastRequest().headers['Content-Type']).toBeUndefined()
  })

  it('returns an empty object for 204 No Content', async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }))
    await expect(apiClient('/tags/1/', { method: 'DELETE' })).resolves.toEqual({})
  })

  it('keeps the field errors of a 400', async () => {
    const error = await failWith(400, { name: ['Masz już tag o tej nazwie.'] })
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(400)
    expect(error.fieldErrors).toEqual({ name: ['Masz już tag o tej nazwie.'] })
    expect(describeApiError(error)).toBe('Masz już tag o tej nazwie.')
  })

  it('uses the server message when there is one', async () => {
    expect((await failWith(404, { detail: 'Nie znaleziono.' })).message).toBe('Nie znaleziono.')
    expect((await failWith(403, { detail: 'Brak dostępu.' })).message).toBe('Brak dostępu.')
  })

  it('has a Polish message when the body is not JSON or has no detail', async () => {
    fetchMock.mockResolvedValueOnce(new Response('<html>', { status: 500 }))
    const error = (await apiClient('/x/').catch((e: unknown) => e)) as ApiError
    expect(error.status).toBe(500)
    expect(error.message).toBe('Wystąpił błąd serwera (500).')
    expect((await failWith(404)).message).toBe('Nie znaleziono żądanego zasobu.')
    expect((await failWith(429, { detail: 'Request was throttled.' })).message).toBe(
      'Zbyt wiele prób. Odczekaj chwilę przed kolejną próbą.',
    )
  })
})

describe('describeApiError', () => {
  it('describes a network error, which is not an ApiError', () => {
    expect(describeApiError(new TypeError('Failed to fetch'))).toBe('Błąd połączenia z serwerem.')
  })

  it('finds the message of any field', () => {
    const error = new ApiError(400, 'Sprawdź poprawność wpisanych danych.', { recipient: ['Tylko znajomi.'] })
    expect(describeApiError(error)).toBe('Tylko znajomi.')
  })
})
