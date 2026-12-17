import { Button } from '@/components/ui/button'

interface NotFoundPageProps {
  onHomeClick: () => void
}

// Shown for an address the app does not know, or a work/universe link with a broken id.
export const NotFoundPage = ({ onHomeClick }: NotFoundPageProps) => (
  <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-center">
    <h1 className="text-2xl font-extrabold tracking-tight text-[#3B2A1E]">Nie znaleziono strony</h1>
    <p className="max-w-md text-sm text-[#7D6149]">
      Pod tym adresem nic nie ma. Może link jest niepełny albo strona została przeniesiona.
    </p>
    <Button type="button" className="mt-2" onClick={onHomeClick}>
      Strona główna
    </Button>
  </div>
)
