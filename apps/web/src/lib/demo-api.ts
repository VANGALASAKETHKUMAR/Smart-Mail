import { DEMO_EMAILS, DEMO_ACCOUNT_ID } from './demo-data'
import {
  CATEGORIES,
  isBulkCategory,
  type AIAnalysis,
  type AIStatus,
  type Category,
  type Classification,
  type Email,
  type GmailAccount,
  type Priority,
  type User,
} from './types'
import {
  computeAnalytics,
  summarize,
  type AnalyticsResult,
  type EmailListItem,
  type Paginated,
  type Preferences,
} from './analytics'
import type { DashboardSummary } from './types'

const STORAGE_KEY = 'smartmail.demo.db.v1'

type Verdict = 'correct' | 'incorrect'

interface Override {
  category: Category
  priority: Priority | null
  verdict: Verdict | null
  updatedAt: string
}

interface SyncEvent {
  accountId: string
  at: string
  status: 'success' | 'error' | 'partial'
  message: string
  added: number
}

interface DemoDB {
  version: 1
  session: User | null
  accounts: GmailAccount[]
  overrides: Record<string, Override>
  preferences: Preferences
  syncEvents: SyncEvent[]
}

const DEFAULT_PREFERENCES: Preferences = {
  defaultView: 'priority',
  theme: 'light',
  reviewThreshold: 0.55,
  aiConsent: false,
  notifications: { emailDigest: true, highPriorityPush: true, reviewReminders: true },
  syncIntervalMinutes: 30,
}

function defaultDB(): DemoDB {
  return {
    version: 1,
    session: null,
    accounts: [
      {
        id: DEMO_ACCOUNT_ID,
        provider: 'gmail',
        address: 'demo.student@smartmail.demo',
        status: 'connected',
        grantedScopes: ['https://www.googleapis.com/auth/gmail.readonly'],
        lastSyncedAt: new Date().toISOString(),
        createdAt: new Date().toISOString(),
      },
    ],
    overrides: {},
    preferences: { ...DEFAULT_PREFERENCES },
    syncEvents: [],
  }
}

function load(): DemoDB {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return defaultDB()
    const parsed = JSON.parse(raw) as DemoDB
    if (parsed.version !== 1) return defaultDB()
    return {
      ...defaultDB(),
      ...parsed,
      preferences: { ...DEFAULT_PREFERENCES, ...parsed.preferences },
    }
  } catch {
    return defaultDB()
  }
}

let db: DemoDB = load()

function save(): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(db))
  } catch {
    /* storage unavailable — keep working in memory */
  }
}

function delay<T>(value: T, ms = 120): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), ms))
}

/* -------------------------------------------------------------------------- */
/* Materialization                                                            */
/* -------------------------------------------------------------------------- */

function applyOverride(email: Email): Email {
  const override = db.overrides[email.id]
  if (!override) return email
  const priority = isBulkCategory(override.category) ? null : override.priority
  return {
    ...email,
    classification: {
      ...email.classification,
      category: override.category,
      priority,
      isManualOverride: true,
      feedbackVerdict: override.verdict,
      needsReview: false,
    },
  }
}

function accountConnected(): boolean {
  return db.accounts.some((a) => a.status === 'connected')
}

function allEmails(): Email[] {
  if (!accountConnected()) return []
  const connected = new Set(db.accounts.filter((a) => a.status === 'connected').map((a) => a.id))
  return DEMO_EMAILS.filter((e) => connected.has(e.accountId)).map(applyOverride)
}

function toListItem(email: Email): EmailListItem {
  const { body: _body, ...rest } = email
  return rest
}

/* -------------------------------------------------------------------------- */
/* Queries                                                                    */
/* -------------------------------------------------------------------------- */

export interface EmailQuery {
  search?: string
  category?: Category | 'all'
  priority?: Priority | 'N/A' | 'all'
  reviewOnly?: boolean
  unreadOnly?: boolean
  sender?: string
  dateFrom?: string
  dateTo?: string
  sort?: 'newest' | 'oldest' | 'priority' | 'confidence'
  page?: number
  pageSize?: number
}

const PRIORITY_ORDER: Record<Priority, number> = { RED: 0, YELLOW: 1, GREEN: 2 }

