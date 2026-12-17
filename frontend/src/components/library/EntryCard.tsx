import { Pencil, Send } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { WorkCover } from '@/components/media/WorkCover'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'
import type { LibraryEntry } from '@/api/library'
import { STATUS_LABELS, OWNERSHIP_LABELS } from './constants'
import { Stars } from './Stars'

interface EntryCardProps {
  entry: LibraryEntry
  view: 'compact' | 'expanded'
  onOpen: (workId: number) => void
  onEdit: (entry: LibraryEntry) => void
  onSend?: (entry: LibraryEntry) => void
}

const subtitle = (entry: LibraryEntry): string => {
  const work = entry.work_detail
  const year = work.release_date ? work.release_date.slice(0, 4) : null
  return [work.creators.join(', '), year].filter(Boolean).join(' · ')
}

const Chip = ({ children }: { children: string }) => (
  <span className="rounded-md border border-[#D5C5B2] bg-[#FAF6F0] px-1.5 py-0.5 text-[11px] font-medium text-[#5C4534]">
    {children}
  </span>
)

export const EntryCard = ({ entry, view, onOpen, onEdit, onSend }: EntryCardProps) => {
  const work = entry.work_detail
  const ownership = entry.ownership ? OWNERSHIP_LABELS[entry.ownership] : null

  if (view === 'compact') {
    return (
      <li className="flex items-center gap-3 rounded-lg border border-[#D5C5B2] bg-[#FAF6F0] p-2">
        <button
          type="button"
          onClick={() => onOpen(entry.work)}
          className="group relative h-14 w-10 shrink-0 cursor-pointer overflow-hidden rounded border border-[#CBB9A3]"
          aria-label={`Otwórz: ${work.title}`}
        >
          <WorkCover cover={work.cover} title={work.title} mediaType={work.media_type} />
        </button>

        <div className="min-w-0 flex-1">
          <button
            type="button"
            onClick={() => onOpen(entry.work)}
            className="block max-w-full cursor-pointer truncate text-left text-sm font-bold text-[#3B2A1E] hover:underline"
          >
            {work.title}
          </button>
          <p className="truncate text-xs text-[#7D6149]">
            {MEDIA_TYPE_LABELS[work.media_type]}
            {subtitle(entry) && ` · ${subtitle(entry)}`}
          </p>
        </div>

        <div className="hidden flex-wrap items-center justify-end gap-1 sm:flex">
          {entry.tag_names.slice(0, 3).map((name) => (
            <Chip key={name}>{`#${name}`}</Chip>
          ))}
          {ownership && <Chip>{ownership}</Chip>}
        </div>

        <div className="flex shrink-0 flex-col items-end gap-1">
          <span className="rounded bg-[#E8DEC8] px-1.5 py-0.5 text-[11px] font-semibold text-[#6B4423]">
            {STATUS_LABELS[entry.status]}
          </span>
          <Stars value={entry.rating} className="h-3 w-3" />
        </div>

        {onSend && (
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={() => onSend(entry)}
            title="Wyślij znajomym"
            aria-label="Wyślij znajomym"
            className="text-[#6B4423] hover:bg-[#E8DEC8]"
          >
            <Send />
          </Button>
        )}
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => onEdit(entry)}
          title="Edytuj wpis"
          aria-label="Edytuj wpis"
          className="text-[#6B4423] hover:bg-[#E8DEC8]"
        >
          <Pencil />
        </Button>
      </li>
    )
  }

  return (
    <li className="flex flex-col overflow-hidden rounded-xl border border-[#D5C5B2] bg-[#FAF6F0]">
      <button
        type="button"
        onClick={() => onOpen(entry.work)}
        className="group relative aspect-2/3 w-full cursor-pointer overflow-hidden"
        aria-label={`Otwórz: ${work.title}`}
      >
        <WorkCover cover={work.cover} title={work.title} mediaType={work.media_type} />
        <span className="absolute top-2 left-2 rounded bg-stone-950/60 px-1.5 py-0.5 text-[10px] font-semibold text-[#FAF6F0] backdrop-blur-xs">
          {MEDIA_TYPE_LABELS[work.media_type]}
        </span>
        <span className="absolute top-2 right-2 rounded bg-[#FAF6F0]/90 px-1.5 py-0.5 text-[10px] font-semibold text-[#6B4423]">
          {STATUS_LABELS[entry.status]}
        </span>
      </button>

      <div className="flex flex-1 flex-col gap-2 p-3">
        <div>
          <button
            type="button"
            onClick={() => onOpen(entry.work)}
            className="line-clamp-2 cursor-pointer text-left text-sm font-bold text-[#3B2A1E] hover:underline"
          >
            {work.title}
          </button>
          {subtitle(entry) && <p className="line-clamp-1 text-xs text-[#7D6149]">{subtitle(entry)}</p>}
        </div>

        <Stars value={entry.rating} />

        {entry.status === 'in_progress' && (
          <div title={`Postęp: ${entry.progress}%`}>
            <div className="h-1.5 overflow-hidden rounded-full bg-[#E2D6C5]">
              <div className="h-full bg-[#6B4423]" style={{ width: `${entry.progress}%` }} />
            </div>
          </div>
        )}

        {(entry.tag_names.length > 0 || entry.list_names.length > 0 || ownership) && (
          <div className="flex flex-wrap gap-1">
            {ownership && <Chip>{ownership}</Chip>}
            {entry.list_names.map((name) => (
              <Chip key={`list-${name}`}>{name}</Chip>
            ))}
            {entry.tag_names.map((name) => (
              <Chip key={`tag-${name}`}>{`#${name}`}</Chip>
            ))}
          </div>
        )}

        {entry.review && <p className="line-clamp-3 text-xs text-[#4A3525] italic">{entry.review}</p>}

        <div className="mt-auto flex gap-1.5">
          <Button
            variant="outline"
            size="sm"
            onClick={() => onEdit(entry)}
            className="flex-1 gap-1.5 border-[#D5C5B2] bg-[#F3ECE1] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
          >
            <Pencil />
            Edytuj
          </Button>
          {onSend && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => onSend(entry)}
              title="Wyślij znajomym"
              aria-label="Wyślij znajomym"
              className="border-[#D5C5B2] bg-[#F3ECE1] text-[#4A3525] hover:bg-[#E8DEC8]"
            >
              <Send />
            </Button>
          )}
        </div>
      </div>
    </li>
  )
}
