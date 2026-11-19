import { describe, expect, it } from 'vitest'
import { DEMO_SEEDS } from './demo-data'
import { classifyEmail, detectDeadline } from './rules'
import { isBulkCategory } from './types'

describe('classifyEmail against the labelled demo dataset', () => {
  const results = DEMO_SEEDS.map((seed) => {
    const classification = classifyEmail(
      {
        from: seed.from,
        to: seed.to,
        subject: seed.subject,
        snippet: seed.snippet,
        body: seed.body,
        receivedAt: seed.receivedAt,
        hasAttachments: seed.hasAttachments,
      },
      seed.receivedAt,
    )
    return { seed, classification }
  })

  it('classifies every demo email with a valid category', () => {
    expect(results).toHaveLength(DEMO_SEEDS.length)
    for (const { classification } of results) {
      expect(classification.category).toBeTruthy()
      expect(classification.confidence).toBeGreaterThanOrEqual(0)
      expect(classification.confidence).toBeLessThanOrEqual(1)
    }
  })

  it('matches the expected category for every demo email', () => {
    const mismatches = results
      .filter(({ seed, classification }) => classification.category !== seed.expected.category)
      .map(({ seed, classification }) => `${seed.id}: expected ${seed.expected.category}, got ${classification.category}`)
    expect(mismatches).toEqual([])
  })

  it('matches the expected priority for every demo email', () => {
    const mismatches = results
      .filter(({ seed, classification }) => classification.priority !== seed.expected.priority)
      .map(({ seed, classification }) => `${seed.id}: expected ${String(seed.expected.priority)}, got ${String(classification.priority)}`)
    expect(mismatches).toEqual([])
  })

  it('never assigns a priority to bulk categories', () => {
    for (const { seed, classification } of results) {
      if (isBulkCategory(classification.category)) {
        expect(classification.priority).toBeNull()
      }
      expect(seed.expected.priority).toBe(isBulkCategory(seed.expected.category) ? null : seed.expected.priority)
    }
  })
})

describe('rule edge cases', () => {
  const base = '2026-03-01T09:00:00.000Z'

  function classify(overrides: {
    from?: { name: string; address: string }
    subject: string
    body: string
  }) {
    return classifyEmail(
      {
        from: overrides.from ?? { name: 'Someone', address: 'someone@example.com' },
        to: [{ name: 'Me', address: 'me@smartmail.demo' }],
        subject: overrides.subject,
        snippet: '',
        body: overrides.body,
        receivedAt: base,
        hasAttachments: false,
      },
      base,
    )
  }

  it('does not treat the word "urgent" alone as high priority', () => {
    const c = classify({ subject: 'Urgent newsletter', body: 'This newsletter contains urgent updates and news. Unsubscribe.' })
    expect(c.category).toBe('Newsletters')
    expect(c.priority).toBeNull()
  })

  it('keeps promotional emails out of priority totals (not green)', () => {
    const c = classify({
      from: { name: 'Shop', address: 'deals@shop.com' },
      subject: 'Big sale today',
      body: 'Huge sale! 50% off. Limited time deal. Shop now. Unsubscribe.',
    })
    expect(c.category).toBe('Promotions')
    expect(c.priority).toBeNull()
    expect(c.priority).not.toBe('GREEN')
  })

  it('does not mark an unknown recruiter as spam', () => {
    const c = classify({
      from: { name: 'Unknown Recruiter', address: 'recruiter@nowhere.io' },
      subject: 'Opportunity for you',
      body: 'I am a recruiter with an opportunity. Would you be open to a chat?',
    })
    expect(c.category).toBe('Job/Career')
    expect(c.category).not.toBe('Spam')
  })

  it('flags ambiguous deadlines for review without inventing a date', () => {
    const c = classify({
      from: { name: 'Prof', address: 'prof@university.edu' },
      subject: 'Assignment deadline',
      body: 'The assignment submission deadline is at the end of the month.',
    })
    expect(c.category).toBe('Academic')
    expect(c.detectedDeadline).toBeNull()
    expect(c.needsReview).toBe(true)
  })

  it('detects explicit deadlines', () => {
    expect(detectDeadline('Due on 2026-03-05', base).iso).toBe('2026-03-05')
    expect(detectDeadline('Deadline: 5 March 2026', base).iso).toBe('2026-03-05')
    expect(detectDeadline('in 2 days', base).iso).toBe('2026-03-03')
  })
})
