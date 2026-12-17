import { lazy, Suspense } from 'react'
import type { WorkFormDialogProps } from './WorkFormDialog'

// The add/edit work dialog (with "Znajdź w internecie") is only shown after a click, so its code is
// fetched then and not with the rest of the app. Nothing is shown during the short wait.
const WorkFormDialog = lazy(() => import('./WorkFormDialog').then((m) => ({ default: m.WorkFormDialog })))

export const LazyWorkFormDialog = (props: WorkFormDialogProps) => (
  <Suspense fallback={null}>
    <WorkFormDialog {...props} />
  </Suspense>
)
