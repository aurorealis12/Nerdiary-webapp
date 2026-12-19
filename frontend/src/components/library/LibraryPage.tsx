import { useEffect, useMemo, useState } from 'react'
import { LayoutGrid, List as ListIcon, Plus, Search, Tags } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { libraryApi, type LibraryEntry, type LibraryStatus, type Ownership } from '@/api/library'
import type { MediaType, Work } from '@/api/works'
import { LazyWorkFormDialog as WorkFormDialog } from '@/components/works/LazyWorkFormDialog'
import { describeApiError } from '@/utils/apiError'
import { plainText } from '@/utils/text'
import { EntryCard } from './EntryCard'
import { EntryEditorDialog } from './EntryEditorDialog'
import { ListsPanel, type Section } from './ListsPanel'
import { TagManagerDialog } from './TagManagerDialog'
import { SendToFriendsDialog } from '@/components/social/SendToFriendsDialog'
import {
  MEDIA_TYPE_ORDER,
  OWNERSHIP_LABELS,
  OWNERSHIP_ORDER,
  STATUS_LABELS,
  STATUS_ORDER,
  selectClass,
} from './constants'
import { useLibraryMeta } from './useLibraryMeta'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { MediaTypeChips } from '@/components/media/MediaTypeChips'

type SortKey = 'added' | 'title' | 'rating'

const VIEW_KEY = 'nerdiary.libraryView'
const GROUP_KEY = 'nerdiary.libraryGroup'

// Grouped view: one section per kind of work or per status, like the sections of a universe.
type GroupKey = 'none' | 'type' | 'status'
const TYPE_GROUP_TITLES: Record<MediaType, string> = {
  book: 'Książki',
  movie: 'Filmy',
  series: 'Seriale',
  music: 'Muzyka',
  game: 'Gry',
  comic: 'Komiksy',
}

const readGroup = (): GroupKey => {
  try {
    const value = localStorage.getItem(GROUP_KEY)
    return value === 'type' || value === 'status' ? value : 'none'
  } catch {
    return 'none'
  }
}

const readView = (): 'compact' | 'expanded' => {
  try {
    return localStorage.getItem(VIEW_KEY) === 'compact' ? 'compact' : 'expanded'
  } catch {
    return 'expanded'
  }
}

interface LibraryPageProps {
  onSelectMedia: (id: number) => void
  // Opens the page on one of the status sections (the links on the home page).
  initialStatus?: LibraryStatus | null
  // Called when another section is picked: its status, or null for the whole library and the lists.
  onStatusChange?: (status: LibraryStatus | null) => void
}

