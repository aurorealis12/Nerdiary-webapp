import { useEffect, useState } from 'react'
import { BookOpen, Film, Gamepad2, Music, Tv, BookMarked, Compass, Flame, Users, LogOut, Library, Mail, Menu, UserRound, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { NavigationMenu, NavigationMenuContent, NavigationMenuItem, NavigationMenuLink, NavigationMenuList, NavigationMenuTrigger, } from '@/components/ui/navigation-menu'
import { useAuth } from '@/contexts/AuthContext'
import { AuthForm } from '@/components/layout/AuthForm'
import { UserAvatar } from '@/components/profile/UserAvatar'
import { SearchBox } from '@/components/layout/SearchBox'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import type { MediaType } from '@/api/works'
import { useSocialCounts } from '@/components/social/useSocialCounts'
import { MOUSE_LOGO } from '@/components/layout/MouseLoader'

// A small number on a header button; "9+" keeps it narrow.
const Badge = ({ count, label }: { count: number; label: string }) =>
  count > 0 ? (
    <>
      <span
        aria-hidden="true"
        className="absolute -top-1 -right-1 min-w-4 rounded-full bg-[#B4532A] px-1 text-center text-[10px] leading-4 font-bold text-[#FAF6F0]"
      >
        {count > 9 ? '9+' : count}
      </span>
      <span className="sr-only">{label}</span>
    </>
  ) : null

// Each one opens the browse page with that type chosen; `null` is the whole catalogue.
const BROWSE_CATEGORIES: { label: string; mediaType: MediaType | null; icon: typeof BookOpen }[] = [
  { label: 'Wszystko', mediaType: null, icon: Compass },
  { label: 'Książki', mediaType: 'book', icon: BookOpen },
  { label: 'Muzyka', mediaType: 'music', icon: Music },
  { label: 'Gry', mediaType: 'game', icon: Gamepad2 },
  { label: 'Filmy', mediaType: 'movie', icon: Film },
  { label: 'Seriale', mediaType: 'series', icon: Tv },
  { label: 'Komiksy', mediaType: 'comic', icon: BookMarked },
]

type CommunityTarget = 'popular' | 'users' | 'friends'

const COMMUNITY_LINKS: { label: string; target: CommunityTarget; icon: typeof BookOpen }[] = [
  { label: 'Popularne wśród społeczności', target: 'popular', icon: Flame },
  { label: 'Użytkownicy', target: 'users', icon: Users },
  { label: 'Twoi znajomi', target: 'friends', icon: UserRound },
]

interface HeaderProps {
  onHomeClick?: () => void;
  onProfileClick?: () => void;
  onLibraryClick?: () => void;
  onInboxClick?: () => void;
  onFriendsClick?: () => void;
  onCommunityClick?: () => void;
  onBrowseClick?: (mediaType: MediaType | null) => void;
  onSelectMedia?: (id: number) => void;
  onSelectFranchise?: (id: number) => void;
  onOpenUniverse?: (name: string) => void;
}

export const Header = ({ onHomeClick, onProfileClick, onLibraryClick, onInboxClick, onFriendsClick, onCommunityClick, onBrowseClick, onSelectMedia, onSelectFranchise, onOpenUniverse }: HeaderProps) => {
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authDefaultTab, setAuthDefaultTab] = useState<"login" | "register">("login");

  // Below the md breakpoint the two drop-down menus are hidden; this panel lists the same links.
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const { user, logout, isLoading } = useAuth();
  const counts = useSocialCounts(Boolean(user));

  useEffect(() => {
    if (!mobileMenuOpen) return
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileMenuOpen(false)
    }
    window.addEventListener('keydown', closeOnEscape)
    return () => window.removeEventListener('keydown', closeOnEscape)
  }, [mobileMenuOpen])

  const openAuthModal = (tab: "login" | "register") => {
    setAuthDefaultTab(tab);
    setAuthModalOpen(true);
  };

  const openCommunity = (target: CommunityTarget) => {
    if (target === 'popular') {
      // The browse page is sorted by popularity when nothing is searched.
      onBrowseClick?.(null);
    } else if (!user) {
      // People and friends are for logged-in users only.
      openAuthModal("login");
    } else if (target === 'users') {
      onCommunityClick?.();
    } else {
      onFriendsClick?.();
    }
  };

  return (
    <header className="sticky top-0 z-30 w-full border-b border-[#DFD3C3] bg-[#F3ECE1]/95 backdrop-blur-sm">
      <div className="mx-auto flex w-[92%] flex-wrap items-center justify-between gap-3 py-3 lg:w-[75%]">
        {/* Left side: logo and search */}
        {/* A minimum width keeps the search box visible: without it the box shrank to nothing and
            slid under the menu; now the menu and the buttons wrap to a second row instead. */}
        <div className="flex min-w-72 flex-1 items-center gap-3">
          <a
            href="/"
            onClick={(event) => {
              event.preventDefault()
              onHomeClick?.()
            }}
            className="flex shrink-0 items-center gap-2.5"
          >
            <img src={MOUSE_LOGO} alt="" aria-hidden="true" className="h-10 w-10 object-contain" />
            <span className="text-xl font-bold text-[#4A3525]">Nerdiary</span>
          </a>

          <SearchBox
            onSelectMedia={(id) => onSelectMedia?.(id)}
            onSelectFranchise={(id) => onSelectFranchise?.(id)}
            onOpenUniverse={(name) => onOpenUniverse?.(name)}
          />
        </div>

        {/* Middle: drop-down menus with the categories */}
        <NavigationMenu className="hidden md:flex">
          <NavigationMenuList className="gap-1">
            {/* Menu: Przeglądaj */}
            <NavigationMenuItem>
              <NavigationMenuTrigger className="h-8 border border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8] hover:text-[#3B2A1E] data-[state=open]:bg-[#E8DEC8]">
                Przeglądaj
              </NavigationMenuTrigger>
              <NavigationMenuContent className="border-[#D5C5B2] bg-[#FAF6F0] p-2">
                <ul className="grid w-64 grid-cols-2 gap-1">
                  {BROWSE_CATEGORIES.map(({ label, mediaType, icon: Icon }) => (
                    <li key={label}>
                      <NavigationMenuLink
                        href="#"
                        onClick={(event) => {
                          event.preventDefault()
                          onBrowseClick?.(mediaType)
                        }}
                        className="flex flex-row items-center gap-2 rounded-md px-3 py-2 text-xs font-medium text-[#3B2A1E] transition-colors hover:bg-[#E8DEC8] hover:text-[#6B4423]"
                      >
                        <Icon className="h-3.5 w-3.5 shrink-0 text-[#6B4423]" />
                        <span>{label}</span>
                      </NavigationMenuLink>
                    </li>
                  ))}
                </ul>
              </NavigationMenuContent>
            </NavigationMenuItem>

            {/* Menu: Społeczność */}
            <NavigationMenuItem>
              <NavigationMenuTrigger className="h-8 border border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8] hover:text-[#3B2A1E] data-[state=open]:bg-[#E8DEC8]">
                Społeczność
              </NavigationMenuTrigger>
              <NavigationMenuContent className="border-[#D5C5B2] bg-[#FAF6F0] p-2">
                <ul className="flex w-60 flex-col gap-1">
                  {COMMUNITY_LINKS.map(({ label, target, icon: Icon }) => (
                    <li key={target}>
                      <NavigationMenuLink
                        href="#"
                        onClick={(event) => {
                          event.preventDefault()
                          openCommunity(target)
                        }}
                        className="flex flex-row items-center gap-2 rounded-md px-3 py-2 text-xs font-medium text-[#3B2A1E] transition-colors hover:bg-[#E8DEC8] hover:text-[#6B4423]"
                      >
                        <Icon className="h-3.5 w-3.5 shrink-0 text-[#6B4423]" />
                        <span>{label}</span>
                      </NavigationMenuLink>
                    </li>
                  ))}
                </ul>
              </NavigationMenuContent>
            </NavigationMenuItem>
          </NavigationMenuList>
        </NavigationMenu>

        {/* Right side: depends on whether the user is logged in */}
        <div className="flex shrink-0 items-center gap-1.5">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setMobileMenuOpen((open) => !open)}
            aria-expanded={mobileMenuOpen}
            aria-controls="mobile-menu"
            className="h-8 gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8] md:hidden"
          >
            {mobileMenuOpen ? <X className="h-3.5 w-3.5" /> : <Menu className="h-3.5 w-3.5" />}
            Menu
          </Button>
          {isLoading ? null : user ? (
            <>
              <Button
                variant="ghost"
                size="sm"
                onClick={onLibraryClick}
                className="h-8 gap-1.5 text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <Library className="h-3.5 w-3.5" />
                Biblioteka
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={onFriendsClick}
                title="Znajomi i zaproszenia"
                className="relative h-8 gap-1.5 text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <UserRound className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Znajomi</span>
                <Badge count={counts.friendRequests} label={`, zaproszenia: ${counts.friendRequests}`} />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={onInboxClick}
                title="Skrzynka z poleceniami"
                className="relative h-8 gap-1.5 text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <Mail className="h-4 w-4" />
                <span className="sr-only">Skrzynka</span>
                <Badge
                  count={counts.unreadRecommendations}
                  label={`, nieprzeczytane: ${counts.unreadRecommendations}`}
                />
              </Button>
              <Button
                variant="ghost"
                size="sm"
                onClick={onProfileClick}
                className="h-8 gap-1.5 text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <UserAvatar username={user.username} avatar={user.avatar} className="h-5 w-5 text-[10px]" />
                {user.username}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={logout}
                className="h-8 gap-1.5 border-[#D5C5B2] bg-[#FAF6F0] text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                <LogOut className="h-3.5 w-3.5" />
                Wyloguj
              </Button>
            </>
          ) : (
            <>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => openAuthModal("login")}
                className="h-8 text-xs font-semibold text-[#4A3525] hover:bg-[#E8DEC8]"
              >
                Zaloguj się
              </Button>
              <Button
                size="sm"
                onClick={() => openAuthModal("register")}
                className="h-8 bg-[#6B4423] text-xs font-semibold text-[#FAF6F0] hover:bg-[#54341A]"
              >
                Zarejestruj się
              </Button>
            </>
          )}
        </div>
      </div>

      {mobileMenuOpen && (
        <nav
          id="mobile-menu"
          aria-label="Menu"
          className="mx-auto grid w-[92%] gap-4 border-t border-[#DFD3C3] py-3 sm:grid-cols-2 md:hidden"
        >
          <div>
            <p className="mb-1 px-3 text-xs font-bold tracking-wide text-[#6B4423] uppercase">Przeglądaj</p>
            <ul className="grid grid-cols-2 gap-1">
              {BROWSE_CATEGORIES.map(({ label, mediaType, icon: Icon }) => (
                <li key={label}>
                  <button
                    type="button"
                    onClick={() => {
                      setMobileMenuOpen(false)
                      onBrowseClick?.(mediaType)
                    }}
                    className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm font-medium text-[#3B2A1E] hover:bg-[#E8DEC8]"
                  >
                    <Icon className="h-4 w-4 shrink-0 text-[#6B4423]" />
                    {label}
                  </button>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <p className="mb-1 px-3 text-xs font-bold tracking-wide text-[#6B4423] uppercase">Społeczność</p>
            <ul className="flex flex-col gap-1">
              {COMMUNITY_LINKS.map(({ label, target, icon: Icon }) => (
                <li key={target}>
                  <button
                    type="button"
                    onClick={() => {
                      setMobileMenuOpen(false)
                      openCommunity(target)
                    }}
                    className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-sm font-medium text-[#3B2A1E] hover:bg-[#E8DEC8]"
                  >
                    <Icon className="h-4 w-4 shrink-0 text-[#6B4423]" />
                    {label}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </nav>
      )}

      {!user && (
        <Dialog open={authModalOpen} onOpenChange={setAuthModalOpen}>
          <DialogContent className="border-none bg-transparent p-0 shadow-none sm:max-w-md">
            <DialogTitle className="sr-only">Logowanie lub rejestracja</DialogTitle>
            <AuthForm defaultTab={authDefaultTab} />
          </DialogContent>
        </Dialog>
      )}
    </header>
  )
}