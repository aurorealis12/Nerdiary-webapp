import { useState } from 'react'
import { AuthProvider, useAuth } from '@/contexts/AuthContext'
import { Header } from '@/components/layout/Header'
import { Footer } from '@/components/layout/Footer'
import { GuestHome } from '@/components/home/GuestHome'
import { UserHome } from '@/components/home/UserHome'
import { MediaPage } from '@/components/media/MediaPage'

const AppContent = () => {
  const { user, isLoading } = useAuth()
  const [selectedMediaId, setSelectedMediaId] = useState<number | null>(null)

  return (
    <div className="flex min-h-screen flex-col overflow-hidden bg-[#FAF6F0] text-[#3B2A1E]">
      <Header onHomeClick={() => setSelectedMediaId(null)} />

      <main className="flex-1 overflow-y-auto pt-6">
        <div className="mx-auto w-[92%] pb-6 lg:w-[75%]">
          {isLoading ? (
            <div className="flex min-h-[50vh] items-center justify-center text-sm text-[#7D6149]">
              Ładowanie sesji...
            </div>
          ) : selectedMediaId !== null ? (
            <MediaPage
              mediaId={selectedMediaId}
              onBack={() => setSelectedMediaId(null)}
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