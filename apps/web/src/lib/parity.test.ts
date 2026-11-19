/**
 * Guards the committed parity golden: if this fails, the rules engine changed
 * and `scripts/emit-classification-golden.mts` must be re-run so the Python
 * engine can keep matching the TypeScript behaviour.
 */
import { describe, expect, it } from 'vitest'

import golden from '../../../../packages/shared/fixtures/classification-golden.json'
import cases from '../../../../packages/shared/fixtures/classification-cases.json'
import demoFixture from '../../../../packages/shared/fixtures/demo-emails.json'
import { classifyEmail } from './rules'
import { DEMO_SEEDS as demoSeeds } from './demo-data'

type GoldenResult = {
  id: string
  priority: string | null
  category: string
  confidence: number
  explanation: string
  suggestedAction: string
  detectedDeadline: string | null
  needsReview: boolean
  classifierVersion: string
}

describe('rules engine parity golden', () => {
  const results = (golden as { results: GoldenResult[] }).results
  const byId = new Map(results.map((r) => [r.id, r]))

  it('covers every classification case', () => {
    expect(cases.cases.map((c) => c.id).sort()).toEqual(results.map((r) => r.id).sort())
  })

  it.each(cases.cases.map((c) => c.id))('matches the golden for case %s', (caseId) => {
    const c = cases.cases.find((case_) => case_.id === caseId)!
    const run = classifyEmail(
      {
        from: c.from,
        to: c.to,
        subject: c.subject,
        snippet: c.snippet ?? '',
        body: c.body,
        receivedAt: c.receivedAt,
        hasAttachments: c.hasAttachments ?? false,
      },
      c.receivedAt,
    )
    const expected = byId.get(caseId)!
    const { id: _ignored, ...expectedFields } = expected
    expect({
      priority: run.priority,
      category: run.category,
      confidence: run.confidence,
      explanation: run.explanation,
      suggestedAction: run.suggestedAction,
      detectedDeadline: run.detectedDeadline,
      needsReview: run.needsReview,
      classifierVersion: run.classifierVersion,
    }).toEqual(expectedFields)
  })

  it('keeps the golden free of unexpected fields', () => {
    for (const r of results) {
      expect(Object.keys(r).sort()).toEqual(['category', 'classifierVersion', 'confidence', 'detectedDeadline', 'explanation', 'id', 'needsReview', 'priority', 'suggestedAction'])
    }
  })
})

describe('demo fixture is generated from the TS demo dataset', () => {
  const fixture = demoFixture
  const byProviderId = new Map(fixture.emails.map((e) => [e.providerMessageId, e]))

  it('covers exactly the TS demo dataset (57 emails)', () => {
    expect(fixture.emails).toHaveLength(demoSeeds.length)
    for (const s of demoSeeds) {
      expect(byProviderId.has(s.providerMessageId)).toBe(true)
    }
  })

  it('records the same expected labels as the TS demo dataset', () => {
    const mismatches: string[] = []
    for (const s of demoSeeds) {
      const f = byProviderId.get(s.providerMessageId)
      if (!f) continue
      if (f.expected.category !== s.expected.category || f.expected.priority !== s.expected.priority) {
        mismatches.push(
          `${s.id}: fixture=${f.expected.category}/${String(f.expected.priority)} vs dataset=${s.expected.category}/${String(s.expected.priority)}`,
        )
      }
    }
    expect(mismatches).toEqual([])
  })
})