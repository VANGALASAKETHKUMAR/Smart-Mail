import type { Category, Classification, Priority } from './types'
import { isBulkCategory } from './types'
import { daysUntil } from './utils'

export const CLASSIFIER_VERSION = 'rules-1.0.0'
export const REVIEW_THRESHOLD = 0.55

export interface RuleInput {
  from: { name: string; address: string }
  to: { name: string; address: string }[]
  subject: string
  snippet?: string
  body: string
  receivedAt: string
  hasAttachments?: boolean
}

interface DeadlineResult {
  iso: string | null
  ambiguous: boolean
  text: string | null
}

/* -------------------------------------------------------------------------- */
/* Signal vocabulary                                                          */
/* -------------------------------------------------------------------------- */

const FREE_EMAIL_DOMAINS = new Set([
  'gmail.com',
  'googlemail.com',
  'yahoo.com',
  'yahoo.co.in',
  'outlook.com',
  'hotmail.com',
  'live.com',
  'icloud.com',
  'proton.me',
  'protonmail.com',
  'rediffmail.com',
])

const ACADEMIC_DOMAIN_PARTS = ['.edu', '.ac.', '.university', '.college', 'university.', 'college.']
const SUSPICIOUS_TLDS = ['.info', '.xyz', '.top', '.ru', '.tk', '.gq', '.cf', '.ml', '.buzz', '.click', '.link', '.country']

const BRANDS: Record<string, string> = {
  paypal: 'paypal.com',
  google: 'google.com',
  gmail: 'google.com',
  microsoft: 'microsoft.com',
  outlook: 'microsoft.com',
  apple: 'apple.com',
  icloud: 'apple.com',
  amazon: 'amazon.com',
  netflix: 'netflix.com',
  instagram: 'instagram.com',
  facebook: 'facebook.com',
  whatsapp: 'whatsapp.com',
  linkedin: 'linkedin.com',
  steam: 'steampowered.com',
  sbi: 'onlinesbi.sbi',
  hdfc: 'hdfcbank.com',
  icici: 'icicibank.com',
  axis: 'axisbank.com',
}

const CREDENTIAL_TERMS = [
  'verify your account',
  'confirm your password',
  'update your password',
  'sign in to confirm',
  'login to verify',
  'confirm your identity',
  'validate your account',
  'account has been suspended',
  'account will be suspended',
  'unauthorized login',
  'unusual sign-in',
  'reactivate your account',
  'confirm your card',
  'update your billing',
  'enter your password',
  'provide your otp',
  'share your otp',
  'credit card details',
  'social security number',
  'click the link below to verify',
]

const URGENCY_TERMS = [
  'immediately',
  'urgent',
  'within 24 hours',
  'within 24hrs',
  'final notice',
  'act now',
  'expires today',
  'last warning',
  'suspended',
  'locked',
  'failure to',
]

const PAYMENT_REQUEST_TERMS = [
  'wire transfer',
  'gift card',
  'bitcoin',
  'crypto payment',
  'pay a fee',
  'processing fee',
  'release your package',
  'customs fee',
  'small fee',
]

const SPAM_TERMS = [
  'you have won',
  'congratulations you',
  'claim your prize',
  'you are a winner',
  'free money',
  'no credit check',
  'earn extra cash',
  'earn money from home',
  'risk free',
  'click to claim',
  'cash prize',
  'lucky winner',
  'guaranteed loan',
  'pre-approved',
  'miracle',
  'penny stock',
  'double your income',
]

const NEWSLETTER_TERMS = ['newsletter', 'weekly digest', 'digest', 'roundup', 'bulletin', 'weekly update', 'issue #']

const PROMO_TERMS = [
  'sale',
  '% off',
  'percent off',
  'discount',
  'coupon',
  'deal',
  'limited time',
  'shop now',
  'buy now',
  'free shipping',
  'exclusive offer',
  'save up to',
  'clearance',
  'black friday',
  'promo code',
  'best price',
  'flash sale',
  'new arrival',
]

const ACADEMIC_TERMS = [
  'assignment',
  'submission',
  'deadline',
  'exam',
  'examination',
  'quiz',
  'grade',
  'grades',
  'professor',
  'lecture',
  'semester',
  'course',
  'syllabus',
  'viva',
  'thesis',
  'internal assessment',
  'marks',
  'faculty',
]

