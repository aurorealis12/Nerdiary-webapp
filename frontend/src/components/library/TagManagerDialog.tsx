import { useState, type SubmitEvent } from 'react'
import { Check, Pencil, Plus, Trash2, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { libraryApi, type Tag } from '@/api/library'
import { describeApiError } from '@/utils/apiError'

interface TagManagerDialogProps {
  tags: Tag[]
  onTagsChange: (tags: Tag[]) => void
  onClose: () => void
}

const sortTags = (tags: Tag[]) => [...tags].sort((a, b) => a.name.localeCompare(b.name, 'pl'))

export const TagManagerDialog = ({ tags, onTagsChange, onClose }: TagManagerDialogProps) => {
  const [newName, setNewName] = useState('')
  const [editingId, setEditingId] = useState<number | null>(null)
  const [editingName, setEditingName] = useState('')
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async (action: () => Promise<void>) => {
    setError(null)
    try {
      await action()
    } catch (err) {
      setError(describeApiError(err))
    }
  }

  const handleCreate = (e: SubmitEvent<HTMLFormElement>) => {
    e.preventDefault()
    const name = newName.trim()
    if (!name) return
    void run(async () => {
      const created = await libraryApi.createTag(name)
      onTagsChange(sortTags([...tags, created]))
      setNewName('')
    })
  }

  const handleRename = (tag: Tag) => {
    const name = editingName.trim()
    if (!name) return
    void run(async () => {
      const updated = await libraryApi.updateTag(tag.id, name)
      onTagsChange(sortTags(tags.map((item) => (item.id === tag.id ? updated : item))))
      setEditingId(null)
    })
  }

  const handleDelete = (tag: Tag) => {
    void run(async () => {
      await libraryApi.deleteTag(tag.id)
      onTagsChange(tags.filter((item) => item.id !== tag.id))
      setConfirmDeleteId(null)
    })
  }

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-md">
        <DialogTitle className="sr-only">Zarządzaj tagami</DialogTitle>
        <Card className="max-h-[85vh] overflow-y-auto border-[#D5C5B2] bg-[#FAF6F0] text-[#3B2A1E]">
          <CardHeader>
            <CardTitle>Zarządzaj tagami</CardTitle>
            <CardDescription>
              Tagi są Twoje. Zmiana nazwy dotyczy wszystkich wpisów, a usunięcie tagu zdejmuje go z wpisów
              (same wpisy zostają).
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {error && <div className="rounded-md bg-destructive/15 p-3 text-sm text-destructive">{error}</div>}

            <form onSubmit={handleCreate} className="flex gap-2">
              <Input
                value={newName}
                maxLength={50}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Nowy tag..."
                aria-label="Nazwa nowego tagu"
              />
              <Button type="submit" disabled={!newName.trim()} className="gap-1">
                <Plus />
                Dodaj
              </Button>
            </form>

            {tags.length === 0 ? (
              <p className="text-sm text-[#7D6149]">Nie masz jeszcze żadnych tagów.</p>
            ) : (
              <ul className="divide-y divide-[#E2D6C5] rounded-lg border border-[#D5C5B2] bg-[#F3ECE1]">
                {tags.map((tag) => (
                  <li key={tag.id} className="flex items-center gap-2 px-3 py-2">
                    {editingId === tag.id ? (
                      <>
                        <Input
                          autoFocus
                          value={editingName}
                          maxLength={50}
                          onChange={(e) => setEditingName(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') handleRename(tag)
                            if (e.key === 'Escape') setEditingId(null)
                          }}
                          aria-label="Nowa nazwa tagu"
                          className="h-7"
                        />
                        <Button variant="ghost" size="icon-sm" onClick={() => handleRename(tag)} title="Zapisz" aria-label="Zapisz">
                          <Check />
                        </Button>
                        <Button variant="ghost" size="icon-sm" onClick={() => setEditingId(null)} title="Anuluj" aria-label="Anuluj">
                          <X />
                        </Button>
                      </>
                    ) : (
                      <>
                        <span className="flex-1 truncate text-sm font-medium">#{tag.name}</span>
                        {confirmDeleteId === tag.id ? (
                          <>
                            <Button variant="destructive" size="xs" onClick={() => handleDelete(tag)}>
                              Usuń
                            </Button>
                            <Button variant="ghost" size="xs" onClick={() => setConfirmDeleteId(null)}>
                              Nie
                            </Button>
                          </>
                        ) : (
                          <>
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              title="Zmień nazwę"
                              aria-label="Zmień nazwę"
                              onClick={() => {
                                setEditingId(tag.id)
                                setEditingName(tag.name)
                              }}
                            >
                              <Pencil />
                            </Button>
                            <Button
                              variant="ghost"
                              size="icon-sm"
                              title="Usuń tag"
                              aria-label="Usuń tag"
                              onClick={() => setConfirmDeleteId(tag.id)}
                            >
                              <Trash2 />
                            </Button>
                          </>
                        )}
                      </>
                    )}
                  </li>
                ))}
              </ul>
            )}

            <Button variant="outline" className="w-full" onClick={onClose}>
              Zamknij
            </Button>
          </CardContent>
        </Card>
      </DialogContent>
    </Dialog>
  )
}
