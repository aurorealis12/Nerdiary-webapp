import { Component, type ReactNode } from 'react'
import { Button } from '@/components/ui/button'

// Pages other than the home pages are separate files loaded when first opened (React.lazy in
// App.tsx). If such a file cannot be fetched (no connection, or the app was rebuilt and its old
// files are gone), this shows a message instead of an empty screen.

interface PageLoadBoundaryProps {
  // The address: going to another one clears the error.
  resetKey: string
  children: ReactNode
}

interface PageLoadBoundaryState {
  failed: boolean
  resetKey: string
}

export class PageLoadBoundary extends Component<PageLoadBoundaryProps, PageLoadBoundaryState> {
  state: PageLoadBoundaryState = { failed: false, resetKey: this.props.resetKey }

  static getDerivedStateFromProps(props: PageLoadBoundaryProps, state: PageLoadBoundaryState) {
    return props.resetKey === state.resetKey ? null : { failed: false, resetKey: props.resetKey }
  }

  static getDerivedStateFromError(): Partial<PageLoadBoundaryState> {
    return { failed: true }
  }

  render() {
    if (this.state.failed) {
      return (
        <div role="alert" className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-center">
          <p className="text-sm text-[#7D6149]">
            Nie udało się załadować tej strony. Sprawdź połączenie i odśwież stronę.
          </p>
          <Button onClick={() => window.location.reload()}>Odśwież stronę</Button>
        </div>
      )
    }
    return this.props.children
  }
}