const JOB_TERMS = [
  'interview',
  'recruiter',
  'hiring',
  'opportunity',
  'candidate',
  'your application',
  'job',
  'role',
  'position',
  'offer letter',
  'hr team',
  'talent',
  'shortlisted',
  'screening',
  'resume',
  'cv',
]

const FINANCE_TERMS = [
  'statement',
  'invoice',
  'payment',
  'due',
  'transaction',
  'bank',
  'credit card',
  'debited',
  'credited',
  'balance',
  'emi',
  'bill',
  'refund',
  'subscription renewal',
  'minimum due',
]

const WORK_TERMS = [
  'meeting',
  'project',
  'deadline',
  'sprint',
  'standup',
  'stand-up',
  'client',
  'report',
  'pending',
  'deliverable',
  'review',
  'schedule',
]

const TRANSACTIONAL_TERMS = [
  'your order',
  'order shipped',
  'your receipt',
  'verification code',
  'your code is',
  'one-time password',
  'password reset',
  'has been shipped',
  'delivered',
  'payment received',
  'booking confirmed',
  'appointment confirmed',
  'login alert',
  'security alert',
  'delivery status',
  'your ticket',
  'order confirmation',
]

const AUTOMATED_SENDER_PARTS = [
  'no-reply',
  'noreply',
  'no_reply',
  'donotreply',
  'do-not-reply',
  'notifications',
  'notification',
  'alerts',
  'alert',
  'notify',
  'mailer',
  'receipts',
  'billing',
  'support',
  'accounts',
  'news',
]

const AMBIGUOUS_DEADLINE_PHRASES = ['end of the month', 'end of month', 'next week', 'sometime', 'soon', 'in the coming days', 'asap']

/* -------------------------------------------------------------------------- */
/* Helpers                                                                    */
/* -------------------------------------------------------------------------- */

function normalize(text: string): string {
  return text.toLowerCase().replace(/\s+/g, ' ').trim()
}

function domainOf(address: string): string {
  const at = address.lastIndexOf('@')
  return at === -1 ? '' : address.slice(at + 1).toLowerCase()
}

function countMatches(haystack: string, needles: readonly string[]): number {
  let count = 0
  for (const needle of needles) {
    if (haystack.includes(needle)) count += 1
  }
  return count
}

function firstMatch(haystack: string, needles: readonly string[]): string | null {
  for (const needle of needles) {
    if (haystack.includes(needle)) return needle
  }
  return null
}

function isAcademicDomain(domain: string): boolean {
  return ACADEMIC_DOMAIN_PARTS.some((part) => domain.includes(part))
}

