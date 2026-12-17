import { useState, type SubmitEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { authApi } from '@/api/auth'
import { useAuth } from '@/contexts/AuthContext'
import { describeApiError } from '@/utils/apiError'

interface AccountSettingsDialogProps {
  onClose: () => void
  onUsernameChanged: (username: string) => void
}

const ErrorBox = ({ message }: { message: string }) => (
  <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{message}</div>
)

const UsernameForm = ({ onChanged }: { onChanged: (username: string) => void }) => {
  const { user, changeUsername } = useAuth()
  const [username, setUsername] = useState(user?.username ?? '')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      const updated = await changeUsername(username.trim(), password)
      onChanged(updated.username)
    } catch (err) {
      setError(describeApiError(err))
      setIsSubmitting(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <h3 className="font-semibold">Nazwa użytkownika</h3>
      <p className="text-xs text-[#7D6149]">
        Znajomi, biblioteka i polecenia zostaną zachowane. Stare linki do Twojego profilu przestaną działać.
      </p>
      {error && <ErrorBox message={error} />}
      <div className="space-y-2">
        <Label htmlFor="account-username">Nowa nazwa</Label>
        <Input
          id="account-username"
          value={username}
          maxLength={150}
          autoComplete="username"
          required
          onChange={(e) => setUsername(e.target.value)}
        />
        <p className="text-xs text-[#7D6149]">Litery, cyfry i znaki @ . + - _ (bez spacji).</p>
      </div>
      <div className="space-y-2">
        <Label htmlFor="account-username-password">Obecne hasło</Label>
        <Input
          id="account-username-password"
          type="password"
          value={password}
          autoComplete="current-password"
          required
          onChange={(e) => setPassword(e.target.value)}
        />
      </div>
      <Button
        type="submit"
        className="w-full"
        disabled={isSubmitting || !password || !username.trim() || username.trim() === user?.username}
      >
        {isSubmitting ? 'Zapisywanie...' : 'Zmień nazwę'}
      </Button>
    </form>
  )
}

const PasswordForm = () => {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [repeat, setRepeat] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    setError(null)
    setSuccess(null)
    if (next !== repeat) {
      setError('Nowe hasła nie są takie same.')
      return
    }
    setIsSubmitting(true)
    try {
      const { detail } = await authApi.changePassword({ current_password: current, new_password: next })
      setSuccess(`${detail} Na innych urządzeniach trzeba zalogować się ponownie.`)
      setCurrent('')
      setNext('')
      setRepeat('')
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <h3 className="font-semibold">Hasło</h3>
      {error && <ErrorBox message={error} />}
      {success && <div className="rounded-md bg-[#E8DEC8] p-3 text-sm text-[#4A3525]">{success}</div>}
      <div className="space-y-2">
        <Label htmlFor="account-current-password">Obecne hasło</Label>
        <Input
          id="account-current-password"
          type="password"
          value={current}
          autoComplete="current-password"
          required
          onChange={(e) => setCurrent(e.target.value)}
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="account-new-password">Nowe hasło</Label>
        <Input
          id="account-new-password"
          type="password"
          value={next}
          maxLength={128}
          autoComplete="new-password"
          required
          onChange={(e) => setNext(e.target.value)}
        />
      </div>
      <div className="space-y-2">
        <Label htmlFor="account-repeat-password">Powtórz nowe hasło</Label>
        <Input
          id="account-repeat-password"
          type="password"
          value={repeat}
          maxLength={128}
          autoComplete="new-password"
          required
          onChange={(e) => setRepeat(e.target.value)}
        />
      </div>
      <Button type="submit" className="w-full" disabled={isSubmitting || !current || !next || !repeat}>
        {isSubmitting ? 'Zapisywanie...' : 'Zmień hasło'}
      </Button>
    </form>
  )
}

export const AccountSettingsDialog = ({ onClose, onUsernameChanged }: AccountSettingsDialogProps) => (
  <Dialog open onOpenChange={(open) => !open && onClose()}>
    <DialogContent className="max-h-[90vh] overflow-y-auto border-none bg-transparent p-0 shadow-none sm:max-w-md">
      <DialogTitle className="sr-only">Ustawienia konta</DialogTitle>
      <Card className="border-[#D5C5B2] bg-[#FAF6F0] text-[#3B2A1E]">
        <CardHeader>
          <CardTitle>Ustawienia konta</CardTitle>
          <CardDescription>Każda zmiana wymaga podania obecnego hasła.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <UsernameForm onChanged={onUsernameChanged} />
          <hr className="border-[#D5C5B2]" />
          <PasswordForm />
          <Button type="button" variant="ghost" className="w-full" onClick={onClose}>
            Zamknij
          </Button>
        </CardContent>
      </Card>
    </DialogContent>
  </Dialog>
)
