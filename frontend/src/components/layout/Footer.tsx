interface FooterProps {
  onSourcesClick: () => void
}

export function Footer({ onSourcesClick }: FooterProps) {
  return (
    <footer className="w-full border-t border-[#CBB9A3] bg-[#E6D9C6] py-3 text-sm font-medium text-[#4A3525]">
      <div className="mx-auto flex w-[92%] items-center justify-between gap-4 lg:w-[75%]">
        <span className="text-xs text-[#6E543E]">
          Twoja wirtualna biblioteka kultury
        </span>
        <div className="flex items-center gap-4">
          <button
            type="button"
            onClick={onSourcesClick}
            className="cursor-pointer text-xs text-[#6E543E] underline-offset-2 hover:underline"
          >
            Źródła danych
          </button>
          <span>Nerdiary 2026</span>
        </div>
      </div>
    </footer>
  )
}
