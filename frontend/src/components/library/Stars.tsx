import { Star } from 'lucide-react'

interface StarsProps {
  value: number | null
  className?: string
}

// A read-only rating, 1–5.
export const Stars = ({ value, className = 'h-3.5 w-3.5' }: StarsProps) => {
  if (!value) return <span className="text-xs text-[#9A7E66]">brak oceny</span>
  return (
    <span className="inline-flex items-center gap-0.5" title={`Ocena: ${value}/5`}>
      {Array.from({ length: 5 }).map((_, index) => (
        <Star
          key={index}
          className={`${className} ${index < value ? 'fill-[#8C5A3C] text-[#8C5A3C]' : 'text-[#D5C5B2]'}`}
        />
      ))}
    </span>
  )
}
