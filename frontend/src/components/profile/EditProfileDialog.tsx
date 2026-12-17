import { useEffect, useRef, useState, type ChangeEvent, type SubmitEvent } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useAuth } from '@/contexts/AuthContext'
import { describeApiError } from '@/utils/apiError'
import { UserAvatar } from './UserAvatar'

const MAX_AVATAR_SIZE = 2 * 1024 * 1024 // the same limit as in the backend
const AVATAR_TYPES = ['image/jpeg', 'image/png', 'image/webp']

interface EditProfileDialogProps {
  onClose: () => void
  onSaved: () => void
}

export const EditProfileDialog = ({ onClose, onSaved }: EditProfileDialogProps) => {
  const { user, updateProfile } = useAuth()
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [removeAvatar, setRemoveAvatar] = useState(false)
  const [country, setCountry] = useState(user?.country ?? '')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  // A temporary address to show the chosen photo before it is sent.
  useEffect(() => {
    if (!file) {
      setPreview(null)
      return undefined
    }
    const url = URL.createObjectURL(file)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  if (!user) return null

  const handleFile = (e: ChangeEvent<HTMLInputElement>) => {
    const chosen = e.target.files?.[0]
    e.target.value = '' // so that the same file can be chosen again
    if (!chosen) return
    if (!AVATAR_TYPES.includes(chosen.type)) {
      setError('Dozwolone formaty zdjęcia: JPEG, PNG i WebP.')
      return
    }
    if (chosen.size > MAX_AVATAR_SIZE) {
      setError('Zdjęcie nie może być większe niż 2 MB.')
      return
    }
    setError(null)
    setFile(chosen)
    setRemoveAvatar(false)
  }

  const handleRemove = () => {
    setFile(null)
    setRemoveAvatar(true)
    setError(null)
  }

  const handleSubmit = async (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    setError(null)
    setIsSubmitting(true)
    try {
      const data = new FormData()
      if (file) {
        data.append('avatar', file)
      } else if (removeAvatar) {
        data.append('remove_avatar', 'true')
      }
      data.append('country', country.trim())
      await updateProfile(data)
      onSaved()
      onClose()
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setIsSubmitting(false)
    }
  }

  const shownAvatar = preview ?? (removeAvatar ? null : user.avatar)
  const hasPhoto = shownAvatar !== null

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-md">
        <DialogTitle className="sr-only">Edycja profilu</DialogTitle>
        <Card className="border-[#D5C5B2] bg-[#FAF6F0] text-[#3B2A1E]">
          {/* The form sits between the card and its parts, so it needs the card's own spacing. */}
          <form onSubmit={handleSubmit} className="flex flex-col gap-(--card-spacing)">
            <CardHeader>
              <CardTitle>Edytuj profil</CardTitle>
              <CardDescription>Zdjęcie widzą wszyscy użytkownicy. JPEG, PNG lub WebP, do 2 MB.</CardDescription>
            </CardHeader>

            <CardContent className="space-y-5">
              {error && (
                <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>
              )}

              <div className="flex items-center gap-4">
                <UserAvatar username={user.username} avatar={shownAvatar} className="h-24 w-24 text-3xl" />
                <div className="flex flex-col gap-2">
                  <input
                    ref={fileInput}
                    type="file"
                    accept={AVATAR_TYPES.join(',')}
                    onChange={handleFile}
                    className="hidden"
                  />
                  <Button type="button" variant="outline" size="sm" onClick={() => fileInput.current?.click()}>
                    {hasPhoto ? 'Zmień zdjęcie' : 'Wybierz zdjęcie'}
                  </Button>
                  {hasPhoto && (
                    <Button type="button" variant="ghost" size="sm" onClick={handleRemove}>
                      Usuń zdjęcie
                    </Button>
                  )}
                </div>
              </div>

              <div className="space-y-2">
                <Label htmlFor="profile-country">Kraj</Label>
                <Input
                  id="profile-country"
                  value={country}
                  maxLength={255}
                  onChange={(e) => setCountry(e.target.value)}
                />
              </div>
            </CardContent>

            <CardFooter className="gap-2">
              <Button type="button" variant="ghost" className="flex-1" onClick={onClose}>
                Anuluj
              </Button>
              <Button type="submit" className="flex-1" disabled={isSubmitting}>
                {isSubmitting ? 'Zapisywanie...' : 'Zapisz'}
              </Button>
            </CardFooter>
          </form>
        </Card>
      </DialogContent>
    </Dialog>
  )
}
