import { useState } from 'react'
import { BookOpen, Film, Gamepad2, Music, Tv, BookMarked } from 'lucide-react'
import type { MediaType } from '@/api/works'

export const MEDIA_TYPE_LABELS: Record<MediaType, string> = {
  book: 'Książka',
  movie: 'Film',
  series: 'Serial',
  music: 'Muzyka',
  game: 'Gra',
  comic: 'Komiks',
}

export const MEDIA_TYPE_ICONS: Record<MediaType, typeof Film> = {
  book: BookOpen,
  movie: Film,
  series: Tv,
  music: Music,
  game: Gamepad2,
  comic: BookMarked,
}

interface WorkCoverProps {
  cover: string | null
  title: string
  mediaType: MediaType
  className?: string
}

export function WorkCover({ cover, title, mediaType, className = '' }: WorkCoverProps) {
  const Icon = MEDIA_TYPE_ICONS[mediaType] || Film
  // A linked cover may not exist (404): then the placeholder is shown.
  const [brokenCover, setBrokenCover] = useState<string | null>(null)

  if (cover && cover !== brokenCover) {
    // The whole cover is shown (a square album is not cut), and a blurred copy of it fills
    // the rest of the frame. For a cover with the frame's proportions it looks the same.
    return (
      <>
        <img
          src={cover}
          alt=""
          aria-hidden="true"
          loading="lazy"
          className="absolute inset-0 h-full w-full scale-110 object-cover opacity-70 blur-xl"
        />
        <img
          src={cover}
          alt={title}
          loading="lazy"
          onError={() => setBrokenCover(cover)}
          className={`absolute inset-0 h-full w-full object-contain transition-transform duration-300 group-hover:scale-105 ${className}`}
        />
      </>
    )
  }

  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center bg-gradient-to-br from-[#6B4423] via-[#4A3525] to-[#2C1E14] p-2 text-center text-[#FAF6F0]/80">
      <Icon className="mb-1 h-7 w-7 opacity-60" />
      <span className="line-clamp-2 text-[10px] font-medium opacity-75">{title}</span>
    </div>
  )
}