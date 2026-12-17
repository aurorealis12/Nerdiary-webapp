import type { MediaType } from '@/api/works'
import { MEDIA_TYPE_ORDER } from '@/components/library/constants'
import { MEDIA_TYPE_LABELS } from '@/components/media/mediaTypes'

// The look of a filter chip (the browse page has the same).
const chipClass = (active: boolean) =>
  `cursor-pointer rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${
    active
      ? 'border-[#6B4423] bg-[#6B4423] text-[#FAF6F0] hover:bg-[#54341A]'
      : 'border-[#D5C5B2] bg-[#FAF6F0] text-[#4A3525] hover:bg-[#E8DEC8]'
  }`

interface MediaTypeChipsProps {
  value: MediaType[] // none chosen: every type
  onChange: (value: MediaType[]) => void
}

// Media type filter as chips: any number can be chosen, a second click takes one off.
export const MediaTypeChips = ({ value, onChange }: MediaTypeChipsProps) => (
  <div className="flex flex-wrap gap-1.5" role="group" aria-label="Typ">
    {MEDIA_TYPE_ORDER.map((type) => {
      const active = value.includes(type)
      return (
        <button
          key={type}
          type="button"
          aria-pressed={active}
          onClick={() => onChange(active ? value.filter((item) => item !== type) : [...value, type])}
          className={chipClass(active)}
        >
          {MEDIA_TYPE_LABELS[type]}
        </button>
      )
    })}
  </div>
)
