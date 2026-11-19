/**
 * One-off generator: converts the inline `DEMO_SEEDS` in `src/lib/demo-data.ts`
 * into the canonical shared fixture `packages/shared/fixtures/demo-emails.json`.
 *
 * Run with:  npx vite-node scripts/emit-demo-fixture.mts
 *
 * The fixture stores relative day offsets and templated bodies
 * (`{{longdate:n}}` / `{{isodate:n}}`) so both the TypeScript and Python demo
 * loaders can materialize identical, always-fresh data.
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { DEMO_SEEDS } from '../src/lib/demo-data'

const DAY_MS = 86_400_000
const base = new Date()
base.setUTCHours(0, 0, 0, 0)

function label(n: number): string {
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC',
  }).format(new Date(base.getTime() + n * DAY_MS))
}

function isoDay(n: number): string {
  return new Date(base.getTime() + n * DAY_MS).toISOString().slice(0, 10)
}

const pairs: Array<[string, string]> = []
for (let n = -60; n <= 120; n += 1) {
  pairs.push([label(n), `{{longdate:${n}}}`])
  pairs.push([isoDay(n), `{{isodate:${n}}}`])
}
pairs.sort((a, b) => b[0].length - a[0].length)

function templatize(text: string): string {
  let out = text
  for (const [value, token] of pairs) out = out.split(value).join(token)
  return out
}

function offsetDays(iso: string): number {
  const d = new Date(iso)
  return Math.round((Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()) - base.getTime()) / DAY_MS)
}

const emails = DEMO_SEEDS.map((seed) => {
  const received = new Date(seed.receivedAt)
  return {
    id: seed.id,
    providerMessageId: seed.providerMessageId,
    threadId: seed.threadId,
    from: seed.from,
    to: seed.to,
    subject: seed.subject,
    snippet: seed.snippet,
    body: templatize(seed.body),
    receivedAtOffsetDays: offsetDays(seed.receivedAt),
    hour: received.getUTCHours(),
    minute: received.getUTCMinutes(),
    isUnread: seed.isUnread,
    hasAttachments: seed.hasAttachments,
    expected: seed.expected,
  }
})

const fixture = {
  version: '1.0.0',
  accountId: 'demo-gmail-account',
  accountAddress: 'demo.student@smartmail.demo',
  emails,
}

const target = resolve(import.meta.dirname, '../../../packages/shared/fixtures/demo-emails.json')
mkdirSync(resolve(target, '..'), { recursive: true })
writeFileSync(target, `${JSON.stringify(fixture, null, 2)}\n`, 'utf8')
console.log(`Wrote ${emails.length} demo emails to ${target}`)
