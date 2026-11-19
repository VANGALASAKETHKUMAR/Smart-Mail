import { Link } from 'react-router-dom'
import { Paperclip, ShieldAlert, Flag } from 'lucide-react'
import type { EmailListItem } from '@/lib/analytics'
import { formatRelative } from '@/lib/utils'
import { CategoryBadge, ConfidenceMeter, PriorityBadge } from './ui'

function ReviewTag() {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
      <Flag className="h-3 w-3" aria-hidden /> Review
    </span>
  )
}

export function EmailRow({ email }: { email: EmailListItem }) {
  const { classification } = email
  const security = classification.category === 'Spam' || classification.category === 'Suspected Phishing'
  return (
    <Link
      to={`/app/emails/${email.id}`}
      className="flex gap-3 border-b border-slate-100 px-4 py-3 transition-colors last:border-b-0 hover:bg-slate-50 focus:bg-slate-50"
    >
      <span
        className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${email.isUnread ? 'bg-brand-500' : 'bg-transparent'}`}
        aria-label={email.isUnread ? 'Unread' : 'Read'}
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-center justify-between gap-3">
          <span className={`truncate text-sm ${email.isUnread ? 'font-semibold text-slate-900' : 'text-slate-700'}`}>
            {email.from.name}
          </span>
          <span className="shrink-0 text-xs text-slate-400">{formatRelative(email.receivedAt)}</span>
        </div>
        <p className={`mt-0.5 truncate text-sm ${email.isUnread ? 'font-medium text-slate-900' : 'text-slate-700'}`}>
          {security ? <ShieldAlert className="mr-1 inline h-3.5 w-3.5 text-red-500" aria-hidden /> : null}
          {email.subject}
        </p>
        <p className="mt-0.5 truncate text-xs text-slate-400">{email.snippet}</p>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <CategoryBadge category={classification.category} />
          <PriorityBadge priority={classification.priority} />
          {classification.isManualOverride ? (
            <span className="rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-700">
              Edited
            </span>
          ) : null}
          {classification.needsReview ? <ReviewTag /> : null}
          <ConfidenceMeter value={classification.confidence} className="ml-auto" />
          {email.hasAttachments ? <Paperclip className="h-3.5 w-3.5 text-slate-400" aria-label="Has attachments" /> : null}
        </div>
      </div>
    </Link>
  )
}

export function EmailList({ emails }: { emails: EmailListItem[] }) {
  return (
    <div>
      {emails.map((email) => (
        <EmailRow key={email.id} email={email} />
      ))}
    </div>
  )
}
