export type Priority = 'RED' | 'YELLOW' | 'GREEN'

export type Category =
  | 'Personal'
  | 'Work'
  | 'Academic'
  | 'Job/Career'
  | 'Finance/Billing'
  | 'Promotions'
  | 'Newsletters'
  | 'Notifications'
  | 'Spam'
  | 'Suspected Phishing'
  | 'Other'

export const CATEGORIES: readonly Category[] = [
  'Personal',
  'Work',
  'Academic',
  'Job/Career',
  'Finance/Billing',
  'Promotions',
  'Newsletters',
  'Notifications',
  'Spam',
  'Suspected Phishing',
  'Other',
] as const

/**
 * Categories that are excluded from normal priority totals. Their priority is
 * `null` ("not applicable"), never `GREEN`.
 */
export const BULK_CATEGORIES: readonly Category[] = [
  'Promotions',
  'Newsletters',
  'Spam',
  'Suspected Phishing',
] as const

export function isBulkCategory(category: Category): boolean {
  return (BULK_CATEGORIES as readonly string[]).includes(category)
}

export interface Classification {
  /** `null` means "not applicable" (bulk categories), never green. */
  priority: Priority | null
  category: Category
  /** 0..1 */
  confidence: number
  explanation: string
  suggestedAction: string
  /** ISO date string only when an explicit, parseable deadline exists. */
  detectedDeadline: string | null
  needsReview: boolean
  classifierVersion: string
  classifiedAt: string
  /** True when a user manually overrode the automated result. */
  isManualOverride?: boolean
  /** The user's verdict on the automated classification, if given. */
  feedbackVerdict?: FeedbackVerdict | null
}

export interface EmailAddress {
  name: string
  address: string
}

export interface Email {
  id: string
  accountId: string
  providerMessageId: string
  threadId: string | null
  from: EmailAddress
  to: EmailAddress[]
  subject: string
  /** Short preview only — full bodies are never persisted. */
  snippet: string
  body: string
  receivedAt: string
  isUnread: boolean
  hasAttachments: boolean
  classification: Classification
}

export interface User {
  id: string
  displayName: string
  email: string
  authProvider: 'password' | 'google'
  isDemo: boolean
}

export interface GmailAccount {
  id: string
  provider: 'gmail'
  address: string
  status: 'connected' | 'disconnected' | 'error' | 'revoked'
  grantedScopes: string[]
  lastSyncedAt: string | null
  createdAt: string
}

export type FeedbackVerdict = 'correct' | 'incorrect'

export interface AIResult {
  category: Category
  priority: Priority | null
  confidence: number
  explanation: string
  suggestedAction: string
  detectedDeadline: string | null
  needsReview: boolean
}

export interface AIStatus {
  enabled: boolean
  provider: string | null
  consentRequired: boolean
  consentVersion: string
  consented: boolean
  strictSchemaValidation: boolean
  metadataOnly: boolean
  rulesAuthoritative: boolean
}

export interface AIAnalysis {
  emailId: string
  provider: string
  provenance: string
  applied: boolean
  consensus: boolean
  needsReview: boolean
  rulesResult: AIResult
  aiResult: AIResult
  recommended: AIResult
  generatedAt: string
}

export interface ClassificationOverride {
  emailId: string
  priority: Priority | null
  category: Category
  verdict: FeedbackVerdict | null
  updatedAt: string
}

export interface DashboardSummary {
  counts: Record<Priority, number>
  notApplicable: number
  needsReview: number
  academic: number
  jobCareer: number
  total: number
  unread: number
  categoryCounts: Record<Category, number>
  upcomingDeadlines: Array<{
    emailId: string
    subject: string
    from: string
    deadline: string
    confidence: number
    category: Category
    priority: Priority | null
  }>
}
