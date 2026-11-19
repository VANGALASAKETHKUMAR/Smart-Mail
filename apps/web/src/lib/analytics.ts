import type { Category, Classification, DashboardSummary, Email, Priority } from './types'
import { CATEGORIES, isBulkCategory } from './types'
import { daysUntil } from './utils'

export type EmailListItem = Omit<Email, 'body'>

export interface Paginated<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface Preferences {
  defaultView: 'priority' | 'all'
  theme: 'light'
  reviewThreshold: number
  aiConsent: boolean
  notifications: {
    emailDigest: boolean
    highPriorityPush: boolean
    reviewReminders: boolean
  }
  syncIntervalMinutes: number
}

export interface AnalyticsResult {
  priorityDistribution: Array<{ priority: Priority | 'N/A'; count: number }>
  categoryDistribution: Array<{ category: Category; count: number }>
  volumeByDay: Array<{ date: string; count: number }>
  needsReview: number
  corrections: number
  correctionRate: number
  total: number
}

/* -------------------------------------------------------------------------- */
/* Summary + analytics                                                        */
/* -------------------------------------------------------------------------- */

export function summarize(emails: Email[]): DashboardSummary {
  const counts: Record<Priority, number> = { RED: 0, YELLOW: 0, GREEN: 0 }
  const categoryCounts = Object.fromEntries(CATEGORIES.map((c) => [c, 0])) as Record<Category, number>
  let notApplicable = 0
  let needsReview = 0
  let academic = 0
  let jobCareer = 0
  let unread = 0

  const deadlines: DashboardSummary['upcomingDeadlines'] = []

  for (const email of emails) {
    const { classification } = email
    categoryCounts[classification.category] += 1
    if (classification.priority) counts[classification.priority] += 1
    else notApplicable += 1
    if (classification.needsReview) needsReview += 1
    if (classification.category === 'Academic') academic += 1
    if (classification.category === 'Job/Career') jobCareer += 1
    if (email.isUnread) unread += 1

    if (classification.detectedDeadline) {
      const d = daysUntil(classification.detectedDeadline)
      if (!Number.isNaN(d) && d >= 0) {
        deadlines.push({
          emailId: email.id,
          subject: email.subject,
          from: email.from.name,
          deadline: classification.detectedDeadline,
          confidence: classification.confidence,
          category: classification.category,
          priority: classification.priority,
        })
      }
    }
  }

  deadlines.sort((a, b) => a.deadline.localeCompare(b.deadline))

  return {
    counts,
    notApplicable,
    needsReview,
    academic,
    jobCareer,
    total: emails.length,
    unread,
    categoryCounts,
    upcomingDeadlines: deadlines.slice(0, 6),
  }
}

export function computeAnalytics(emails: Email[], corrections: number): AnalyticsResult {
  const priorityKeys: Array<Priority | 'N/A'> = ['RED', 'YELLOW', 'GREEN', 'N/A']
  const priorityDistribution = priorityKeys.map((priority) => ({
    priority,
    count:
      priority === 'N/A'
        ? emails.filter((e) => e.classification.priority === null).length
        : emails.filter((e) => e.classification.priority === priority).length,
  }))

  const categoryDistribution = CATEGORIES.map((category) => ({
    category,
    count: emails.filter((e) => e.classification.category === category).length,
  }))

  const byDay = new Map<string, number>()
  for (const email of emails) {
    const day = email.receivedAt.slice(0, 10)
    byDay.set(day, (byDay.get(day) ?? 0) + 1)
  }
  const volumeByDay = [...byDay.entries()]
    .map(([date, count]) => ({ date, count }))
    .sort((a, b) => a.date.localeCompare(b.date))

  const needsReview = emails.filter((e) => e.classification.needsReview).length
  const total = emails.length

  return {
    priorityDistribution,
    categoryDistribution,
    volumeByDay,
    needsReview,
    corrections,
    correctionRate: total === 0 ? 0 : corrections / total,
    total,
  }
}

export { isBulkCategory }
export type { Classification }
