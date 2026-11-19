import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiMode } from './api'
import { backendApi } from './backend-api'
import { getToken, setToken } from './http'

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('api mode selection', () => {
  it('defaults to demo mode when VITE_API_MODE is unset', () => {
    expect(apiMode).toBe('demo')
  })
})

describe('backend api client', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends the bearer token and serializes query params', async () => {
    setToken('token-123')
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse({ items: [], total: 0, page: 1, pageSize: 15, totalPages: 1 }))
    vi.stubGlobal('fetch', fetchMock)

    await backendApi.listEmails({
      category: 'Work',
      priority: 'RED',
      reviewOnly: true,
      search: 'report',
      page: 2,
      pageSize: 10,
    })

    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect(String(url)).toContain('/emails?')
    expect(String(url)).toContain('category=Work')
    expect(String(url)).toContain('priority=RED')
    expect(String(url)).toContain('reviewOnly=true')
    expect(String(url)).toContain('search=report')
    expect(String(url)).toContain('page=2')
    expect(String(url)).toContain('pageSize=10')
    const headers = init.headers as Headers
    expect(headers.get('Authorization')).toBe('Bearer token-123')
  })

  it('omits the all/N/A sentinel values', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(jsonResponse({ items: [], total: 0, page: 1, pageSize: 15, totalPages: 1 }))
    vi.stubGlobal('fetch', fetchMock)

    await backendApi.listEmails({ category: 'all', priority: 'all' })

    const [url] = fetchMock.mock.calls[0] as [string]
    expect(String(url)).not.toContain('category=')
    expect(String(url)).not.toContain('priority=')
  })

  it('clears the token when the backend returns 401', async () => {
    setToken('expired')
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'Invalid' }, 401)))

    await expect(backendApi.getSummary()).rejects.toThrow('Invalid')
    expect(getToken()).toBeNull()
  })

  it('returns null for a missing email instead of throwing', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'Email not found' }, 404)))
    await expect(backendApi.getEmail('missing')).resolves.toBeNull()
  })

  it('requests a Gmail OAuth authorization URL', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(jsonResponse({ authorizationUrl: 'https://accounts.google.com/...' })),
    )
    const result = await backendApi.getGmailAuthUrl()
    expect(result.authorizationUrl).toContain('accounts.google.com')
  })

  it('completes OAuth and reclassifies an email via the right endpoints', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ id: 'a1', status: 'connected' }))
      .mockResolvedValueOnce(jsonResponse({ id: 'm1', category: 'Academic', priority: 'RED' }))
    vi.stubGlobal('fetch', fetchMock)

    await backendApi.completeGmailOAuth('code-1', 'state-1')
    await backendApi.reclassifyEmail('m1')

    const urls = fetchMock.mock.calls.map((call) => String((call as [string])[0]))
    expect(urls[0]).toContain('/accounts/gmail/callback')
    expect(urls[1]).toContain('/emails/m1/reclassify')
  })

  it('reads AI status and posts a single-email analysis', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        jsonResponse({
          enabled: false,
          provider: null,
          consentRequired: true,
          consentVersion: '1.0',
          consented: false,
          strictSchemaValidation: true,
          metadataOnly: true,
          rulesAuthoritative: true,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({ emailId: 'm1', provider: 'mock', applied: false, consensus: true, needsReview: false }),
      )
    vi.stubGlobal('fetch', fetchMock)

    const status = await backendApi.getAiStatus()
    expect(status.enabled).toBe(false)

    await backendApi.analyzeEmailWithAi('m1')

    const urls = fetchMock.mock.calls.map((call) => String((call as [string])[0]))
    expect(urls[0]).toContain('/ai/status')
    expect(urls[1]).toContain('/emails/m1/ai/analyze')
  })
})
