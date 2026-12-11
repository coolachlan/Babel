import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import '@fontsource/atkinson-hyperlegible/400.css'
import '@fontsource/atkinson-hyperlegible/700.css'
import '@fontsource-variable/fraunces'
import './index.css'
import { Layout } from './components/Layout'
import { ToastProvider } from './components/Toast'
import { SettingsProvider } from './settings'
import { DustyShelfPage } from './pages/DustyShelfPage'
import { HelpDeskPage } from './pages/HelpDeskPage'
import { ItemPage } from './pages/ItemPage'
import { LibraryPage } from './pages/LibraryPage'
import { ReadingRoomPage, ReadingRoomsPage } from './pages/ReadingRoomsPage'
import { ReturnsCartPage } from './pages/ReturnsCartPage'
import { SettingsPage } from './pages/SettingsPage'
import { ShelfPage, ShelvesPage } from './pages/ShelvesPage'
import { StarMapPage } from './pages/StarMapPage'

const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 10_000, retry: 1 } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <SettingsProvider>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <BrowserRouter>
            <Routes>
              <Route element={<Layout />}>
                <Route index element={<LibraryPage />} />
                <Route path="help-desk" element={<HelpDeskPage />} />
                <Route path="returns" element={<ReturnsCartPage />} />
                <Route path="shelves" element={<ShelvesPage />} />
                <Route path="shelves/:id" element={<ShelfPage />} />
                <Route path="reading-rooms" element={<ReadingRoomsPage />} />
                <Route path="reading-rooms/:id" element={<ReadingRoomPage />} />
                <Route path="star-map" element={<StarMapPage />} />
                <Route path="dusty-shelf" element={<DustyShelfPage />} />
                <Route path="item/:id" element={<ItemPage />} />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
            </Routes>
          </BrowserRouter>
        </ToastProvider>
      </QueryClientProvider>
    </SettingsProvider>
  </StrictMode>,
)
