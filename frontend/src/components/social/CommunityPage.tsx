import { useEffect, useState } from 'react'
import { Search, Users } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { usersApi, type UserCard } from '@/api/users'
import type { Relation } from '@/api/social'
import { UserAvatar } from '@/components/profile/UserAvatar'
import { describeApiError } from '@/utils/apiError'
import { FriendButton } from './FriendButton'
import { MouseLoader } from '@/components/layout/MouseLoader'

interface CommunityPageProps {
  onOpenProfile: (username: string) => void
}

/** "Społeczność": find people by username and invite them. */
export const CommunityPage = ({ onOpenProfile }: CommunityPageProps) => {
  const [search, setSearch] = useState('')
  const [users, setUsers] = useState<UserCard[]>([])
  const [total, setTotal] = useState(0)
  const [nextPage, setNextPage] = useState<number | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = async (page: number, needle: string) => {
    setIsLoading(true)
    try {
      const data = await usersApi.search(needle, page)
      setUsers((current) => (page === 1 ? data.results : [...current, ...data.results]))
      setTotal(data.count)
      setNextPage(data.next ? page + 1 : null)
      setError(null)
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    const needle = search.trim()
    const timer = window.setTimeout(() => void load(1, needle), needle ? 300 : 0)
    return () => window.clearTimeout(timer)
  }, [search])

  const setRelation = (id: number, relation: Relation) =>
    setUsers((current) => current.map((user) => (user.id === id ? { ...user, relation } : user)))

  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight text-[#3B2A1E]">Społeczność</h1>
        <p className="text-sm text-[#7D6149]">Znajdź ludzi po nazwie użytkownika i zaproś ich do znajomych.</p>
      </div>

      <div className="relative max-w-md">
        <Search className="pointer-events-none absolute top-1/2 left-2.5 h-4 w-4 -translate-y-1/2 text-[#7D6149]" />
        <Input
          autoFocus
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Szukaj użytkowników"
          aria-label="Szukaj użytkowników"
          className="pl-8"
        />
      </div>

      {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

      {isLoading && users.length === 0 ? (
        <p className="p-6 text-center text-sm text-[#7D6149]">Szukanie...</p>
      ) : users.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-[#D5C5B2] bg-[#F3ECE1] p-8 text-center">
          <Users className="h-8 w-8 text-[#B59C80]" />
          <p className="font-semibold text-[#3B2A1E]">Nikogo nie znaleziono</p>
          <p className="text-sm text-[#7D6149]">Sprawdź pisownię albo wpisz krótszy fragment nazwy.</p>
        </div>
      ) : (
        <>
          <p className="text-xs text-[#7D6149]">Użytkowników: {total}</p>
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {users.map((user) => (
              <li
                key={user.id}
                className="flex flex-col items-center gap-3 rounded-xl border border-[#D5C5B2] bg-[#FAF6F0] p-4 text-center"
              >
                <button
                  type="button"
                  onClick={() => onOpenProfile(user.username)}
                  className="flex cursor-pointer flex-col items-center gap-2"
                >
                  <UserAvatar username={user.username} avatar={user.avatar} className="h-16 w-16 text-2xl" />
                  <span className="font-bold break-all text-[#3B2A1E] hover:underline">{user.username}</span>
                </button>
                {user.relation === 'self' ? (
                  <span className="text-xs text-[#7D6149]">To Ty</span>
                ) : (
                  <FriendButton
                    username={user.username}
                    relation={user.relation}
                    onChange={(relation) => setRelation(user.id, relation)}
                  />
                )}
              </li>
            ))}
          </ul>
          {nextPage && (
            <Button
              variant="outline"
              disabled={isLoading}
              onClick={() => void load(nextPage, search.trim())}
              className="mx-auto border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
            >
              {isLoading ? <MouseLoader inline size={16} /> : 'Pokaż więcej'}
            </Button>
          )}
        </>
      )}
    </div>
  )
}