export function applyQuery(emails: Email[], query: EmailQuery = {}): EmailListItem[] {
  const search = query.search?.trim().toLowerCase() ?? ''
  let result = emails.filter((email) => {
    if (search) {
      const hay = `${email.subject} ${email.from.name} ${email.from.address} ${email.snippet}`.toLowerCase()
      if (!hay.includes(search)) return false
    }
    if (query.category && query.category !== 'all' && email.classification.category !== query.category) return false
    if (query.priority && query.priority !== 'all') {
      if (query.priority === 'N/A') {
        if (email.classification.priority !== null) return false
      } else if (email.classification.priority !== query.priority) return false
    }
    if (query.reviewOnly && !email.classification.needsReview) return false
    if (query.unreadOnly && !email.isUnread) return false
    if (query.sender && !email.from.address.toLowerCase().includes(query.sender.toLowerCase()) && !email.from.name.toLowerCase().includes(query.sender.toLowerCase())) return false
    if (query.dateFrom && email.receivedAt.slice(0, 10) < query.dateFrom) return false
    if (query.dateTo && email.receivedAt.slice(0, 10) > query.dateTo) return false
    return true
  })

  const sort = query.sort ?? 'newest'
  result = [...result].sort((a, b) => {
    switch (sort) {
      case 'oldest':
        return a.receivedAt.localeCompare(b.receivedAt)
      case 'confidence':
        return b.classification.confidence - a.classification.confidence
      case 'priority': {
        const ap = a.classification.priority ? PRIORITY_ORDER[a.classification.priority] : 3
        const bp = b.classification.priority ? PRIORITY_ORDER[b.classification.priority] : 3
        if (ap !== bp) return ap - bp
        return b.receivedAt.localeCompare(a.receivedAt)
      }
      case 'newest':
      default:
        return b.receivedAt.localeCompare(a.receivedAt)
    }
  })

  return result.map(toListItem)
}

function paginate<T>(items: T[], page: number, pageSize: number): Paginated<T> {
  const total = items.length
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const safePage = Math.min(Math.max(1, page), totalPages)
  const start = (safePage - 1) * pageSize
  return { items: items.slice(start, start + pageSize), total, page: safePage, pageSize, totalPages }
}

/* -------------------------------------------------------------------------- */
/* Public API                                                                 */
/* -------------------------------------------------------------------------- */

