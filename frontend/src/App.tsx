import { useState } from 'react'
import { AuthProvider, useAuth } from '@/contexts/AuthContext'
import { Header } from '@/components/layout/Header'
import { Footer } from '@/components/layout/Footer'
import { GuestHome } from '@/components/home/GuestHome'
import { UserHome } from '@/components/home/UserHome'
import { MediaPage } from '@/components/media/MediaPage'
import { ResetPasswordPage } from '@/components/layout/ResetPasswordPage'
import { ProfilePage } from '@/components/profile/ProfilePage'
import { LibraryPage } from '@/components/library/LibraryPage'
import { FranchisePage } from '@/components/franchise/FranchisePage'
import { BrowsePage } from '@/components/browse/BrowsePage'
import type { MediaType } from '@/api/works'

// The reset link from the email opens /reset-hasla?uid=...&token=...
const getResetParams = () => {
  if (window.location.pathname !== '/reset-hasla') return null
  const params = new URLSearchParams(window.location.search)
  return { uid: params.get('uid') ?? '', token: params.get('token') ?? '' }
}

const AppContent = () => {
  const { user, isLoading } = useAuth()
  const [selectedMediaId, setSelectedMediaId] = useState<number | null>(null)
  const [profileUsername, setProfileUsername] = useState<string | null>(null)
  const [libraryOpen, setLibraryOpen] = useState(false)
  const [franchiseId, setFranchiseId] = useState<number | null>(null)
  // The browse page; `visit` remounts it, so a link in the header starts with fresh filters.
  const [browse, setBrowse] = useState<{ mediaType: MediaType | null; visit: number } | null>(null)
  const [resetParams, setResetParams] = useState(getResetParams)

  // Profiles are for logged-in users only.
  const shownProfile = user ? profileUsername : null
  const shownLibrary = user ? libraryOpen : false

  const finishReset = () => {
    window.history.replaceState(null, '', '/')
    setResetParams(null)
  }

  return (
    <div className="flex min-h-screen flex-col overflow-hidden bg-[#FAF6F0] text-[#3B2A1E]">
      <Header
        onHomeClick={() => {
          setSelectedMediaId(null)
          setProfileUsername(null)
          setLibraryOpen(false)
          setFranchiseId(null)
          setBrowse(null)
        }}
        onProfileClick={() => {
          setSelectedMediaId(null)
          setLibraryOpen(false)
          setFranchiseId(null)
          setBrowse(null)
          setProfileUsername(user?.username ?? null)
        }}
        onLibraryClick={() => {
          setSelectedMediaId(null)
          setProfileUsername(null)
          setFranchiseId(null)
          setBrowse(null)
          setLibraryOpen(true)
        }}
        onBrowseClick={(mediaType) => {
          setSelectedMediaId(null)
          setProfileUsername(null)
          setFranchiseId(null)
          setLibraryOpen(false)
          setBrowse((current) => ({ mediaType, visit: (current?.visit ?? 0) + 1 }))
        }}
        onSelectMedia={(id) => setSelectedMediaId(id)}
        onSelectFranchise={(id) => {
          setSelectedMediaId(null)
          setFranchiseId(id)
        }}
      />

      <main className="flex-1 overflow-y-auto pt-6">
        <div className="mx-auto w-[92%] pb-6 lg:w-[75%]">
          {resetParams ? (
            <ResetPasswordPage uid={resetParams.uid} token={resetParams.token} onDone={finishReset} />
          ) : isLoading ? (
            <div className="flex min-h-[50vh] items-center justify-center text-sm text-[#7D6149]">
              Ładowanie sesji...
            </div>
          ) : selectedMediaId !== null ? (
            <MediaPage
              mediaId={selectedMediaId}
              onBack={() => setSelectedMediaId(null)}
              onSelectMedia={(id) => setSelectedMediaId(id)}
              onOpenFranchise={(id) => {
                setSelectedMediaId(null)
                setFranchiseId(id)
              }}
            />
          ) : franchiseId !== null ? (
            <FranchisePage
              franchiseId={franchiseId}
              onBack={() => setFranchiseId(null)}
              onSelectMedia={(id) => setSelectedMediaId(id)}
            />
          ) : browse ? (
            <BrowsePage
              key={browse.visit}
              initialMediaType={browse.mediaType}
              onSelectMedia={(id) => setSelectedMediaId(id)}
            />
          ) : shownLibrary ? (
            <LibraryPage onSelectMedia={(id) => setSelectedMediaId(id)} />
          ) : shownProfile ? (
            <ProfilePage
              key={shownProfile}
              username={shownProfile}
              onSelectMedia={(id) => setSelectedMediaId(id)}
            />
          ) : user ? (
            <UserHome onSelectMedia={(id) => setSelectedMediaId(id)} />
          ) : (
            <GuestHome onSelectMedia={(id) => setSelectedMediaId(id)} />
          )}
        </div>
      </main>

      <Footer />
    </div>
  )
}

export const App = () => {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  )
}