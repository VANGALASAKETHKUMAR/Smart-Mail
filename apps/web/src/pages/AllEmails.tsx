import { useSearchParams } from 'react-router-dom'
import { MailListPanel } from '@/components/MailListPanel'

export default function AllEmails() {
  const [params] = useSearchParams()
  const q = params.get('q') ?? ''

  return (
    <MailListPanel
      key={q}
      title="All emails"
      description="Every synced email with search, filters, sorting and pagination."
      defaultQuery={q ? { search: q } : undefined}
    />
  )
}
