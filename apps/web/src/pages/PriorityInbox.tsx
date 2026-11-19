import { MailListPanel } from '@/components/MailListPanel'
import { useSummary } from '@/hooks/queries'
import { StatCard } from '@/components/ui'

export default function PriorityInbox() {
  const { data: summary } = useSummary()

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="High priority" value={summary?.counts.RED ?? 0} tone="red" />
        <StatCard label="Medium priority" value={summary?.counts.YELLOW ?? 0} tone="amber" />
        <StatCard label="Normal priority" value={summary?.counts.GREEN ?? 0} tone="green" />
        <StatCard label="Not applicable" value={summary?.notApplicable ?? 0} hint="Bulk email" />
      </div>
      <MailListPanel
        title="Priority inbox"
        description="Sorted by priority by default. Bulk categories are excluded from priority totals."
        defaultQuery={{ sort: 'priority' }}
      />
    </div>
  )
}
