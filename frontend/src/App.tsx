import { useEffect, useRef } from 'react'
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
import { NotFoundPage } from '@/components/layout/NotFoundPage'
import { MouseLoader } from '@/components/layout/MouseLoader'
import { goBack, navigate, paths, useRoute, type Route } from '@/router'

// Profiles, the library and the social pages are for logged-in users only.
const MEMBERS_ONLY: Route['name'][] = ['library', 'profile', 'inbox', 'friends', 'community', 'universe']

const AppContent = () => {
  const { user, isLoading } = useAuth()
  const { route, visit } = useRoute()

  // A guest on a members-only address goes to the home page.
  const blocked = !isLoading && !user && MEMBERS_ONLY.includes(route.name)
  // Your own library on your profile is just your library.
  const ownProfileLibrary = route.name === 'profile' && route.library && user?.username === route.username
  useEffect(() => {
    if (blocked) navigate(paths.home(), { replace: true })
    else if (ownProfileLibrary) navigate(paths.library(), { replace: true })
  }, [blocked, ownProfileLibrary])

  // When someone logs out (or the session ends), the page they had open must not come back for
  // the next account: a profile would show the previous user. A guest who logs in keeps the page.
  const currentId = user?.id ?? null
  const previousId = useRef(currentId)
  useEffect(() => {
    if (previousId.current !== null && previousId.current !== currentId) navigate(paths.home(), { replace: true })
    previousId.current = currentId
  }, [currentId])

  const openWork = (id: number) => navigate(paths.work(id))
  const openProfile = (username: string) => navigate(paths.profile(username))
  const openLibrary = (status: Parameters<typeof paths.library>[0] = null) => navigate(paths.library(status))
  const openFranchise = (id: number) => navigate(paths.franchise(id))
  const openUniverse = (name: string) => navigate(paths.universe(name))
  const goHome = () => navigate(paths.home())

  const renderPage = () => {
    if (route.name === 'reset') {
      return (
        <ResetPasswordPage
          uid={route.uid}
          token={route.token}
          onDone={() => navigate(paths.home(), { replace: true })}
        />
      )
    }
    if (isLoading || blocked) {
      return (
        <div className="flex min-h-[50vh] items-center justify-center text-sm text-[#7D6149]">
          <MouseLoader label="Ładowanie sesji..." size={56} />
        </div>
      )
    }

    switch (route.name) {
      case 'home':
        return user ? (
          <UserHome onSelectMedia={openWork} onOpenProfile={openProfile} onOpenLibrary={openLibrary} />
        ) : (
          <GuestHome onSelectMedia={openWork} />
        )
      case 'sources':
        return <DataSourcesPage onBack={() => goBack()} />
      case 'work':
        return (
          <MediaPage
            mediaId={route.id}
            onOpenProfile={openProfile}
            onBack={() => goBack()}
            onHome={goHome}
            onSelectMedia={openWork}
            onOpenFranchise={openFranchise}
            onOpenUniverse={openUniverse}
          />
        )
      case 'universe':
        return <ExternalUniversePage query={route.query} onBack={() => goBack()} onSelectMedia={openWork} />
      case 'franchise':
        return <FranchisePage franchiseId={route.id} onBack={() => goBack()} onSelectMedia={openWork} />
      case 'browse':
        return (
          <BrowsePage
            key={visit}
            initialMediaTypes={route.mediaTypes}
            onSelectMedia={openWork}
            onMediaTypesChange={(mediaTypes) => navigate(paths.browse(mediaTypes), { replace: true })}
          />
        )
      case 'library':
        return (
          <LibraryPage
            key={visit}
            initialStatus={route.status}
            onSelectMedia={openWork}
            onStatusChange={(status) => navigate(paths.library(status), { replace: true })}
          />
        )
      case 'inbox':
        return <InboxPage onSelectMedia={openWork} onOpenProfile={openProfile} />
      case 'friends':
        return <FriendsPage onOpenProfile={openProfile} />
      case 'community':
        return <CommunityPage onOpenProfile={openProfile} />
      case 'profile': {
        const { username } = route
        return (
          <ProfilePage
            key={username}
            username={username}
            onSelectMedia={openWork}
            onUsernameChanged={(name) => navigate(paths.profile(name), { replace: true })}
            showLibrary={route.library}
            onShowLibrary={(show) =>
              show ? navigate(paths.profileLibrary(username)) : goBack(paths.profile(username))
            }
          />
        )
      }
      case 'notFound':
        return <NotFoundPage onHomeClick={goHome} />
    }
  }

  return (
    <div className="flex min-h-screen flex-col overflow-hidden bg-[#FAF6F0] text-[#3B2A1E]">
      <Header
        onHomeClick={goHome}
        onProfileClick={() => user && openProfile(user.username)}
        onLibraryClick={() => openLibrary()}
        onInboxClick={() => navigate(paths.inbox())}
        onFriendsClick={() => navigate(paths.friends())}
        onCommunityClick={() => navigate(paths.community())}
        onBrowseClick={(mediaType) => navigate(paths.browse(mediaType ? [mediaType] : []))}
        onSelectMedia={openWork}
        onSelectFranchise={openFranchise}
        onOpenUniverse={openUniverse}
      />

      <main className="flex-1 overflow-y-auto pt-6">
        <div className="mx-auto w-[92%] pb-6 lg:w-[75%]">{renderPage()}</div>
      </main>

      <Footer onSourcesClick={() => navigate(paths.sources())} />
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