function isSuspiciousDomain(domain: string): boolean {
  return SUSPICIOUS_TLDS.some((tld) => domain.endsWith(tld))
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

function iso(date: Date): string {
  return date.toISOString().slice(0, 10)
}

function addDays(base: Date, days: number): Date {
  const d = new Date(base.getTime())
  d.setUTCDate(d.getUTCDate() + days)
  return d
}

const MONTHS: Record<string, number> = {
  jan: 0, january: 0, feb: 1, february: 1, mar: 2, march: 2, apr: 3, april: 3,
  may: 4, jun: 5, june: 5, jul: 6, july: 6, aug: 7, august: 7, sep: 8, sept: 8,
  september: 8, oct: 9, october: 9, nov: 10, november: 10, dec: 11, december: 11,
}

/**
 * Attempts to resolve an explicit deadline. Ambiguous phrasing is reported but
 * never turned into a fabricated date.
 */
export function detectDeadline(text: string, receivedAt: string): DeadlineResult {
  const hay = normalize(text)
  const base = new Date(receivedAt)

  const amb = firstMatch(hay, AMBIGUOUS_DEADLINE_PHRASES)
  if (amb) {
    return { iso: null, ambiguous: true, text: amb }
  }

  const isoMatch = hay.match(/\b(\d{4})-(\d{2})-(\d{2})\b/)
  if (isoMatch && isoMatch[1] && isoMatch[2] && isoMatch[3]) {
    return { iso: `${isoMatch[1]}-${isoMatch[2]}-${isoMatch[3]}`, ambiguous: false, text: isoMatch[0] }
  }

  const dmyMatch = hay.match(/\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b/)
  if (dmyMatch && dmyMatch[1] && dmyMatch[2] && dmyMatch[3]) {
    const day = Number(dmyMatch[1])
    const month = Number(dmyMatch[2])
    const year = Number(dmyMatch[3])
    if (month >= 1 && month <= 12 && day >= 1 && day <= 31) {
      const d = new Date(Date.UTC(year, month - 1, day))
      return { iso: iso(d), ambiguous: false, text: dmyMatch[0] }
    }
  }

  const monthName = hay.match(
    /\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?\s*(\d{4})?\b/,
  )
  if (monthName && monthName[1] && monthName[2]) {
    const day = Number(monthName[1])
    const month = MONTHS[monthName[2]]
    const year = monthName[3] ? Number(monthName[3]) : base.getUTCFullYear()
    if (month !== undefined) {
      return { iso: iso(new Date(Date.UTC(year, month, day))), ambiguous: false, text: monthName[0] }
    }
  }

  const monthFirst = hay.match(
    /\b(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?\b/,
  )
  if (monthFirst && monthFirst[1] && monthFirst[2]) {
    const month = MONTHS[monthFirst[1]]
    const day = Number(monthFirst[2])
    const year = monthFirst[3] ? Number(monthFirst[3]) : base.getUTCFullYear()
    if (month !== undefined) {
      return { iso: iso(new Date(Date.UTC(year, month, day))), ambiguous: false, text: monthFirst[0] }
    }
  }

  const relative = hay.match(/\b(?:in|within)\s+(\d{1,2})\s*(hours?|hrs?|days?|weeks?)\b/)
  if (relative && relative[1] && relative[2]) {
    const amount = Number(relative[1])
    const unit = relative[2]
    const days = unit.startsWith('hour') || unit.startsWith('hr') ? Math.ceil(amount / 24) : unit.startsWith('week') ? amount * 7 : amount
    return { iso: iso(addDays(base, days)), ambiguous: false, text: relative[0] }
  }

  if (/\btomorrow\b/.test(hay)) return { iso: iso(addDays(base, 1)), ambiguous: false, text: 'tomorrow' }
  if (/\btoday\b/.test(hay)) return { iso: iso(base), ambiguous: false, text: 'today' }

  return { iso: null, ambiguous: false, text: null }
}

/* -------------------------------------------------------------------------- */
/* Result builder                                                             */
/* -------------------------------------------------------------------------- */

interface ClassificationDraft {
  category: Category
  priority: Priority | null
  confidence: number
  explanation: string
  suggestedAction: string
  deadline: string | null
  needsReview: boolean
}

function finalize(draft: ClassificationDraft, classifiedAt: string): Classification {
  const priority = isBulkCategory(draft.category) ? null : draft.priority
  const needsReview = draft.needsReview || draft.confidence < REVIEW_THRESHOLD
  return {
    priority,
    category: draft.category,
    confidence: clamp(Math.round(draft.confidence * 100) / 100, 0, 1),
    explanation: draft.explanation,
    suggestedAction: draft.suggestedAction,
    detectedDeadline: draft.deadline,
    needsReview,
    classifierVersion: CLASSIFIER_VERSION,
    classifiedAt,
  }
}

function priorityFromDeadline(deadline: string | null, receivedAt: string, redDays: number, yellowDays: number, fallback: Priority): Priority {
  if (!deadline) return fallback
  const d = daysUntil(deadline, new Date(receivedAt))
  if (Number.isNaN(d)) return fallback
  if (d < 0) return fallback
  if (d <= redDays) return 'RED'
  if (d <= yellowDays) return 'YELLOW'
  return fallback
}

/* -------------------------------------------------------------------------- */
/* Detectors                                                                  */
/* -------------------------------------------------------------------------- */

function detectPhishing(_input: RuleInput, hay: string, domain: string, displayName: string): ClassificationDraft | null {
  const display = normalize(displayName)
  const officialDomain = Object.entries(BRANDS).find(([brand]) => display.includes(brand) || hay.includes(brand))
  const brand = officialDomain?.[0]
  const official = officialDomain?.[1]

  const impersonatesBrand = Boolean(brand && official && !domain.endsWith(official))
  const freeMailImpersonation = Boolean(brand && FREE_EMAIL_DOMAINS.has(domain))
  const lookalike = Boolean(brand && domain.includes(brand)) || /\b(secure|verify|account|login|update|support|billing)[-.]/.test(domain)
  const suspiciousTld = isSuspiciousDomain(domain)

  const credential = countMatches(hay, CREDENTIAL_TERMS)
  const urgency = countMatches(hay, URGENCY_TERMS)
  const payment = countMatches(hay, PAYMENT_REQUEST_TERMS)
  const genericGreeting = /\b(dear (customer|user|sir|madam|member|account holder|valued))\b/.test(hay)

  let domainScore = 0
  if (impersonatesBrand || freeMailImpersonation) domainScore += 0.45
  if (suspiciousTld) domainScore += 0.2
  if (lookalike) domainScore += 0.2

  let contentScore = 0
  if (credential >= 1) contentScore += 0.3
  if (credential >= 2) contentScore += 0.15
  if (urgency >= 1 && credential >= 1) contentScore += 0.15
  if (payment >= 1) contentScore += 0.3
  if (genericGreeting) contentScore += 0.1

  const score = clamp(domainScore + contentScore, 0, 1)
  if (score < 0.45) return null

  const evidence: string[] = []
  if (impersonatesBrand) evidence.push(`sender claims to be "${brand}" but the domain "${domain}" is not the official ${official}`)
  if (freeMailImpersonation) evidence.push(`brand "${brand}" is sent from a free email address`)
  if (suspiciousTld) evidence.push(`unusual sender domain ending`)
  if (credential >= 1) evidence.push('asks you to verify credentials or account details')
  if (payment >= 1) evidence.push('requests payment outside a normal channel')
  if (urgency >= 1) evidence.push('uses pressure/urgency language')

  const strong = score >= 0.65
  return {
    category: 'Suspected Phishing',
    priority: null,
    confidence: strong ? clamp(0.6 + score * 0.35, 0, 0.92) : 0.5,
    explanation: `Potential phishing: ${evidence.join('; ')}.`,
    suggestedAction: 'Do not click links or enter credentials. Verify the sender through an official channel before acting.',
    deadline: null,
    needsReview: !strong,
  }
}

function detectAcademic(input: RuleInput, hay: string, domain: string): ClassificationDraft | null {
  const academicDomain = isAcademicDomain(domain)
  const matches = countMatches(hay, ACADEMIC_TERMS)
  if (matches < (academicDomain ? 1 : 2)) return null

  const dl = detectDeadline(`${input.subject} ${input.body}`, input.receivedAt)
  const priority = priorityFromDeadline(dl.iso, input.receivedAt, 3, 7, 'GREEN')
  const confidence = clamp(0.6 + (academicDomain ? 0.15 : 0) + Math.min(matches, 3) * 0.05 + (dl.iso ? 0.05 : 0), 0, 0.95)

  return {
    category: 'Academic',
    priority,
    confidence,
    explanation: academicDomain
      ? `Academic email from an institutional domain${dl.iso ? ` with a deadline around ${dl.iso}` : ''}.`
      : `Mentions academic terms (${matches} signals)${dl.iso ? ` and a deadline around ${dl.iso}` : ''}.`,
    suggestedAction:
      priority === 'RED'
        ? 'Act before the deadline — review requirements and submit early.'
        : priority === 'YELLOW'
          ? 'Add to your plan and prepare for this academic item.'
          : 'No immediate action needed; keep for reference.',
    deadline: dl.iso,
    needsReview: dl.ambiguous,
  }
}

function detectJob(input: RuleInput, hay: string): ClassificationDraft | null {
  const matches = countMatches(hay, JOB_TERMS)
  if (matches < 1) return null
  const hasInterview = /interview/.test(hay)
  const hasOffer = /offer letter|we are pleased to offer|job offer/.test(hay)
  const isRecruiter = /recruiter|talent|hiring|opportunity|shortlisted|screening/.test(hay)
  const isApplication = /your application|application status|candidate|resume|cv/.test(hay)
  const isRejection = /not be moving forward|not shortlisted|not selected|unfortunately|other candidates|position has been filled/.test(hay)

  if (!hasInterview && !hasOffer && !isRecruiter && !isApplication) return null

  const dl = detectDeadline(`${input.subject} ${input.body}`, input.receivedAt)
  let priority: Priority = 'GREEN'
  let action = 'No immediate action needed.'
  let explanation = ''

  if (isRejection) {
    priority = 'GREEN'
    action = 'No action required. Keep for your records.'
    explanation = 'Application status update (not selected).'
  } else if (hasOffer) {
    priority = 'RED'
    action = 'Review the offer details and respond within the stated window.'
    explanation = 'Contains a job offer, which usually requires a time-bound response.'
  } else if (hasInterview) {
    if (dl.iso) {
      const d = daysUntil(dl.iso, new Date(input.receivedAt))
      priority = d >= 0 && d <= 7 ? 'RED' : 'YELLOW'
      action = 'Confirm the interview and prepare; check the scheduled date and time.'
      explanation = `Interview invitation with a scheduled date (${dl.iso}).`
    } else {
      priority = 'YELLOW'
      action = 'Reply to schedule the interview and propose available slots.'
      explanation = 'Interview-related message without a confirmed date.'
    }
  } else if (isRecruiter) {
    priority = 'YELLOW'
    action = 'Review the role and decide whether to respond to the recruiter.'
    explanation = 'Recruiter outreach about a potential opportunity.'
  } else {
    priority = 'GREEN'
    action = 'Note the application status; no action required unless asked.'
    explanation = 'Job application status update.'
  }

  const confidence = clamp(0.6 + (dl.iso ? 0.15 : 0) + Math.min(matches, 3) * 0.06, 0, 0.92)
  return {
    category: 'Job/Career',
    priority,
    confidence,
    explanation,
    suggestedAction: action,
    deadline: dl.iso,
    needsReview: dl.ambiguous,
  }
}

function detectFinance(input: RuleInput, hay: string, domain: string): ClassificationDraft | null {
  const matches = countMatches(hay, FINANCE_TERMS)
  const looksLikeBank = /bank|statement|invoice|billing|payment/.test(domain) || /bank|statement|invoice/.test(hay)
  if (matches < 2 && !looksLikeBank) return null

  const dl = detectDeadline(`${input.subject} ${input.body}`, input.receivedAt)
  const noAction = /no action (is )?required/.test(hay)
  const urgentFailure = /declined|failed|payment failed/.test(hay)
  const actionRequired =
    !noAction &&
    /action required|payment due|amount due|minimum due|overdue|failed|declined/.test(hay)
  const priority = urgentFailure
    ? 'RED'
    : actionRequired
      ? priorityFromDeadline(dl.iso, input.receivedAt, 3, 7, 'YELLOW')
      : priorityFromDeadline(dl.iso, input.receivedAt, 3, 7, 'GREEN')

  return {
    category: 'Finance/Billing',
    priority,
    confidence: clamp(0.6 + Math.min(matches, 3) * 0.06 + (dl.iso ? 0.1 : 0) + (actionRequired ? 0.1 : 0), 0, 0.93),
    explanation: actionRequired || urgentFailure
      ? `Financial message requesting action${dl.iso ? ` with a due date around ${dl.iso}` : ''}.`
      : `Routine financial/statement message${dl.iso ? ` referencing ${dl.iso}` : ' with no action required'}.`,
    suggestedAction: actionRequired
      ? 'Review the amount and due date, then make the payment before it is overdue.'
      : 'Keep for your records; no action needed.',
    deadline: dl.iso,
    needsReview: dl.ambiguous,
  }
}

function detectNewsletter(hay: string, domain: string, subject: string, promoMatches: number): ClassificationDraft | null {
  const explicit = firstMatch(hay, NEWSLETTER_TERMS) || firstMatch(normalize(subject), NEWSLETTER_TERMS)
  const hasUnsubscribe = /unsubscribe/.test(hay)
  const bulkLike = hasUnsubscribe && !FREE_EMAIL_DOMAINS.has(domain) && promoMatches < 2
  if (!explicit && !bulkLike) return null
  return {
    category: 'Newsletters',
    priority: null,
    confidence: explicit ? 0.85 : 0.65,
    explanation: explicit
      ? `Newsletter/digest format (matched "${explicit}"). Bulk mail is excluded from priority.`
      : 'Bulk mailing with an unsubscribe link, typical of newsletters. Excluded from priority.',
    suggestedAction: 'Read later if useful; no action required.',
    deadline: null,
    needsReview: false,
  }
}

function detectPromotion(hay: string): ClassificationDraft | null {
  const matches = countMatches(hay, PROMO_TERMS)
  if (matches < 2) return null
  return {
    category: 'Promotions',
    priority: null,
    confidence: clamp(0.6 + Math.min(matches, 3) * 0.08, 0, 0.9),
    explanation: `Marketing/promotional content (${matches} promotional signals). Excluded from priority.`,
    suggestedAction: 'No action required. Review only if you are interested.',
    deadline: null,
    needsReview: false,
  }
}

function detectNotification(_input: RuleInput, hay: string, _domain: string, localPart: string): ClassificationDraft | null {
  const automated = AUTOMATED_SENDER_PARTS.some((part) => localPart.includes(part))
  const transactional = countMatches(hay, TRANSACTIONAL_TERMS) >= 1
  if (!automated && !transactional) return null
  const actionRequired = /action required|failed|declined|suspended|verify/.test(hay)
  return {
    category: 'Notifications',
    priority: actionRequired ? 'YELLOW' : 'GREEN',
    confidence: clamp(0.6 + (transactional ? 0.15 : 0) + (automated ? 0.1 : 0), 0, 0.9),
    explanation:
      'Automated/transactional notification with no action or deadline' + (actionRequired ? ' beyond a requested confirmation.' : '.'),
    suggestedAction: actionRequired ? 'Confirm or review the requested action if it is expected.' : 'No action required.',
    deadline: null,
    needsReview: false,
  }
}

function detectWork(hay: string): ClassificationDraft | null {
  const matches = countMatches(hay, WORK_TERMS)
  if (matches < 2) return null
  const urgent = /deadline|asap|today|tomorrow/.test(hay)
  return {
    category: 'Work',
    priority: urgent ? 'YELLOW' : 'GREEN',
    confidence: clamp(0.55 + Math.min(matches, 3) * 0.07, 0, 0.85),
    explanation: `Work-related message (${matches} work signals).`,
    suggestedAction: urgent ? 'Check the deadline and respond promptly.' : 'Review when convenient.',
    deadline: null,
    needsReview: false,
  }
}

function detectPersonal(_input: RuleInput, hay: string, domain: string): ClassificationDraft | null {
  if (!FREE_EMAIL_DOMAINS.has(domain)) return null
  const conversational = /hi |hello|hey |thanks|how are you|let's|catch up|dinner|birthday|weekend|love|miss you/.test(hay)
  return {
    category: 'Personal',
    priority: 'GREEN',
    confidence: conversational ? 0.75 : 0.6,
    explanation: 'Personal message from a free email provider with no action signals.',
    suggestedAction: 'No action required; reply at your convenience.',
    deadline: null,
    needsReview: !conversational,
  }
}

/* -------------------------------------------------------------------------- */
/* Entry point                                                                */
/* -------------------------------------------------------------------------- */

export function classifyEmail(input: RuleInput, classifiedAt: string = new Date().toISOString()): Classification {
  const domain = domainOf(input.from.address)
  const localPart = input.from.address.slice(0, input.from.address.lastIndexOf('@')).toLowerCase()
  const hay = normalize(`${input.subject} ${input.snippet ?? ''} ${input.body}`)

  const phishing = detectPhishing(input, hay, domain, input.from.name)
  if (phishing) return finalize(phishing, classifiedAt)

  const spamMatches = countMatches(hay, SPAM_TERMS)
  if (spamMatches >= 2) {
    return finalize(
      {
        category: 'Spam',
        priority: null,
        confidence: clamp(0.65 + Math.min(spamMatches, 3) * 0.08, 0, 0.9),
        explanation: `Unsolicited bulk/scam content (${spamMatches} spam signals). Excluded from priority.`,
        suggestedAction: 'No action required. Do not engage.',
        deadline: null,
        needsReview: false,
      },
      classifiedAt,
    )
  }

  const academic = detectAcademic(input, hay, domain)
  if (academic) return finalize(academic, classifiedAt)

  const job = detectJob(input, hay)
  if (job) return finalize(job, classifiedAt)

  const promoMatches = countMatches(hay, PROMO_TERMS)
  const newsletter = detectNewsletter(hay, domain, input.subject, promoMatches)
  if (newsletter) return finalize(newsletter, classifiedAt)

  const finance = detectFinance(input, hay, domain)
  if (finance) return finalize(finance, classifiedAt)

  const promotion = detectPromotion(hay)
  if (promotion) return finalize(promotion, classifiedAt)

  const work = detectWork(hay)
  if (work) return finalize(work, classifiedAt)

  const notification = detectNotification(input, hay, domain, localPart)
  if (notification) return finalize(notification, classifiedAt)

  const personal = detectPersonal(input, hay, domain)
  if (personal) return finalize(personal, classifiedAt)

  return finalize(
    {
      category: 'Other',
      priority: 'GREEN',
      confidence: 0.35,
      explanation: 'Signals were insufficient to classify this email confidently; flagged for review.',
      suggestedAction: 'Review this email and set the correct category and priority.',
      deadline: null,
      needsReview: true,
    },
    classifiedAt,
  )
}
