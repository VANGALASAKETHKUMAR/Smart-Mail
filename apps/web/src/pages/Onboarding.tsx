import { useNavigate } from 'react-router-dom'
import { CheckCircle2, Cpu, Eye, Link2, Lock, ShieldCheck } from 'lucide-react'
import { useConnectGmail } from '@/hooks/queries'
import { Card } from '@/components/ui'

const STEPS = [
  {
    icon: Cpu,
    title: 'How classification works',
    body: 'Each email is scored by a deterministic rules engine. It looks at sender, subject and content together — never a single keyword — and returns a category, a priority, a confidence score and a plain-English explanation.',
  },
  {
    icon: Eye,
    title: 'Read-only Gmail access',
    body: 'Connecting Gmail requests only the gmail.readonly scope. SmartMail AI can read message metadata for classification and can never send, reply, delete, archive or move anything.',
  },
  {
    icon: Lock,
    title: 'How your data is handled',
    body: 'We store minimal metadata: sender, subject, timestamp and the classification result. Full message bodies are not stored by default — content is fetched on demand and kept in memory.',
  },
  {
    icon: ShieldCheck,
    title: 'External AI is opt-in',
    body: 'No email content is sent to any external AI service unless you explicitly consent in Settings. Until then, everything runs locally with the rules engine.',
  },
]

export default function Onboarding() {
  const navigate = useNavigate()
  const connect = useConnectGmail()

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10">
      <div className="mx-auto max-w-2xl">
        <div className="mb-6 flex items-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">S</span>
          <span className="text-lg font-semibold text-slate-900">Welcome to SmartMail AI</span>
        </div>

        <Card className="p-6 sm:p-8">
          <h1 className="text-xl font-semibold text-slate-900">Before you connect</h1>
          <p className="mt-1 text-sm text-slate-500">
            A quick, honest look at what SmartMail AI does with your email. You can explore the demo first.
          </p>

          <ol className="mt-6 space-y-5">
            {STEPS.map(({ icon: Icon, title, body }, index) => (
              <li key={title} className="flex gap-3">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                  <Icon className="h-5 w-5" aria-hidden />
                </span>
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    {index + 1}. {title}
                  </h2>
                  <p className="mt-1 text-sm leading-relaxed text-slate-600">{body}</p>
                </div>
              </li>
            ))}
          </ol>

          <div className="mt-8 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
            <p className="font-medium">Demo notice</p>
            <p className="mt-1">
              This build runs on fictional data. “Connecting Gmail” loads a demo mailbox — it does not access any
              real account, and no Google credentials are required.
            </p>
          </div>

          <div className="mt-6 flex flex-col gap-3 sm:flex-row">
            <button
              type="button"
              className="btn-primary flex-1"
              disabled={connect.isPending}
              onClick={() =>
                connect.mutate(undefined, {
                  onSuccess: () => navigate('/app'),
                })
              }
            >
              <Link2 className="h-4 w-4" aria-hidden />
              {connect.isPending ? 'Connecting…' : 'Connect Gmail (demo)'}
            </button>
            <button type="button" className="btn-secondary flex-1" onClick={() => navigate('/app')}>
              Explore the demo without connecting
            </button>
          </div>

          <ul className="mt-6 grid gap-2 text-xs text-slate-500 sm:grid-cols-2">
            {['No real credentials required', 'Disconnect at any time', 'Read-only scope only', 'Delete your data anytime'].map(
              (item) => (
                <li key={item} className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" aria-hidden /> {item}
                </li>
              ),
            )}
          </ul>
        </Card>
      </div>
    </div>
  )
}
