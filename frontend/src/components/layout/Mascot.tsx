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

// Raise after changing a file in public/maskotka, so browsers do not keep showing the old one.
const MASCOT_VERSION = 2

interface MascotProps {
  mediaType?: MediaType | null
  className?: string
}

// Decorative only: the animations live inside the SVG files (public/maskotka) and stop
// for people who ask their system for less motion.
export const Mascot = ({ mediaType, className = '' }: MascotProps) => (
  <img
    src={`/maskotka/${mediaType ? MASCOT_BY_TYPE[mediaType] : 'mysz'}.svg?v=${MASCOT_VERSION}`}
    alt=""
    aria-hidden="true"
    draggable={false}
    className={`pointer-events-none select-none ${className}`}
  />
)
