/**
 * Generates `packages/shared/fixtures/classification-golden.json` from the
 * shared parity cases using the **TypeScript** rules engine.
 *
 * The Python test suite asserts its engine output matches this golden file
 * (and therefore the TypeScript engine) field-for-field.
 *
 * Run with:  npx vite-node scripts/emit-classification-golden.mts
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { classifyEmail } from '../src/lib/rules'

const casesFile = resolve(import.meta.dirname, '../../../packages/shared/fixtures/classification-cases.json')
const goldenFile = resolve(import.meta.dirname, '../../../packages/shared/fixtures/classification-golden.json')
const cases = (await import(casesFile, { with: { type: 'json' } })).default as {
  version: string
  cases: Array<{
    id: string
    from: { name: string; address: string }
    to: Array<{ name: string; address: string }>
    subject: string
    snippet?: string
    body: string
    receivedAt: string
    hasAttachments?: boolean
  }>
}

const { classifierVersion } = classifyEmail(
  { from: { name: '', address: '' }, to: [], subject: '', body: '', receivedAt: cases.cases[0]!.receivedAt },
  cases.cases[0]!.receivedAt,
)

const results = cases.cases.map((c) => {
  const classification = classifyEmail(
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
  return {
    id: c.id,
    priority: classification.priority,
    category: classification.category,
    confidence: classification.confidence,
    explanation: classification.explanation,
    suggestedAction: classification.suggestedAction,
    detectedDeadline: classification.detectedDeadline,
    needsReview: classification.needsReview,
    classifierVersion: classification.classifierVersion,
  }
})

const golden = {
  version: cases.version,
  classifierVersion,
  results,
}

mkdirSync(resolve(goldenFile, '..'), { recursive: true })
writeFileSync(goldenFile, `${JSON.stringify(golden, null, 2)}\n`, 'utf8')
console.log(`Wrote ${results.length} parity results to ${goldenFile}`)