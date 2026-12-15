import type { MediaType } from '@/api/works'

const TYPES: { type: MediaType; label: string; color: string }[] = [
  { type: 'book', label: 'Książki', color: '#6B4423' },
  { type: 'movie', label: 'Filmy', color: '#C08552' },
  { type: 'series', label: 'Seriale', color: '#8C6D53' },
  { type: 'music', label: 'Muzyka', color: '#D4A24C' },
  { type: 'game', label: 'Gry', color: '#4F6D7A' },
  { type: 'comic', label: 'Komiksy', color: '#9B5C5C' },
]

interface MediaTypePieProps {
  counts: Record<MediaType, number>
}

// A donut chart drawn with SVG circles: the circumference of r = 15.915 is 100,
// so a slice's length is its percentage.
export const MediaTypePie = ({ counts }: MediaTypePieProps) => {
  const slices = TYPES.filter(({ type }) => counts[type] > 0)
  const total = slices.reduce((sum, { type }) => sum + counts[type], 0)

  if (total === 0) {
    return <p className="py-6 text-center text-sm text-[#7D6149]">Brak pozycji w bibliotece.</p>
  }

  // Each slice starts where the previous ones end; the first one at the top (25).
  const offsets = slices.map((_, index) =>
    slices.slice(0, index).reduce((start, { type }) => start - (counts[type] / total) * 100, 25)
  )
  return (
    <div className="flex flex-wrap items-center justify-center gap-6 sm:justify-start">
      <svg viewBox="0 0 42 42" className="h-40 w-40 shrink-0" role="img" aria-label="Pozycje według typu">
        <circle cx="21" cy="21" r="15.915" fill="none" stroke="#E8DEC8" strokeWidth="6" />
        {slices.map(({ type, color }, index) => {
          const length = (counts[type] / total) * 100
          return (
            <circle
              key={type}
              cx="21"
              cy="21"
              r="15.915"
              fill="none"
              stroke={color}
              strokeWidth="6"
              strokeDasharray={`${length} ${100 - length}`}
              strokeDashoffset={offsets[index]}
            />
          )
        })}
      </svg>

      <ul className="space-y-1.5 text-sm">
        {slices.map(({ type, label, color }) => (
          <li key={type} className="flex items-center gap-2 text-[#3B2A1E]">
            <span className="h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: color }} />
            <span className="font-medium">{label}</span>
            <span className="text-[#7D6149]">
              {counts[type]} ({Math.round((counts[type] / total) * 100)}%)
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
