import { MailListPanel } from '@/components/MailListPanel'

export default function PromotionsView() {
  return (
    <MailListPanel
      title="Promotions & newsletters"
      description="Marketing and bulk mail. These are excluded from normal priority totals (shown as not applicable)."
      categories={['Promotions', 'Newsletters']}
    />
  )
}
