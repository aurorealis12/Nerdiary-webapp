import { useState, type SubmitEvent } from 'react'
import { Eye, EyeOff, Plus, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import type { LibraryEntry, LibraryStatus, UserList } from '@/api/library'
import { describeApiError } from '@/utils/apiError'
import { libraryApi } from '@/api/library'
import { STATUS_LABELS, STATUS_ORDER, SUGGESTED_LISTS } from './constants'

export type Section =
  | { kind: 'all' }
  | { kind: 'status'; status: LibraryStatus }
  | { kind: 'list'; id: number }

const isSameSection = (a: Section, b: Section): boolean =>
  a.kind === b.kind &&
  (a.kind === 'all' ||
    (a.kind === 'status' && b.kind === 'status' && a.status === b.status) ||
    (a.kind === 'list' && b.kind === 'list' && a.id === b.id))

interface ListsPanelProps {
  entries: LibraryEntry[]
  lists: UserList[]
  selected: Section
  onSelect: (section: Section) => void
  onListsChange: (lists: UserList[]) => void
  onListRemoved: (id: number) => void
}

interface RowProps {
  label: string
  count: number
  active: boolean
  onClick: () => void
}

const Row = ({ label, count, active, onClick }: RowProps) => (
  <button
    type="button"
    onClick={onClick}
    className={`flex w-full cursor-pointer items-center justify-between rounded-md px-2.5 py-1.5 text-left text-sm transition-colors ${
      active ? 'bg-[#6B4423] font-semibold text-[#FAF6F0]' : 'text-[#3B2A1E] hover:bg-[#E8DEC8]'
    }`}
  >
    <span className="truncate">{label}</span>
    <span className={`ml-2 text-xs ${active ? 'text-[#E2D6C5]' : 'text-[#7D6149]'}`}>{count}</span>
  </button>
)

export const ListsPanel = ({
  entries,
  lists,
  selected,
  onSelect,
  onListsChange,
  onListRemoved,
}: ListsPanelProps) => {
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isBusy, setIsBusy] = useState(false)
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null)

  const countStatus = (status: LibraryStatus) => entries.filter((e) => e.status === status).length
  const countList = (id: number) => entries.filter((e) => e.lists.includes(id)).length

  const create = async (listName: string) => {
    const trimmed = listName.trim()
    if (!trimmed) return
    setError(null)
    setIsBusy(true)
    try {
      // New lists are visible to other users until the owner hides them.
      const created = await libraryApi.createList(trimmed, true)
      onListsChange([...lists, created].sort((a, b) => a.name.localeCompare(b.name, 'pl')))
      setName('')
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsBusy(false)
    }
  }

  const handleSubmit = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    void create(name)
  }

  const toggleVisibility = async (list: UserList) => {
    setError(null)
    try {
      const updated = await libraryApi.updateList(list.id, { is_public: !list.is_public })
      onListsChange(lists.map((item) => (item.id === list.id ? updated : item)))
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  const remove = async (list: UserList) => {
    setError(null)
    try {
      await libraryApi.deleteList(list.id)
      setConfirmDeleteId(null)
      onListsChange(lists.filter((item) => item.id !== list.id))
      onListRemoved(list.id)
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  return (
    <aside className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-4 shadow-xs">
      <h2 className="mb-2 text-sm font-bold tracking-wide text-[#3B2A1E] uppercase">Sekcje / kolekcje</h2>

      <div className="space-y-0.5">
        <Row
          label="Wszystko"
          count={entries.length}
          active={isSameSection(selected, { kind: 'all' })}
          onClick={() => onSelect({ kind: 'all' })}
        />
        {STATUS_ORDER.map((status) => (
          <Row
            key={status}
            label={STATUS_LABELS[status]}
            count={countStatus(status)}
            active={isSameSection(selected, { kind: 'status', status })}
            onClick={() => onSelect({ kind: 'status', status })}
          />
        ))}
      </div>

      <h3 className="mt-5 mb-1.5 text-xs font-semibold tracking-wide text-[#7D6149] uppercase">Moje listy</h3>

      {lists.length === 0 ? (
        <div className="space-y-2">
          <p className="text-xs text-[#7D6149]">
            Nie masz jeszcze własnych list. Zacznij od jednej z propozycji albo wpisz własną nazwę.
          </p>
          <div className="flex flex-wrap gap-1.5">
            {SUGGESTED_LISTS.map((suggestion) => (
              <button
                key={suggestion}
                type="button"
                disabled={isBusy}
                onClick={() => void create(suggestion)}
                className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-dashed border-[#B8A48C] bg-[#FAF6F0] px-2 py-1 text-xs font-medium text-[#5C4534] hover:bg-[#E8DEC8] disabled:opacity-50"
              >
                <Plus className="h-3 w-3" />
                {suggestion}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <ul className="space-y-0.5">
          {lists.map((list) => {
            const section: Section = { kind: 'list', id: list.id }
            const active = isSameSection(selected, section)
            return (
              <li key={list.id} className="flex items-center gap-0.5">
                <div className="min-w-0 flex-1">
                  <Row
                    label={list.name}
                    count={countList(list.id)}
                    active={active}
                    onClick={() => onSelect(section)}
                  />
                </div>
                {confirmDeleteId === list.id ? (
                  <>
                    <Button
                      variant="destructive"
                      size="xs"
                      onClick={() => void remove(list)}
                      title="Wpisy zostaną w bibliotece"
                    >
                      Usuń
                    </Button>
                    <Button variant="ghost" size="xs" onClick={() => setConfirmDeleteId(null)}>
                      Nie
                    </Button>
                  </>
                ) : (
                  <>
                    <Button
                      variant="ghost"
                      size="icon-xs"
                      onClick={() => void toggleVisibility(list)}
                      aria-pressed={!list.is_public}
                      aria-label={`Ukryj listę ${list.name} przed innymi`}
                      title={
                        list.is_public
                          ? 'Widoczna dla innych. Kliknij, aby ukryć'
                          : 'Ukryta przed innymi. Kliknij, aby pokazać'
                      }
                      className="text-[#6B4423] hover:bg-[#E8DEC8]"
                    >
                      {list.is_public ? <Eye /> : <EyeOff />}
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon-xs"
                      onClick={() => setConfirmDeleteId(list.id)}
                      title="Usuń listę (wpisy zostaną w bibliotece)"
                      aria-label="Usuń listę (wpisy zostaną w bibliotece)"
                      className="text-[#6B4423] hover:bg-[#E8DEC8]"
                    >
                      <Trash2 />
                    </Button>
                  </>
                )}
              </li>
            )
          })}
        </ul>
      )}

      <form onSubmit={handleSubmit} className="mt-3 flex gap-1.5">
        <Input
          value={name}
          maxLength={50}
          onChange={(e) => setName(e.target.value)}
          placeholder="Nowa lista..."
          aria-label="Nazwa nowej listy"
          className="h-8 border-[#D5C5B2] bg-[#FAF6F0] text-sm"
        />
        <Button type="submit" size="icon" disabled={isBusy || !name.trim()} title="Dodaj listę" aria-label="Dodaj listę">
          <Plus />
        </Button>
      </form>

      {error && <p className="mt-2 text-xs text-destructive">{error}</p>}

      <p className="mt-3 text-[11px] leading-snug text-[#7D6149]">
        Listy są domyślnie widoczne dla innych użytkowników. Kliknij oko, aby ukryć wybraną listę.
      </p>
    </aside>
  )
}
