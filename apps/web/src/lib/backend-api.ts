/**
 * Backend-backed implementation of the same interface as the demo API.
 *
 * The FastAPI backend already speaks camelCase JSON matching
 * `apps/web/src/lib/types.ts`, so most calls are thin pass-throughs.
 */
import type {
  AnalyticsResult,
  EmailListItem,
  Paginated,
  Preferences,
} from './analytics'
import type { DemoApi, EmailQuery } from './demo-api'
import { ApiError, getToken, http, setToken } from './http'
import type {
  AIAnalysis,
  AIStatus,
  Category,
  Classification,
  DashboardSummary,
  Email,
  FeedbackVerdict,
  GmailAccount,
  Priority,
  User,
} from './types'

interface SyncEventDto {
  accountId: string
  at: string
  status: 'success' | 'error' | 'partial'
  message: string
  added: number
}

interface TokenResponse {
  accessToken: string
  tokenType: string
  user: User
}

interface SyncResult {
  added: number
  status: 'success' | 'error' | 'partial'
  message: string
}

function emailParams(query: EmailQuery, categories?: Category[]): string {
  const p = new URLSearchParams()
  if (query.search) p.set('search', query.search)
  if (query.category && query.category !== 'all') p.set('category', query.category)
  if (query.priority && query.priority !== 'all') p.set('priority', query.priority)
  if (query.reviewOnly) p.set('reviewOnly', 'true')
  if (query.unreadOnly) p.set('unreadOnly', 'true')
  if (query.sender) p.set('sender', query.sender)
  if (query.dateFrom) p.set('dateFrom', query.dateFrom)
  if (query.dateTo) p.set('dateTo', query.dateTo)
  if (query.sort) p.set('sort', query.sort)
  p.set('page', String(query.page ?? 1))
  p.set('pageSize', String(query.pageSize ?? 15))
  if (categories && categories.length > 0) p.set('categories', categories.join(','))
  return p.toString()
}

export const backendApi: DemoApi = {
  /* ---- auth ---- */
  getSession: async (): Promise<User | null> => {
    if (!getToken()) return null
    try {
      return await http.get<User>('/auth/me')
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null
      throw error
    }
  },

  login: async (email: string, password: string): Promise<User> => {
    const data = await http.post<TokenResponse>('/auth/login', { email, password })
    setToken(data.accessToken)
    return data.user
  },

  register: async (displayName: string, email: string, password: string): Promise<User> => {
    const data = await http.post<TokenResponse>('/auth/register', { displayName, email, password })
    setToken(data.accessToken)
    return data.user
  },

  loginWithGoogle: async (): Promise<User> => {
    const data = await http.post<TokenResponse>('/auth/demo')
    setToken(data.accessToken)
    return data.user
  },

  logout: async (): Promise<void> => {
    try {
      await http.post('/auth/logout')
    } finally {
      setToken(null)
    }
  },

  /* ---- emails ---- */
  listEmails: (query: EmailQuery = {}): Promise<Paginated<EmailListItem>> =>
    http.get(`/emails?${emailParams(query)}`),

  getEmail: async (id: string): Promise<Email | null> => {
    try {
      return await http.get<Email>(`/emails/${id}`)
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null
      throw error
    }
  },

  listEmailsForCategory: (
    categories: Category[],
    query: EmailQuery = {},
  ): Promise<Paginated<EmailListItem>> => http.get(`/emails?${emailParams(query, categories)}`),

  updateClassification: (
    id: string,
    patch: { category?: Category; priority?: Priority | null; verdict?: FeedbackVerdict },
  ): Promise<Classification> => http.patch(`/emails/${id}/classification`, patch),

  submitFeedback: (id: string, verdict: FeedbackVerdict): Promise<Classification> =>
    http.post(`/emails/${id}/feedback`, { verdict }),

  reclassifyEmail: (id: string): Promise<Classification> =>
    http.post(`/emails/${id}/reclassify`),

  resetDemoData: async (): Promise<void> => {
    await http.post('/emails/reset-demo')
  },

  /* ---- dashboard / analytics ---- */
  getSummary: (): Promise<DashboardSummary> => http.get('/analytics/summary'),

  getAnalytics: (): Promise<AnalyticsResult> => http.get('/analytics'),

  /* ---- preferences ---- */
  getPreferences: (): Promise<Preferences> => http.get('/preferences'),

  updatePreferences: (patch: Partial<Preferences>): Promise<Preferences> =>
    http.patch('/preferences', patch),

  /* ---- ai ---- */
  getAiStatus: (): Promise<AIStatus> => http.get('/ai/status'),

  analyzeEmailWithAi: (id: string): Promise<AIAnalysis> =>
    http.post(`/emails/${id}/ai/analyze`),

  /* ---- accounts ---- */
  listAccounts: (): Promise<GmailAccount[]> => http.get('/accounts'),

  connectGmail: (): Promise<GmailAccount> => http.post('/accounts/gmail/connect'),

  getGmailAuthUrl: (): Promise<{ authorizationUrl: string }> =>
    http.post('/accounts/gmail/auth-url'),

  completeGmailOAuth: (code: string, state: string): Promise<GmailAccount> =>
    http.post('/accounts/gmail/callback', { code, state }),

  disconnectGmail: (accountId: string): Promise<GmailAccount> =>
    http.delete(`/accounts/${accountId}`),

  syncAccount: (accountId: string): Promise<SyncResult> =>
    http.post(`/accounts/${accountId}/sync`),

  getSyncEvents: (): Promise<SyncEventDto[]> => http.get('/accounts/sync-events'),

  /* ---- data control ---- */
  exportData: (): Promise<string> => http.getText('/data/export'),

  deleteAllData: async (): Promise<void> => {
    await http.delete('/data')
  },
}
