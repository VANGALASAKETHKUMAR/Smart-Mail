import { Link } from 'react-router-dom'
import { AlertTriangle, ArrowRight, CalendarClock, Flag } from 'lucide-react'
import { useAccounts, useEmails, useSummary } from '@/hooks/queries'
import { Card, CategoryBadge, ConfidenceMeter, EmptyState, ErrorState, LoadingState, PriorityBadge, StatCard } from '@/components/ui'
import { formatDate, formatRelative } from '@/lib/utils'
import { CATEGORIES } from '@/lib/types'

export default function Dashboard() {
  const { data: accounts, isLoading: accountsLoading } = useAccounts()
  const connected = accounts?.some((a) => a.status === 'connected') ?? false
  const { data: summary, isLoading, isError, refetch } = useSummary()
  const { data: recent } = useEmails({ sort: 'newest', pageSize: 5 })

  if (isLoading || accountsLoading) return <LoadingState label="Building your dashboard…" />
  if (isError || !summary) return <ErrorState message="We could not load your dashboard." onRetry={() => refetch()} />

  if (!connected) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold text-slate-900">Dashboard</h1>
        <Card>
          <EmptyState
            title="Connect Gmail to get started"
            description="Your dashboard fills in once a mailbox is connected. In demo mode this uses fictional data."
            action={
              <Link to="/app/settings" className="btn-primary">
                Connect Gmail
              </Link>
            }
          />
        </Card>
      </div>
    )
  }

  const topCategories = CATEGORIES.map((category) => ({ category, count: summary.categoryCounts[category] }))
    .filter((c) => c.count > 0)
    .sort((a, b) => b.count - a.count)
  const maxCategory = Math.max(1, ...topCategories.map((c) => c.count))

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-500">An overview of your prioritized inbox.</p>
        </div>
        <span className="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-500">
          {summary.total} emails synced
        </span>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="High priority" value={summary.counts.RED} tone="red" hint="Action needed soon" />
        <StatCard label="Medium priority" value={summary.counts.YELLOW} tone="amber" hint="Plan to handle" />
        <StatCard label="Normal priority" value={summary.counts.GREEN} tone="green" hint="No action needed" />
        <StatCard label="Awaiting review" value={summary.needsReview} tone="brand" hint="Low confidence" />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Recent email activity</h2>
            <Link to="/app/emails" className="text-xs font-medium text-brand-600 hover:underline">
              View all
            </Link>
          </div>
          <div className="mt-4 space-y-3">
            {recent?.items.length ? (
              recent.items.map((email) => (
                <Link
                  key={email.id}
                  to={`/app/emails/${email.id}`}
                  className="flex items-center gap-3 rounded-lg border border-slate-100 px-3 py-2.5 hover:bg-slate-50"
                >
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-800">{email.subject}</p>
                    <p className="truncate text-xs text-slate-400">
                      {email.from.name} · {formatRelative(email.receivedAt)}
                    </p>
                  </div>
                  <CategoryBadge category={email.classification.category} />
                  <PriorityBadge priority={email.classification.priority} />
                </Link>
              ))
            ) : (
              <p className="py-6 text-center text-sm text-slate-400">No recent activity.</p>
            )}
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <CalendarClock className="h-4 w-4 text-brand-600" aria-hidden /> Upcoming deadlines
          </h2>
          <div className="mt-4 space-y-3">
            {summary.upcomingDeadlines.length ? (
              summary.upcomingDeadlines.map((d) => (
                <Link key={d.emailId} to={`/app/emails/${d.emailId}`} className="block rounded-lg border border-slate-100 px-3 py-2.5 hover:bg-slate-50">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-slate-500">{formatDate(d.deadline)}</span>
                    <ConfidenceMeter value={d.confidence} />
                  </div>
                  <p className="mt-1 truncate text-sm text-slate-800">{d.subject}</p>
                  <p className="truncate text-xs text-slate-400">{d.from} · from {d.category}</p>
                </Link>
              ))
            ) : (
              <p className="py-6 text-center text-sm text-slate-400">No explicit deadlines detected.</p>
            )}
          </div>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2">
          <h2 className="text-sm font-semibold text-slate-900">Category distribution</h2>
          <div className="mt-4 space-y-2.5">
            {topCategories.map(({ category, count }) => (
              <div key={category} className="flex items-center gap-3">
                <span className="w-36 shrink-0 text-xs text-slate-600">{category}</span>
                <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
                  <div className="h-full rounded-full bg-brand-500" style={{ width: `${(count / maxCategory) * 100}%` }} />
                </div>
                <span className="w-8 shrink-0 text-right text-xs tabular-nums text-slate-500">{count}</span>
              </div>
            ))}
          </div>
          <p className="mt-4 text-xs text-slate-400">
            {summary.notApplicable} bulk emails (promotions, newsletters, spam, phishing) excluded from priority totals.
          </p>
        </Card>

        <div className="space-y-4">
          <StatCard label="Academic emails" value={summary.academic} hint="Deadlines and coursework" />
          <StatCard label="Job & career" value={summary.jobCareer} hint="Interviews and recruiters" />
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="flex items-center justify-between p-5">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <Flag className="h-4 w-4 text-amber-500" aria-hidden /> Review queue
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              {summary.needsReview > 0
                ? `${summary.needsReview} emails need a human decision.`
                : 'Nothing needs review right now.'}
            </p>
          </div>
          <Link to="/app/review" className="btn-secondary">
            Review <ArrowRight className="h-4 w-4" aria-hidden />
          </Link>
        </Card>

        <Card className="flex items-center justify-between p-5">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <AlertTriangle className="h-4 w-4 text-red-500" aria-hidden /> Security
            </h2>
            <p className="mt-1 text-sm text-slate-500">
              {summary.categoryCounts.Spam + summary.categoryCounts['Suspected Phishing']} spam / suspected phishing emails.
            </p>
          </div>
          <Link to="/app/security" className="btn-secondary">
            Review <ArrowRight className="h-4 w-4" aria-hidden />
          </Link>
        </Card>
      </div>
    </div>
  )
}
