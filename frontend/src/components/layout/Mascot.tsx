import type { MediaType } from '@/api/works'

// The Nerdiary mouse; on pages of one kind of work it holds that kind's prop.
const MASCOT_BY_TYPE: Record<MediaType, string> = {
  movie: 'mysz-film',
  series: 'mysz-film',
  game: 'mysz-gra',
  book: 'mysz-ksiazka',
  comic: 'mysz-ksiazka',
  music: 'mysz-muzyka',
}

interface MascotProps {
  mediaType?: MediaType | null
  className?: string
}

// Decorative only: the animations live inside the SVG files (public/maskotka) and stop
// for people who ask their system for less motion.
export const Mascot = ({ mediaType, className = '' }: MascotProps) => (
  <img
    src={`/maskotka/${mediaType ? MASCOT_BY_TYPE[mediaType] : 'mysz'}.svg`}
    alt=""
    aria-hidden="true"
    draggable={false}
    className={`pointer-events-none select-none ${className}`}
  />
)
