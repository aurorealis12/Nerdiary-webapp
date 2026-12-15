import { useState } from 'react'
import { Check, Clock, UserCheck, UserPlus, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { notifySocialChanged, socialApi, type Relation } from '@/api/social'
import { describeApiError } from '@/utils/apiError'

interface FriendButtonProps {
  username: string
  relation: Relation
  onChange: (relation: Relation) => void
  // On user cards there is no room for removing a friend; the profile has it.
  allowRemove?: boolean
  className?: string
}

const primary = 'h-8 gap-1.5 bg-[#6B4423] text-xs font-semibold text-[#FAF6F0] hover:bg-[#54341A]'
const outline = 'h-8 gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]'

/** The friendship action for one person: invite, cancel, accept or decline, remove. */
export const FriendButton = ({ username, relation, onChange, allowRemove = false, className = '' }: FriendButtonProps) => {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [confirmRemove, setConfirmRemove] = useState(false)

  if (relation === 'self') return null

  const run = async (action: () => Promise<{ relation: Relation }>) => {
    setBusy(true)
    setError(null)
    try {
      const result = await action()
      setConfirmRemove(false)
      onChange(result.relation)
      notifySocialChanged()
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setBusy(false)
    }
  }

  let content
  if (relation === 'none') {
    content = (
      <Button size="sm" disabled={busy} onClick={() => void run(() => socialApi.sendRequest(username))} className={primary}>
        <UserPlus className="h-3.5 w-3.5" />
        Zaproś do znajomych
      </Button>
    )
  } else if (relation === 'request_sent') {
    content = (
      <>
        <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#7D6149]">
          <Clock className="h-3.5 w-3.5" />
          Zaproszenie wysłane
        </span>
        <Button
          size="sm"
          variant="ghost"
          disabled={busy}
          onClick={() => void run(() => socialApi.cancelRequest(username))}
          className="h-8 text-xs text-[#7D6149] hover:bg-[#E8DEC8]"
        >
          Anuluj
        </Button>
      </>
    )
  } else if (relation === 'request_received') {
    content = (
      <>
        <Button size="sm" disabled={busy} onClick={() => void run(() => socialApi.acceptRequest(username))} className={primary}>
          <Check className="h-3.5 w-3.5" />
          Przyjmij zaproszenie
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => void run(() => socialApi.declineRequest(username))}
          className={outline}
        >
          <X className="h-3.5 w-3.5" />
          Odrzuć
        </Button>
      </>
    )
  } else if (confirmRemove) {
    content = (
      <>
        <span className="text-xs text-destructive">Usunąć ze znajomych?</span>
        <Button
          size="sm"
          variant="destructive"
          disabled={busy}
          onClick={() => void run(() => socialApi.removeFriend(username))}
          className="h-8 text-xs"
        >
          Usuń
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setConfirmRemove(false)} className="h-8 text-xs">
          Nie
        </Button>
      </>
    )
  } else {
    content = (
      <>
        <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#6B4423]">
          <UserCheck className="h-3.5 w-3.5" />
          Znajomi
        </span>
        {allowRemove && (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setConfirmRemove(true)}
            className="h-8 text-xs text-[#7D6149] hover:bg-[#E8DEC8] hover:text-destructive"
          >
            Usuń ze znajomych
          </Button>
        )}
      </>
    )
  }

  return (
    <div className={`flex flex-col gap-1 ${className}`}>
      <div className="flex flex-wrap items-center justify-center gap-1.5">{content}</div>
      {error && <p className="text-center text-xs text-destructive">{error}</p>}
    </div>
  )
}
