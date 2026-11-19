import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/components/AppShell'
import { RequireAuth } from '@/components/RequireAuth'
import Landing from '@/pages/Landing'
import Login from '@/pages/Login'
import Register from '@/pages/Register'
import Onboarding from '@/pages/Onboarding'
import Dashboard from '@/pages/Dashboard'
import PriorityInbox from '@/pages/PriorityInbox'
import AllEmails from '@/pages/AllEmails'
import EmailDetail from '@/pages/EmailDetail'
import ReviewQueue from '@/pages/ReviewQueue'
import CategoryView from '@/pages/CategoryView'
import PromotionsView from '@/pages/PromotionsView'
import SecurityView from '@/pages/SecurityView'
import Analytics from '@/pages/Analytics'
import Settings from '@/pages/Settings'
import NotFound from '@/pages/NotFound'
import OAuthCallback from '@/pages/OAuthCallback'

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/oauth/gmail/callback" element={<OAuthCallback />} />
      <Route
        path="/onboarding"
        element={
          <RequireAuth>
            <Onboarding />
          </RequireAuth>
        }
      />

      <Route
        path="/app"
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<Dashboard />} />
        <Route path="priority" element={<PriorityInbox />} />
        <Route path="emails" element={<AllEmails />} />
        <Route path="emails/:id" element={<EmailDetail />} />
        <Route path="review" element={<ReviewQueue />} />
        <Route path="categories/:category" element={<CategoryView />} />
        <Route path="promotions" element={<PromotionsView />} />
        <Route path="security" element={<SecurityView />} />
        <Route path="analytics" element={<Analytics />} />
        <Route path="settings" element={<Settings />} />
      </Route>

      <Route path="/inbox" element={<Navigate to="/app" replace />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
