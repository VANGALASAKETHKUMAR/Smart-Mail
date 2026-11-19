import { MailListPanel } from '@/components/MailListPanel'

export default function ReviewQueue() {
  return (
    <MailListPanel
      title="Review queue"
      description="Emails the rules could not classify confidently, or that involve an ambiguous deadline. Your decision here improves trust in the results."
      defaultQuery={{ reviewOnly: true, sort: 'newest' }}
    />
  )
}
