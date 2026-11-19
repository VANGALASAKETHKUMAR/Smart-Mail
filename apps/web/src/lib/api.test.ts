import { describe, expect, it, beforeEach } from 'vitest'
import { applyQuery, api } from './api'
import { computeAnalytics, summarize } from './analytics'
import { DEMO_EMAILS } from './demo-data'
import { isBulkCategory } from './types'

describe('summarize', () => {
  it('excludes bulk categories from priority totals', () => {
    const summary = summarize(DEMO_EMAILS)
    const bulkCount = DEMO_EMAILS.filter((e) => isBulkCategory(e.classification.category)).length
    expect(summary.notApplicable).toBe(bulkCount)

    const priorityTotal = summary.counts.RED + summary.counts.YELLOW + summary.counts.GREEN
    expect(priorityTotal).toBe(DEMO_EMAILS.length - bulkCount)
  })

  it('adds up category counts to the total', () => {
    const summary = summarize(DEMO_EMAILS)
    const sum = Object.values(summary.categoryCounts).reduce((a, b) => a + b, 0)
    expect(sum).toBe(DEMO_EMAILS.length)
  })

  it('never counts a bulk email under normal priority', () => {
    const summary = summarize(DEMO_EMAILS)
    const greens = DEMO_EMAILS.filter(
      (e) => e.classification.category === 'Promotions' || e.classification.category === 'Newsletters',
    )
    expect(greens.every((e) => e.classification.priority === null)).toBe(true)
    expect(summary.counts.GREEN).toBe(
      DEMO_EMAILS.filter((e) => e.classification.priority === 'GREEN').length,
    )
  })

  it('reports upcoming deadlines sorted ascending', () => {
    const summary = summarize(DEMO_EMAILS)
    for (let i = 1; i < summary.upcomingDeadlines.length; i += 1) {
      const prev = summary.upcomingDeadlines[i - 1]?.deadline ?? ''
      const curr = summary.upcomingDeadlines[i]?.deadline ?? ''
      expect(prev <= curr).toBe(true)
    }
  })
})

describe('applyQuery filters', () => {
  it('filters by category', () => {
    const result = applyQuery(DEMO_EMAILS, { category: 'Academic' })
    expect(result.length).toBeGreaterThan(0)
    expect(result.every((e) => e.classification.category === 'Academic')).toBe(true)
  })

  it('filters bulk ("N/A") priority', () => {
    const result = applyQuery(DEMO_EMAILS, { priority: 'N/A' })
    expect(result.length).toBeGreaterThan(0)
    expect(result.every((e) => e.classification.priority === null)).toBe(true)
  })

  it('searches subject and sender', () => {
    const result = applyQuery(DEMO_EMAILS, { search: 'interview' })
    expect(result.length).toBeGreaterThan(0)
    result.forEach((e) => {
      const hay = `${e.subject} ${e.from.name}`.toLowerCase()
      expect(hay.includes('interview')).toBe(true)
    })
  })

  it('sorts by priority with high first', () => {
    const result = applyQuery(DEMO_EMAILS, { sort: 'priority' })
    const idx = (p: string | null) => (p === 'RED' ? 0 : p === 'YELLOW' ? 1 : p === 'GREEN' ? 2 : 3)
    for (let i = 1; i < result.length; i += 1) {
      const prev = idx(result[i - 1]?.classification.priority ?? null)
      const curr = idx(result[i]?.classification.priority ?? null)
      expect(prev).toBeLessThanOrEqual(curr)
    }
  })
})

describe('computeAnalytics', () => {
  it('produces a distribution over four priority buckets', () => {
    const analytics = computeAnalytics(DEMO_EMAILS, 2)
    expect(analytics.priorityDistribution).toHaveLength(4)
    const total = analytics.priorityDistribution.reduce((a, b) => a + b.count, 0)
    expect(total).toBe(DEMO_EMAILS.length)
    expect(analytics.correctionRate).toBeCloseTo(2 / DEMO_EMAILS.length)
  })
})

describe('demo api behavior', () => {
  beforeEach(async () => {
    await api.deleteAllData()
    await api.connectGmail()
  })

  it('returns an empty inbox when Gmail is disconnected', async () => {
    await api.disconnectGmail('demo-gmail-account')
    const page = await api.listEmails({ pageSize: 100 })
    expect(page.total).toBe(0)
    const summary = await api.getSummary()
    expect(summary.total).toBe(0)
  })

  it('paginates email lists', async () => {
    const page = await api.listEmails({ page: 1, pageSize: 5 })
    expect(page.items).toHaveLength(5)
    expect(page.total).toBeGreaterThan(5)
    expect(page.totalPages).toBeGreaterThan(1)
  })

  it('forces priority to null when a bulk category is chosen', async () => {
    const updated = await api.updateClassification('em-acad-1', { category: 'Promotions', priority: 'RED' })
    expect(updated.category).toBe('Promotions')
    expect(updated.priority).toBeNull()
    expect(updated.isManualOverride).toBe(true)
  })

  it('reflects manual corrections in the summary', async () => {
    const before = await api.getSummary()
    await api.updateClassification('em-per-1', { category: 'Academic', priority: 'RED' })
    const after = await api.getSummary()
    expect(after.counts.RED).toBe(before.counts.RED + 1)
    expect(after.categoryCounts.Academic).toBe(before.categoryCounts.Academic + 1)
  })

  it('records feedback and counts corrections', async () => {
    await api.submitFeedback('em-per-2', 'incorrect')
    const analytics = await api.getAnalytics()
    expect(analytics.corrections).toBeGreaterThan(0)
    expect(analytics.correctionRate).toBeGreaterThan(0)
  })

  it('reclassify recomputes without removing a manual override', async () => {
    const overridden = await api.updateClassification('em-acad-1', { category: 'Promotions', priority: 'RED' })
    expect(overridden.isManualOverride).toBe(true)

    const reclassified = await api.reclassifyEmail('em-acad-1')
    expect(reclassified.category).toBe('Promotions')
    expect(reclassified.priority).toBeNull()
    expect(reclassified.isManualOverride).toBe(true)
  })
})
