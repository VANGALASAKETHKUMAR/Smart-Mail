import { MailListPanel } from '@/components/MailListPanel'

export default function SecurityView() {
  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
        <p className="font-medium">These are suspicions, not verdicts.</p>
        <p className="mt-1">
          SmartMail AI never deletes or moves messages. Open an email to see the evidence behind a spam or
          suspected-phishing result, and correct it if the rules got it wrong.
        </p>
      </div>
      <MailListPanel
        title="Spam & security"
        description="Suspected spam and phishing, with the reasoning shown on each email."
        categories={['Spam', 'Suspected Phishing']}
      />
    </div>
  )
}
