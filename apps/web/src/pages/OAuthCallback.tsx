import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { AlertTriangle, Loader2 } from 'lucide-react'
import { api } from '@/lib/api'
import { Card } from '@/components/ui'

/**
 * Browser landing page for the Google OAuth redirect.
 *
 * Google sends the authorization code + signed state here as a GET (per
 * `GOOGLE_REDIRECT_URI`, defaulting to this route). The page never touches the
 * code itself except to forward it — immediately and once — to the backend's
 * JSON endpoint, where the exchange happens server-side. The code is stripped
 * from the URL right away so it does not linger in history.
 */
export default function OAuthCallback() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [status, setStatus] = useState<'working' | 'error'>('working')
  const [message, setMessage] = useState('')

  useEffect(() => {
    const code = params.get('code')
    const state = params.get('state')
    // Do not leave the one-time authorization code in the address bar.
    window.history.replaceState({}, document.title, window.location.pathname)

    if (!code || !state) {
      setStatus('error')
      if (params.get('error')) {
        setMessage(`Google could not authorize the connection: ${params.get('error') ?? 'access_denied'}`)
      } else {
        setMessage('The authorization response was incomplete or expired. Please try connecting again.')
      }
      return
    }

    let cancelled = false
    api
      .completeGmailOAuth(code, state)
      .then(() => {
        if (!cancelled) navigate('/app/settings', { replace: true })
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setStatus('error')
        setMessage(error instanceof Error ? error.message : 'Could not finish connecting your Gmail account.')
      })
    return () => {
      cancelled = true
    }
  }, [params, navigate])

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <Card className="w-full max-w-md p-6">
        {status === 'working' ? (
          <div className="flex flex-col items-center gap-3 text-center">
            <Loader2 className="h-6 w-6 animate-spin text-brand-600" aria-hidden />
            <h1 className="text-base font-semibold text-slate-900">Finishing your Gmail connection…</h1>
            <p className="text-sm text-slate-500">Exchanging the authorization code server-side.</p>
          </div>
        ) : (
          <div className="flex flex-col items-center gap-3 text-center">
            <AlertTriangle className="h-6 w-6 text-red-500" aria-hidden />
            <h1 className="text-base font-semibold text-slate-900">Gmail connection failed</h1>
            <p className="text-sm text-slate-600">{message}</p>
            <Link to="/app/settings" className="btn-secondary mt-2">
              Back to settings
            </Link>
          </div>
        )}
      </Card>
    </div>
  )
}