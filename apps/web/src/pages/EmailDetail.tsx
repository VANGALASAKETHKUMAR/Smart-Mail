import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, CalendarClock, Check, Inbox, Mail, Paperclip, ShieldAlert, ThumbsDown, ThumbsUp, X } from 'lucide-react'
import { useEmail, useFeedback, useUpdateClassification } from '@/hooks/queries'
import { Card, CategoryBadge, ConfidenceMeter, ErrorState, LoadingState, PriorityBadge } from '@/components/ui'
import { CATEGORIES, isBulkCategory, type Category, type Priority } from '@/lib/types'
import { formatDateTime, formatRelative } from '@/lib/utils'

export default function EmailDetail() {
  const { id } = useParams()
  const { data: email, isLoading, isError, refetch } = useEmail(id)
  const update = useUpdateClassification()
  const feedback = useFeedback()

  const [category, setCategory] = useState<Category>('Other')
  const [priority, setPriority] = useState<Priority | null>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (email) {
      setCategory(email.classification.category)
      setPriority(email.classification.priority)
    }
  }, [email])

  if (isLoading) return <LoadingState label="Loading email…" />
  if (isError) return <ErrorState message="We could not load this email." onRetry={() => refetch()} />
  if (!email) {
    return (
      <Card>
        <div className="flex flex-col items-center gap-3 py-16 text-center">
          <Inbox className="h-8 w-8 text-slate-400" aria-hidden />
          <p className="text-sm text-slate-600">This email could not be found.</p>
          <Link to="/app/emails" className="btn-secondary">
            Back to all emails
          </Link>
        </div>
      </Card>
    )
  }

  const { classification } = email
  const security = classification.category === 'Suspected Phishing' || classification.category === 'Spam'
  const dirty = category !== classification.category || priority !== classification.priority

  function saveClassification() {
    if (!id) return
    update.mutate(
      { id, patch: { category, priority: isBulkCategory(category) ? null : priority } },
      { onSuccess: () => setSaved(true) },
    )
  }

  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <Link to="/app/emails" className="inline-flex items-center gap-1.5 text-sm text-slate-500 hover:text-slate-800">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Back to inbox
      </Link>

      {security ? (
        <div className="flex gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" aria-hidden />
          <div>
            <p className="font-medium">Flagged as {classification.category.toLowerCase()} — this is a suspicion, not a proven fact.</p>
            <p className="mt-1">Review the evidence below. Nothing has been deleted or moved. Use the controls to correct the result if it is wrong.</p>
          </div>
        </div>
      ) : null}

      <Card className="p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-lg font-semibold text-slate-900">{email.subject}</h1>
            <p className="mt-1 text-sm text-slate-600">
              <span className="font-medium text-slate-800">{email.from.name}</span>{' '}
              <span className="text-slate-400">&lt;{email.from.address}&gt;</span>
            </p>
            <p className="mt-0.5 text-xs text-slate-400">
              to {email.to.map((t) => t.address).join(', ')}
            </p>
          </div>
          <div className="text-right text-xs text-slate-400">
            <p>{formatDateTime(email.receivedAt)}</p>
            <p>{formatRelative(email.receivedAt)}</p>
            {email.hasAttachments ? (
              <p className="mt-1 inline-flex items-center gap-1 text-slate-500">
                <Paperclip className="h-3.5 w-3.5" aria-hidden /> Attachments
              </p>
            ) : null}
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-2">
          <CategoryBadge category={classification.category} />
          <PriorityBadge priority={classification.priority} />
          <ConfidenceMeter value={classification.confidence} />
          {classification.isManualOverride ? (
            <span className="rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
              Manually edited
            </span>
          ) : null}
          {classification.needsReview ? (
            <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
              Needs review
            </span>
          ) : null}
        </div>

        <div className="mt-5 whitespace-pre-line rounded-lg bg-slate-50 p-4 text-sm leading-relaxed text-slate-700">
          {email.body}
        </div>
        <p className="mt-2 text-xs text-slate-400">
          Content is fetched on demand and not stored by default (mirrors the privacy design).
        </p>
      </Card>

      <Card className="p-5 sm:p-6">
        <h2 className="text-sm font-semibold text-slate-900">Why this classification</h2>
        <p className="mt-2 text-sm text-slate-700">{classification.explanation}</p>

        <dl className="mt-4 grid gap-4 sm:grid-cols-2">
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Suggested next action</dt>
            <dd className="mt-1 text-sm text-slate-700">{classification.suggestedAction}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Detected deadline</dt>
            <dd className="mt-1 flex items-center gap-1.5 text-sm text-slate-700">
              <CalendarClock className="h-4 w-4 text-slate-400" aria-hidden />
              {classification.detectedDeadline ? (
                formatDateTime(classification.detectedDeadline)
              ) : (
                <span className="text-slate-400">None detected (never invented)</span>
              )}
            </dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Classifier</dt>
            <dd className="mt-1 text-sm text-slate-700">{classification.classifierVersion}</dd>
          </div>
          <div>
            <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">Classified at</dt>
            <dd className="mt-1 text-sm text-slate-700">{formatDateTime(classification.classifiedAt)}</dd>
          </div>
        </dl>

        <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
          <span className="text-sm text-slate-600">Was this correct?</span>
          <button
            type="button"
            className="btn-secondary"
            disabled={feedback.isPending}
            onClick={() => id && feedback.mutate({ id, verdict: 'correct' })}
          >
            <ThumbsUp className="h-4 w-4" aria-hidden /> Yes
          </button>
          <button
            type="button"
            className="btn-secondary"
            disabled={feedback.isPending}
            onClick={() => id && feedback.mutate({ id, verdict: 'incorrect' })}
          >
            <ThumbsDown className="h-4 w-4" aria-hidden /> No
          </button>
          {classification.feedbackVerdict ? (
            <span className="text-xs text-slate-500">Thanks — your feedback is recorded.</span>
          ) : null}
        </div>
      </Card>

      <Card className="p-5 sm:p-6">
        <h2 className="text-sm font-semibold text-slate-900">Change the classification</h2>
        <p className="mt-1 text-sm text-slate-500">
          Corrections are stored and immediately reflected in your dashboard and analytics.
        </p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <label className="text-sm font-medium text-slate-700">
            Category
            <select className="input mt-1" value={category} onChange={(e) => setCategory(e.target.value as Category)}>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>
          <label className="text-sm font-medium text-slate-700">
            Priority
            <select
              className="input mt-1"
              value={priority ?? 'N/A'}
              disabled={isBulkCategory(category)}
              onChange={(e) => setPriority(e.target.value === 'N/A' ? null : (e.target.value as Priority))}
            >
              <option value="N/A">Not applicable</option>
              <option value="RED">High (red)</option>
              <option value="YELLOW">Medium (yellow)</option>
              <option value="GREEN">Normal (green)</option>
            </select>
            {isBulkCategory(category) ? (
              <span className="mt-1 block text-xs text-slate-400">Bulk categories are not applicable to priority.</span>
            ) : null}
          </label>
        </div>

        {update.isError ? (
          <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">
            {(update.error as Error).message}
          </p>
        ) : null}

        <div className="mt-4 flex items-center gap-3">
          <button type="button" className="btn-primary" disabled={!dirty || update.isPending} onClick={saveClassification}>
            <Check className="h-4 w-4" aria-hidden /> Save changes
          </button>
          {dirty ? (
            <button
              type="button"
              className="btn-ghost"
              onClick={() => {
                setCategory(classification.category)
                setPriority(classification.priority)
                setSaved(false)
              }}
            >
              <X className="h-4 w-4" aria-hidden /> Discard
            </button>
          ) : null}
          {saved && !dirty ? <span className="text-sm text-emerald-600">Saved. Dashboard updated.</span> : null}
        </div>
      </Card>

      <p className="flex items-center justify-center gap-1.5 py-2 text-xs text-slate-400">
        <Mail className="h-3.5 w-3.5" aria-hidden /> SmartMail AI never replies, forwards, deletes, moves or labels emails.
      </p>
    </div>
  )
}
