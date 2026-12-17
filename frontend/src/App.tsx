import { useState, useRef } from 'react'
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
import { ExternalUniversePage } from '@/components/franchise/ExternalUniversePage'
import { BrowsePage } from '@/components/browse/BrowsePage'
import { InboxPage } from '@/components/social/InboxPage'
import { FriendsPage } from '@/components/social/FriendsPage'
import { CommunityPage } from '@/components/social/CommunityPage'
import { DataSourcesPage } from '@/components/layout/DataSourcesPage'
import type { MediaType } from '@/api/works'
import type { LibraryStatus } from '@/api/library'
import { MouseLoader } from '@/components/layout/MouseLoader'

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
  // The status section the library opens on; null is the whole library.
  const [libraryStatus, setLibraryStatus] = useState<LibraryStatus | null>(null)
  const [franchiseId, setFranchiseId] = useState<number | null>(null)
  // A universe put together from the internet by its name ("Wiedźmin").
  const [universeQuery, setUniverseQuery] = useState<string | null>(null)
  // The browse page; `visit` remounts it, so a link in the header starts with fresh filters.
  const [browse, setBrowse] = useState<{ mediaType: MediaType | null; visit: number } | null>(null)
  // Counts visits apart from `browse`, which closePages() empties before a new visit is set.
  const browseVisits = useRef(0)
  const [inboxOpen, setInboxOpen] = useState(false)
  const [friendsOpen, setFriendsOpen] = useState(false)
  const [communityOpen, setCommunityOpen] = useState(false)
  // "Źródła danych" (attributions), open to guests too.
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [resetParams, setResetParams] = useState(getResetParams)

  // Profiles and the social pages are for logged-in users only.
  const shownProfile = user ? profileUsername : null
  const shownLibrary = user ? libraryOpen : false
  const shownInbox = user ? inboxOpen : false
  const shownFriends = user ? friendsOpen : false
  const shownCommunity = user ? communityOpen : false

  // Closes every page, so the next one can be opened on its own.
  const closePages = () => {
    setSelectedMediaId(null)
    setProfileUsername(null)
    setLibraryOpen(false)
    setFranchiseId(null)
    setUniverseQuery(null)
    setBrowse(null)
    setInboxOpen(false)
    setFriendsOpen(false)
    setCommunityOpen(false)
    setSourcesOpen(false)
  }

  // When someone logs out (or the session ends), the pages they had open must not come back for
  // the next account: a profile would show the previous user. A guest who logs in keeps the page.
  const [accountId, setAccountId] = useState<number | null>(null)
  const currentId = user?.id ?? null
  if (currentId !== accountId) {
    setAccountId(currentId)
    if (accountId !== null) closePages()
  }

  const openLibrary = (status: LibraryStatus | null = null) => {
    closePages()
    setLibraryStatus(status)
    setLibraryOpen(true)
  }

  const openProfile = (username: string) => {
    closePages()
    setProfileUsername(username)
  }

  const finishReset = () => {
    window.history.replaceState(null, '', '/')
    setResetParams(null)
  }

  return (
    <div className="flex min-h-screen flex-col overflow-hidden bg-[#FAF6F0] text-[#3B2A1E]">
      <Header
        onHomeClick={closePages}
        onProfileClick={() => user && openProfile(user.username)}
        onLibraryClick={() => openLibrary()}
        onInboxClick={() => {
          closePages()
          setInboxOpen(true)
        }}
        onFriendsClick={() => {
          closePages()
          setFriendsOpen(true)
        }}
        onCommunityClick={() => {
          closePages()
          setCommunityOpen(true)
        }}
        onBrowseClick={(mediaType) => {
          closePages()
          browseVisits.current += 1
          setBrowse({ mediaType, visit: browseVisits.current })
        }}
        onSelectMedia={(id) => setSelectedMediaId(id)}
        onSelectFranchise={(id) => {
          setSelectedMediaId(null)
          setFranchiseId(id)
        }}
        onOpenUniverse={(name) => {
          closePages()
          setUniverseQuery(name)
        }}
      />

      <main className="flex-1 overflow-y-auto pt-6">
        <div className="mx-auto w-[92%] pb-6 lg:w-[75%]">
          {resetParams ? (
            <ResetPasswordPage uid={resetParams.uid} token={resetParams.token} onDone={finishReset} />
          ) : isLoading ? (
            <div className="flex min-h-[50vh] items-center justify-center text-sm text-[#7D6149]">
              <MouseLoader label="Ładowanie sesji..." size={56} />
            </div>
          ) : sourcesOpen ? (
            <DataSourcesPage onBack={() => setSourcesOpen(false)} />
          ) : selectedMediaId !== null ? (
            <MediaPage
              mediaId={selectedMediaId}
              onOpenProfile={openProfile}
              onBack={() => setSelectedMediaId(null)}
              onSelectMedia={(id) => setSelectedMediaId(id)}
              onOpenFranchise={(id) => {
                setSelectedMediaId(null)
                setFranchiseId(id)
              }}
              onOpenUniverse={(name) => {
                setSelectedMediaId(null)
                setUniverseQuery(name)
              }}
            />
          ) : universeQuery !== null && user ? (
            <ExternalUniversePage
              query={universeQuery}
              onBack={() => setUniverseQuery(null)}
              onSelectMedia={(id) => setSelectedMediaId(id)}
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
            <LibraryPage
              key={libraryStatus ?? 'all'}
              initialStatus={libraryStatus}
              onSelectMedia={(id) => setSelectedMediaId(id)}
            />
          ) : shownInbox ? (
            <InboxPage onSelectMedia={(id) => setSelectedMediaId(id)} onOpenProfile={openProfile} />
          ) : shownFriends ? (
            <FriendsPage onOpenProfile={openProfile} />
          ) : shownCommunity ? (
            <CommunityPage onOpenProfile={openProfile} />
          ) : shownProfile ? (
            <ProfilePage
              key={shownProfile}
              username={shownProfile}
              onSelectMedia={(id) => setSelectedMediaId(id)}
              onUsernameChanged={setProfileUsername}
            />
          ) : user ? (
            <UserHome
              onSelectMedia={(id) => setSelectedMediaId(id)}
              onOpenProfile={openProfile}
              onOpenLibrary={openLibrary}
            />
          ) : (
            <GuestHome onSelectMedia={(id) => setSelectedMediaId(id)} />
          )}
        </div>
      </main>

      <Footer
        onSourcesClick={() => {
          closePages()
          setSourcesOpen(true)
        }}
      />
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