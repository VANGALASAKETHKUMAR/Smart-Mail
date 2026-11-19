import type { ReactNode } from 'react'
import { AlertTriangle, Inbox, Loader2 } from 'lucide-react'
import { cn, formatPercent } from '@/lib/utils'
import type { Category, Priority } from '@/lib/types'

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn('card', className)}>{children}</div>
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn('h-5 w-5 animate-spin text-brand-600', className)} aria-hidden />
}

export function LoadingState({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-500" role="status" aria-live="polite">
      <Spinner />
      <span>{label}</span>
    </div>
  )
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-12 text-center" role="alert">
      <AlertTriangle className="h-8 w-8 text-amber-500" aria-hidden />
      <p className="text-sm text-slate-600">{message}</p>
      {onRetry ? (
        <button type="button" className="btn-secondary" onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  )
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string
  description?: string
  action?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-4 py-16 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-slate-100">
        <Inbox className="h-6 w-6 text-slate-400" aria-hidden />
      </div>
      <h3 className="text-sm font-semibold text-slate-800">{title}</h3>
      {description ? <p className="max-w-sm text-sm text-slate-500">{description}</p> : null}
      {action}
    </div>
  )
}

const PRIORITY_STYLES: Record<Priority | 'N/A', string> = {
  RED: 'bg-red-50 text-red-700 border-red-200',
  YELLOW: 'bg-amber-50 text-amber-700 border-amber-200',
  GREEN: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  'N/A': 'bg-slate-100 text-slate-600 border-slate-200',
}

const PRIORITY_LABELS: Record<Priority | 'N/A', string> = {
  RED: 'High',
  YELLOW: 'Medium',
  GREEN: 'Normal',
  'N/A': 'N/A',
}

export function PriorityBadge({ priority, className }: { priority: Priority | null; className?: string }) {
  const key = priority ?? 'N/A'
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium',
        PRIORITY_STYLES[key],
        className,
      )}
      title={priority ? `${PRIORITY_LABELS[key]} priority` : 'Not applicable to priority (bulk category)'}
    >
      {PRIORITY_LABELS[key]}
    </span>
  )
}

const CATEGORY_STYLES: Record<Category, string> = {
  Personal: 'bg-sky-50 text-sky-700 border-sky-200',
  Work: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  Academic: 'bg-violet-50 text-violet-700 border-violet-200',
  'Job/Career': 'bg-blue-50 text-blue-700 border-blue-200',
  'Finance/Billing': 'bg-teal-50 text-teal-700 border-teal-200',
  Promotions: 'bg-pink-50 text-pink-700 border-pink-200',
  Newsletters: 'bg-cyan-50 text-cyan-700 border-cyan-200',
  Notifications: 'bg-slate-100 text-slate-700 border-slate-200',
  Spam: 'bg-orange-50 text-orange-700 border-orange-200',
  'Suspected Phishing': 'bg-red-50 text-red-700 border-red-200',
  Other: 'bg-slate-100 text-slate-600 border-slate-200',
}

export function CategoryBadge({ category, className }: { category: Category; className?: string }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium',
        CATEGORY_STYLES[category],
        className,
      )}
    >
      {category}
    </span>
  )
}

export function ConfidenceMeter({ value, className }: { value: number; className?: string }) {
  const pct = Math.round(value * 100)
  const tone = value >= 0.75 ? 'bg-emerald-500' : value >= 0.55 ? 'bg-amber-500' : 'bg-red-500'
  return (
    <div className={cn('flex items-center gap-2', className)}>
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-200" role="presentation">
        <div className={cn('h-full rounded-full', tone)} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs tabular-nums text-slate-500">{formatPercent(value)}</span>
    </div>
  )
}

export function StatCard({
  label,
  value,
  hint,
  tone = 'default',
}: {
  label: string
  value: number | string
  hint?: string
  tone?: 'default' | 'red' | 'amber' | 'green' | 'brand'
}) {
  const toneClass = {
    default: 'text-slate-900',
    red: 'text-red-600',
    amber: 'text-amber-600',
    green: 'text-emerald-600',
    brand: 'text-brand-600',
  }[tone]
  return (
    <Card className="p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</p>
      <p className={cn('mt-2 text-2xl font-semibold tabular-nums', toneClass)}>{value}</p>
      {hint ? <p className="mt-1 text-xs text-slate-400">{hint}</p> : null}
    </Card>
  )
}

export function Pagination({
  page,
  totalPages,
  total,
  onPage,
}: {
  page: number
  totalPages: number
  total: number
  onPage: (page: number) => void
}) {
  if (total === 0) return null
  return (
    <div className="flex items-center justify-between gap-4 border-t border-slate-200 px-4 py-3 text-sm text-slate-600">
      <span className="tabular-nums">
        Page {page} of {totalPages} · {total} items
      </span>
      <div className="flex gap-2">
        <button type="button" className="btn-secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </button>
        <button type="button" className="btn-secondary" disabled={page >= totalPages} onClick={() => onPage(page + 1)}>
          Next
        </button>
      </div>
    </div>
  )
}
