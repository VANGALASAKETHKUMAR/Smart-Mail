import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import OAuthCallback from '@/pages/OAuthCallback'

const mocks = vi.hoisted(() => ({
  completeGmailOAuth: vi.fn<(code: string, state: string) => Promise<unknown>>(),
}))

vi.mock('@/lib/api', () => ({
  api: { completeGmailOAuth: mocks.completeGmailOAuth },
}))

function renderCallback(initialPath = '/oauth/gmail/callback?code=c1&state=s1') {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <Routes>
        <Route path="/oauth/gmail/callback" element={<OAuthCallback />} />
        <Route path="/app/settings" element={<div>settings route rendered</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('OAuthCallback', () => {
  afterEach(() => {
    vi.clearAllMocks()
  })

  it('forwards the code and state to the backend and navigates to settings', async () => {
    mocks.completeGmailOAuth.mockResolvedValueOnce({ id: 'acct-1' })
    renderCallback()

    await waitFor(() => expect(mocks.completeGmailOAuth).toHaveBeenCalledWith('c1', 's1'))
    await waitFor(() => expect(screen.getByText('settings route rendered')).toBeInTheDocument())
  })

  it('strips the authorization code from the URL immediately', async () => {
    mocks.completeGmailOAuth.mockResolvedValueOnce({ id: 'acct-1' })
    renderCallback()

    await waitFor(() => expect(window.location.search).not.toContain('code'))
    expect(window.location.search).toBe('')
  })

  it('shows an error without calling the API when the response is incomplete', async () => {
    renderCallback('/oauth/gmail/callback')
    expect(await screen.findByText(/incomplete or expired/i)).toBeInTheDocument()
    expect(mocks.completeGmailOAuth).not.toHaveBeenCalled()
  })

  it('surfaces Google denial-of-consent without calling the API', async () => {
    renderCallback('/oauth/gmail/callback?error=access_denied')
    expect(await screen.findByText(/could not authorize the connection/i)).toBeInTheDocument()
    expect(screen.getByText(/access_denied/)).toBeInTheDocument()
    expect(mocks.completeGmailOAuth).not.toHaveBeenCalled()
  })

  it('shows the backend error when code exchange is rejected', async () => {
    mocks.completeGmailOAuth.mockRejectedValueOnce(new Error('Invalid or expired OAuth state'))
    renderCallback()

    expect(await screen.findByText(/invalid or expired oauth state/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /back to settings/i })).toBeInTheDocument()
  })
})