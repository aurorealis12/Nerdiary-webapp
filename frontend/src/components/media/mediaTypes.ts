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