export const demoApi = {
  /* ---- auth ---- */
  getSession: (): Promise<User | null> => delay(db.session ? { ...db.session } : null, 30),

  login: (email: string, password: string): Promise<User> => {
    if (!email.includes('@') || password.length < 6) {
      return Promise.reject(new Error('Enter a valid email and a password of at least 6 characters.'))
    }
    const user: User = { id: 'u-local', displayName: email.split('@')[0] ?? 'Demo User', email, authProvider: 'password', isDemo: true }
    db.session = user
    save()
    return delay(user)
  },

  register: (displayName: string, email: string, password: string): Promise<User> => {
    if (!email.includes('@')) return Promise.reject(new Error('Enter a valid email address.'))
    const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((pattern) => pattern.test(password)).length
    if (password.length < 10 || classes < 3) {
      return Promise.reject(
        new Error('Password must be at least 10 characters with three of: uppercase, lowercase, number, symbol.'),
      )
    }
    const user: User = { id: 'u-local', displayName: displayName || 'Demo User', email, authProvider: 'password', isDemo: true }
    db.session = user
    save()
    return delay(user)
  },

  loginWithGoogle: (): Promise<User> => {
    const user: User = { id: 'u-google', displayName: 'Demo Student', email: 'demo.student@smartmail.demo', authProvider: 'google', isDemo: true }
    db.session = user
    save()
    return delay(user)
  },

  logout: (): Promise<void> => {
    db.session = null
    save()
    return delay(undefined, 40)
  },

  /* ---- emails ---- */
  listEmails: (query: EmailQuery = {}): Promise<Paginated<EmailListItem>> => {
    const items = applyQuery(allEmails(), query)
    return delay(paginate(items, query.page ?? 1, query.pageSize ?? 15))
  },

  getEmail: (id: string): Promise<Email | null> => {
    const email = allEmails().find((e) => e.id === id)
    return delay(email ? { ...email } : null)
  },

  listEmailsForCategory: (categories: Category[], query: EmailQuery = {}): Promise<Paginated<EmailListItem>> => {
    const items = applyQuery(allEmails().filter((e) => categories.includes(e.classification.category)), query)
    return delay(paginate(items, query.page ?? 1, query.pageSize ?? 15))
  },

  updateClassification: (
    id: string,
    patch: { category?: Category; priority?: Priority | null; verdict?: Verdict },
  ): Promise<Classification> => {
    const email = allEmails().find((e) => e.id === id)
    if (!email) return Promise.reject(new Error('Email not found'))
    const category = patch.category ?? email.classification.category
    if (!CATEGORIES.includes(category)) return Promise.reject(new Error('Invalid category'))
    const priority = isBulkCategory(category) ? null : (patch.priority ?? email.classification.priority)
    const prev = db.overrides[id]
    db.overrides[id] = {
      category,
      priority,
      verdict: patch.verdict ?? prev?.verdict ?? null,
      updatedAt: new Date().toISOString(),
    }
    save()
    const updated = applyOverride(email).classification
    return delay(updated)
  },

  submitFeedback: (id: string, verdict: Verdict): Promise<Classification> => {
    const email = allEmails().find((e) => e.id === id)
    if (!email) return Promise.reject(new Error('Email not found'))
    db.overrides[id] = {
      category: email.classification.category,
      priority: email.classification.priority,
      verdict,
      updatedAt: new Date().toISOString(),
    }
    save()
    return delay(applyOverride(email).classification)
  },

  reclassifyEmail: (id: string): Promise<Classification> => {
    const email = allEmails().find((e) => e.id === id)
    if (!email) return Promise.reject(new Error('Email not found'))
    return delay(applyOverride(email).classification)
  },

  resetDemoData: (): Promise<void> => {
    db.overrides = {}
    save()
    return delay(undefined, 60)
  },

  /* ---- dashboard / analytics ---- */
  getSummary: (): Promise<DashboardSummary> => delay(summarize(allEmails())),

  getAnalytics: (): Promise<AnalyticsResult> => {
    const corrections = Object.values(db.overrides).filter((o) => o.verdict === 'incorrect').length
    return delay(computeAnalytics(allEmails(), corrections))
  },

  /* ---- preferences ---- */
  getPreferences: (): Promise<Preferences> => delay({ ...db.preferences, notifications: { ...db.preferences.notifications } }),

  updatePreferences: (patch: Partial<Preferences>): Promise<Preferences> => {
    db.preferences = {
      ...db.preferences,
      ...patch,
      notifications: { ...db.preferences.notifications, ...(patch.notifications ?? {}) },
    }
    save()
    return delay(db.preferences)
  },

  /* ---- ai ---- */
  getAiStatus: (): Promise<AIStatus> =>
    delay({
      enabled: false,
      provider: null,
      consentRequired: true,
      consentVersion: '1.0',
      consented: db.preferences.aiConsent,
      strictSchemaValidation: true,
      metadataOnly: true,
      rulesAuthoritative: true,
    }),

  analyzeEmailWithAi: (_id: string): Promise<AIAnalysis> =>
    Promise.reject(new Error('AI analysis is not enabled in demo mode')),

  /* ---- accounts ---- */
  listAccounts: (): Promise<GmailAccount[]> => delay(db.accounts.map((a) => ({ ...a, grantedScopes: [...a.grantedScopes] }))),

  connectGmail: (): Promise<GmailAccount> => {
    const existing = db.accounts.find((a) => a.id === DEMO_ACCOUNT_ID)
    if (existing) {
      existing.status = 'connected'
      existing.lastSyncedAt = new Date().toISOString()
      save()
      return delay({ ...existing, grantedScopes: [...existing.grantedScopes] })
    }
    const account: GmailAccount = {
      id: DEMO_ACCOUNT_ID,
      provider: 'gmail',
      address: 'demo.student@smartmail.demo',
      status: 'connected',
      grantedScopes: ['https://www.googleapis.com/auth/gmail.readonly'],
      lastSyncedAt: new Date().toISOString(),
      createdAt: new Date().toISOString(),
    }
    db.accounts.push(account)
    save()
    return delay(account)
  },

  getGmailAuthUrl: (): Promise<{ authorizationUrl: string }> =>
    Promise.reject(new Error('Real Gmail accounts are not available in demo mode')),

  completeGmailOAuth: (_code: string, _state: string): Promise<GmailAccount> =>
    Promise.reject(new Error('Real Gmail accounts are not available in demo mode')),

  disconnectGmail: (accountId: string): Promise<GmailAccount> => {
    const account = db.accounts.find((a) => a.id === accountId)
    if (!account) return Promise.reject(new Error('Account not found'))
    account.status = 'disconnected'
    save()
    return delay({ ...account })
  },

  syncAccount: (
    accountId: string,
  ): Promise<{ added: number; status: 'success' | 'error' | 'partial'; message: string }> => {
    const account = db.accounts.find((a) => a.id === accountId)
    if (!account) return Promise.reject(new Error('Account not found'))
    if (account.status !== 'connected') return Promise.reject(new Error('Connect this account before syncing.'))
    const added = DEMO_EMAILS.filter((e) => !db.overrides[e.id]).length
    account.lastSyncedAt = new Date().toISOString()
    db.syncEvents.unshift({ accountId, at: account.lastSyncedAt, status: 'success', message: 'Sync completed', added: 0 })
    db.syncEvents = db.syncEvents.slice(0, 20)
    save()
    return delay({ added, status: 'success' as const, message: `Checked ${DEMO_EMAILS.length} messages, no new mail.` })
  },

  getSyncEvents: (): Promise<SyncEvent[]> => delay(db.syncEvents.map((e) => ({ ...e }))),

  /* ---- data control ---- */
  exportData: (): Promise<string> => {
    const payload = {
      exportedAt: new Date().toISOString(),
      user: db.session,
      preferences: db.preferences,
      accounts: db.accounts.map((a) => ({ ...a, grantedScopes: [...a.grantedScopes] })),
      emails: allEmails(),
      overrides: db.overrides,
    }
    return delay(JSON.stringify(payload, null, 2))
  },

  deleteAllData: (): Promise<void> => {
    db = defaultDB()
    db.session = null
    save()
    return delay(undefined, 80)
  },
}

export type DemoApi = typeof demoApi
