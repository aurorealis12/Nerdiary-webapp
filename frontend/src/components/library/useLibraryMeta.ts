import { useEffect, useState } from 'react'
import { libraryApi, type Tag, type UserList } from '@/api/library'
import { describeApiError } from '@/utils/apiError'

// The user's lists and tags, loaded once when `enabled` is true.
export const useLibraryMeta = (enabled = true) => {
  const [lists, setLists] = useState<UserList[]>([])
  const [tags, setTags] = useState<Tag[]>([])
  const [isLoading, setIsLoading] = useState(enabled)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!enabled) return undefined
    let cancelled = false
    setIsLoading(true)
    Promise.all([libraryApi.getLists(), libraryApi.getTags()])
      .then(([loadedLists, loadedTags]) => {
        if (cancelled) return
        setLists(loadedLists)
        setTags(loadedTags)
        setError(null)
      })
      .catch((err) => {
        if (!cancelled) setError(describeApiError(err))
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [enabled])

  return { lists, setLists, tags, setTags, isLoading, error }
}