export const LibraryPage = ({ onSelectMedia, initialStatus = null, onStatusChange }: LibraryPageProps) => {
  const { lists, setLists, tags, setTags, error: metaError } = useLibraryMeta()
  const [entries, setEntries] = useState<LibraryEntry[]>([])
  // Set when loading stopped at the page limit: how many entries were shown out of how many.
  const [cutShort, setCutShort] = useState<{ shown: number; total: number } | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [section, setSection] = useState<Section>(
    initialStatus ? { kind: 'status', status: initialStatus } : { kind: 'all' }
  )
  const [mediaTypes, setMediaTypes] = useState<MediaType[]>([])
  const [ownership, setOwnership] = useState<Ownership>('')
  const [tagId, setTagId] = useState<number | null>(null)
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<SortKey>('added')
  const [view, setView] = useState<'compact' | 'expanded'>(readView)
  const [group, setGroup] = useState<GroupKey>(readGroup)

  const [editing, setEditing] = useState<LibraryEntry | null>(null)
  const [sending, setSending] = useState<LibraryEntry | null>(null)
  const [tagsOpen, setTagsOpen] = useState(false)
  const [creatingWork, setCreatingWork] = useState(false)
  // A work that was just added by the user, waiting for its library entry.
  const [newWork, setNewWork] = useState<Work | null>(null)

  const loadEntries = () =>
    libraryApi
      .getMyLibrary()
      .then((loaded) => {
        setEntries(loaded.entries)
        setCutShort(
          loaded.total > loaded.entries.length
            ? { shown: loaded.entries.length, total: loaded.total }
            : null,
        )
        setError(null)
      })
      .catch((err) => setError(describeApiError(err)))
      .finally(() => setIsLoading(false))

  useEffect(() => {
    void loadEntries()
  }, [])

  const changeGroup = (next: GroupKey) => {
    setGroup(next)
    try {
      localStorage.setItem(GROUP_KEY, next)
    } catch {
      // The choice is only a convenience, it works without storage.
    }
  }

  const changeView = (next: 'compact' | 'expanded') => {
    setView(next)
    try {
      localStorage.setItem(VIEW_KEY, next)
    } catch {
      // The choice is only a convenience, it works without storage.
    }
  }

  const visible = useMemo(() => {
    // Accents are ignored, like in the catalogue search: "motley" finds "Mötley Crüe".
    const needle = plainText(query.trim())
    const matches = entries.filter((entry) => {
      if (section.kind === 'status' && entry.status !== section.status) return false
      if (section.kind === 'list' && !entry.lists.includes(section.id)) return false
      if (mediaTypes.length > 0 && !mediaTypes.includes(entry.work_detail.media_type)) return false
      if (ownership && entry.ownership !== ownership) return false
      if (tagId !== null && !entry.tags.includes(tagId)) return false
      if (needle) {
        const haystack = plainText([entry.work_detail.title, ...entry.work_detail.creators].join(' '))
        if (!needle.split(/\s+/).every((word) => haystack.includes(word))) return false
      }
      return true
    })
    if (sort === 'title') {
      matches.sort((a, b) => a.work_detail.title.localeCompare(b.work_detail.title, 'pl'))
    } else if (sort === 'rating') {
      matches.sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0))
    }
    return matches
  }, [entries, section, mediaTypes, ownership, tagId, query, sort])

  // Sections keep the chosen sort inside each of them; empty ones are left out.
  const groups = useMemo(() => {
    if (group === 'type') {
      return MEDIA_TYPE_ORDER.map((type) => ({
        key: type,
        title: TYPE_GROUP_TITLES[type],
        items: visible.filter((entry) => entry.work_detail.media_type === type),
      })).filter((section) => section.items.length > 0)
    }
    if (group === 'status') {
      return STATUS_ORDER.map((status) => ({
        key: status,
        title: STATUS_LABELS[status],
        items: visible.filter((entry) => entry.status === status),
      })).filter((section) => section.items.length > 0)
    }
    return [{ key: 'all', title: '', items: visible }]
  }, [group, visible])

  const hasFilters = mediaTypes.length > 0 || ownership !== '' || tagId !== null || query.trim() !== ''

  const changeSection = (next: Section) => {
    setSection(next)
    onStatusChange?.(next.kind === 'status' ? next.status : null)
  }

  const resetFilters = () => {
    setMediaTypes([])
    setOwnership('')
    setTagId(null)
    setQuery('')
  }

  const sectionTitle =
    section.kind === 'status'
      ? STATUS_LABELS[section.status]
      : section.kind === 'list'
        ? (lists.find((list) => list.id === section.id)?.name ?? 'Lista')
        : 'Wszystko'

  const handleSaved = (saved: LibraryEntry | null) => {
    if (!saved) {
      if (editing) setEntries((current) => current.filter((entry) => entry.id !== editing.id))
      return
    }
    setEntries((current) =>
      current.some((entry) => entry.id === saved.id)
        ? current.map((entry) => (entry.id === saved.id ? saved : entry))
        : [saved, ...current]
    )
  }

  if (isLoading) {
    return (
      <div className="rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
        <MouseLoader label="Ładowanie biblioteki..." />
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-extrabold tracking-tight text-[#3B2A1E]">Moja biblioteka</h1>
        <div className="flex gap-2">
          <Button
            size="sm"
            onClick={() => setCreatingWork(true)}
            className="gap-1.5 bg-[#6B4423] text-xs font-semibold text-[#FAF6F0] hover:bg-[#54341A]"
          >
            <Plus />
            Dodaj dzieło
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setTagsOpen(true)}
            className="gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
          >
            <Tags />
            Zarządzaj tagami
          </Button>
        </div>
      </div>

      {(error || metaError) && (
        <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error ?? metaError}</div>
      )}

      {cutShort && (
        <div role="status" className="rounded-md border border-[#D5C5B2] bg-[#FAF6F0] p-3 text-sm text-[#4A3525]">
          Biblioteka jest bardzo duża: pokazujemy pierwsze {cutShort.shown} z {cutShort.total} wpisów.
          Liczniki, filtry i wyszukiwanie obejmują tylko pokazane wpisy.
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-3">
          <ListsPanel
            entries={entries}
            lists={lists}
            selected={section}
            onSelect={changeSection}
            onListsChange={setLists}
            onListRemoved={(id) => {
              if (section.kind === 'list' && section.id === id) changeSection({ kind: 'all' })
              void loadEntries()
            }}
          />
        </div>

        <section className="flex flex-col gap-4 lg:col-span-9">
          {/* Filter bar */}
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#D5C5B2] bg-[#F3ECE1] p-3">
            <div className="w-full">
              <MediaTypeChips value={mediaTypes} onChange={setMediaTypes} />
            </div>
            <div className="relative min-w-40 flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-[#8C6D53]" />
              <Input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Szukaj w bibliotece..."
                aria-label="Szukaj w bibliotece"
                className="h-8 border-[#D5C5B2] bg-[#FAF6F0] pl-8 text-sm"
              />
            </div>

            <select
              value={ownership}
              onChange={(e) => setOwnership(e.target.value as Ownership)}
              aria-label="Posiadanie"
              className={selectClass}
            >
              <option value="">Posiadanie: dowolne</option>
              {OWNERSHIP_ORDER.map((value) => (
                <option key={value} value={value}>
                  {OWNERSHIP_LABELS[value]}
                </option>
              ))}
            </select>

            <select
              value={tagId ?? ''}
              onChange={(e) => setTagId(e.target.value ? Number(e.target.value) : null)}
              aria-label="Tag"
              className={selectClass}
            >
              <option value="">Wszystkie tagi</option>
              {tags.map((tag) => (
                <option key={tag.id} value={tag.id}>
                  #{tag.name}
                </option>
              ))}
            </select>

            <select
              value={sort}
              onChange={(e) => setSort(e.target.value as SortKey)}
              aria-label="Sortowanie"
              className={selectClass}
            >
              <option value="added">Ostatnio dodane</option>
              <option value="title">Tytuł A–Z</option>
              <option value="rating">Najwyżej ocenione</option>
            </select>

            <select
              value={group}
              onChange={(e) => changeGroup(e.target.value as GroupKey)}
              aria-label="Grupowanie"
              className={selectClass}
            >
              <option value="none">Bez grupowania</option>
              <option value="type">Grupuj według typu</option>
              <option value="status">Grupuj według statusu</option>
            </select>

            <div className="flex overflow-hidden rounded-lg border border-[#D5C5B2]" role="group" aria-label="Widok">
              <Button
                variant="ghost"
                size="icon"
                title="Widok rozszerzony"
                aria-label="Widok rozszerzony"
                aria-pressed={view === 'expanded'}
                onClick={() => changeView('expanded')}
                className={`rounded-none ${view === 'expanded' ? 'bg-[#6B4423] text-[#FAF6F0] hover:bg-[#54341A] hover:text-[#FAF6F0]' : 'bg-[#FAF6F0]'}`}
              >
                <LayoutGrid />
              </Button>
              <Button
                variant="ghost"
                size="icon"
                title="Widok kompaktowy"
                aria-label="Widok kompaktowy"
                aria-pressed={view === 'compact'}
                onClick={() => changeView('compact')}
                className={`rounded-none ${view === 'compact' ? 'bg-[#6B4423] text-[#FAF6F0] hover:bg-[#54341A] hover:text-[#FAF6F0]' : 'bg-[#FAF6F0]'}`}
              >
                <ListIcon />
              </Button>
            </div>
          </div>

          <div className="flex items-baseline justify-between">
            <h2 className="text-lg font-bold text-[#3B2A1E]">
              {sectionTitle} <span className="text-sm font-medium text-[#7D6149]">({visible.length})</span>
            </h2>
            {hasFilters && (
              <Button variant="ghost" size="sm" onClick={resetFilters} className="text-xs text-[#6B4423]">
                Wyczyść filtry
              </Button>
            )}
          </div>

          {visible.length === 0 ? (
            <div className="rounded-xl border border-dashed border-[#B8A48C] bg-[#F3ECE1] p-10 text-center text-sm text-[#7D6149]">
              {entries.length === 0
                ? 'Twoja biblioteka jest jeszcze pusta. Wyszukaj dzieło i dodaj je przyciskiem „Dodaj do biblioteki”.'
                : 'Nic nie pasuje do wybranej sekcji i filtrów.'}
            </div>
          ) : (
            groups.map(({ key, title, items }) => (
              <div key={key} className="flex flex-col gap-3">
                {title && (
                  <h3 className="border-b border-[#D5C5B2] pb-1 text-base font-bold text-[#3B2A1E]">
                    {title} <span className="text-sm font-medium text-[#7D6149]">({items.length})</span>
                  </h3>
                )}
                <ul
                  className={
                    view === 'compact'
                      ? 'flex flex-col gap-2'
                      : 'grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-4'
                  }
                >
                  {items.map((entry) => (
                    <EntryCard
                      key={entry.id}
                      entry={entry}
                      view={view}
                      onOpen={onSelectMedia}
                      onEdit={setEditing}
                      onSend={setSending}
                    />
                  ))}
                </ul>
              </div>
            ))
          )}
        </section>
      </div>

      {sending && (
        <SendToFriendsDialog
          workId={sending.work}
          workTitle={sending.work_detail.title}
          onClose={() => setSending(null)}
        />
      )}

      {editing && (
        <EntryEditorDialog
          key={editing.id}
          work={editing.work_detail}
          entry={editing}
          lists={lists}
          tags={tags}
          onListsChange={setLists}
          onTagsChange={setTags}
          onSaved={handleSaved}
          onClose={() => setEditing(null)}
        />
      )}

      {creatingWork && (
        <WorkFormDialog onSaved={setNewWork} onClose={() => setCreatingWork(false)} />
      )}

      {newWork && (
        <EntryEditorDialog
          key={newWork.id}
          work={newWork}
          entry={null}
          lists={lists}
          tags={tags}
          onListsChange={setLists}
          onTagsChange={setTags}
          onSaved={handleSaved}
          onClose={() => setNewWork(null)}
        />
      )}

      {tagsOpen && (
        <TagManagerDialog
          tags={tags}
          onTagsChange={setTags}
          onClose={() => {
            setTagsOpen(false)
            // Renamed or deleted tags change the names shown on the cards.
            void loadEntries()
          }}
        />
      )}
    </div>
  )
}
