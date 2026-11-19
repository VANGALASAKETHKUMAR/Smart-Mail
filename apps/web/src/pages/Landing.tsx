import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BarChart3,
  BellRing,
  CheckCircle2,
  Flag,
  Inbox,
  Lock,
  MailCheck,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'

const FEATURES = [
  {
    icon: Inbox,
    title: 'Priority inbox',
    body: 'High, medium and normal priority in one place. Bulk mail never pollutes your priority totals.',
  },
  {
    icon: MailCheck,
    title: 'Explainable classification',
    body: 'Every email gets a category, a confidence score and a plain-English reason — no black boxes.',
  },
  {
    icon: BellRing,
    title: 'Deadline detection',
    body: 'Spots explicit academic, interview and payment deadlines, and flags anything ambiguous for review.',
  },
  {
    icon: Flag,
    title: 'Review queue',
    body: 'When the rules are unsure, the email is surfaced for a human decision instead of guessing.',
  },
  {
    icon: BarChart3,
    title: 'Analytics',
    body: 'See priority and category distribution, volume over time and how often classifications are corrected.',
  },
  {
    icon: ShieldCheck,
    title: 'Privacy first',
    body: 'Read-only Gmail access, no stored message bodies by default, and no external AI unless you consent.',
  },
]

export default function Landing() {
  return (
    <div className="min-h-screen bg-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6">
        <div className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">S</span>
          <span className="text-lg font-semibold text-slate-900">SmartMail AI</span>
        </div>
        <nav className="flex items-center gap-2">
          <Link to="/login" className="btn-ghost">
            Sign in
          </Link>
          <Link to="/register" className="btn-primary">
            Get started
          </Link>
        </nav>
      </header>

      <section className="mx-auto max-w-6xl px-4 pb-12 pt-8 sm:px-6 sm:pt-16">
        <div className="grid items-center gap-10 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-brand-200 bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700">
              <Sparkles className="h-3.5 w-3.5" aria-hidden /> For students & job seekers
            </span>
            <h1 className="mt-5 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
              Never miss the email that <span className="text-brand-600">actually matters</span>.
            </h1>
            <p className="mt-5 max-w-xl text-base leading-relaxed text-slate-600">
              SmartMail AI sorts your inbox by importance, explains every decision, and surfaces academic
              deadlines, interview invitations, recruiter messages and financial alerts — so nothing important
              slips past you.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <Link to="/register" className="btn-primary px-5 py-2.5">
                Create an account <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
              <Link to="/login" className="btn-secondary px-5 py-2.5">
                Explore the demo
              </Link>
            </div>
            <ul className="mt-6 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-600">
              {['No credit card', 'Demo mode with fictional data', 'Read-only Gmail access'].map((item) => (
                <li key={item} className="flex items-center gap-1.5">
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" aria-hidden /> {item}
                </li>
              ))}
            </ul>
          </div>

          <div className="card overflow-hidden">
            <div className="border-b border-slate-100 bg-slate-50/60 px-4 py-3">
              <p className="text-sm font-medium text-slate-700">Priority inbox · preview</p>
            </div>
            <div className="divide-y divide-slate-100">
              {[
                { c: 'Job/Career', p: 'High', pc: 'text-red-600', s: 'Interview invitation — Software Engineer Intern', f: 'BrightStack Talent' },
                { c: 'Academic', p: 'High', pc: 'text-red-600', s: 'DBMS Assignment 3 submission deadline', f: 'Prof. Ananya Rao' },
                { c: 'Finance/Billing', p: 'Medium', pc: 'text-amber-600', s: 'Electricity bill for the current cycle', f: 'State Utilities Board' },
                { c: 'Newsletters', p: 'Not applicable', pc: 'text-slate-500', s: 'Weekly Digest: Issue #42', f: 'The Daily Byte' },
              ].map((row) => (
                <div key={row.s} className="flex items-center gap-3 px-4 py-3">
                  <span className="h-2 w-2 rounded-full bg-brand-500" aria-hidden />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-slate-800">{row.s}</p>
                    <p className="truncate text-xs text-slate-400">{row.f} · {row.c}</p>
                  </div>
                  <span className={`shrink-0 text-xs font-medium ${row.pc}`}>{row.p}</span>
                </div>
              ))}
            </div>
            <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-400">
              Illustrative preview with fictional data.
            </p>
          </div>
        </div>
      </section>

      <section className="border-t border-slate-100 bg-slate-50/60 py-14">
        <div className="mx-auto max-w-6xl px-4 sm:px-6">
          <h2 className="text-2xl font-semibold text-slate-900">Built for clarity and trust</h2>
          <p className="mt-2 max-w-2xl text-sm text-slate-600">
            A productivity tool that shows its reasoning and respects your privacy.
          </p>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <div key={title} className="card p-5">
                <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                  <Icon className="h-5 w-5" aria-hidden />
                </span>
                <h3 className="mt-3 text-sm font-semibold text-slate-900">{title}</h3>
                <p className="mt-1 text-sm leading-relaxed text-slate-600">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="py-14">
        <div className="mx-auto grid max-w-6xl items-center gap-8 px-4 sm:px-6 lg:grid-cols-2">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-600">
              <Lock className="h-3.5 w-3.5" aria-hidden /> Privacy by design
            </span>
            <h2 className="mt-4 text-2xl font-semibold text-slate-900">Your inbox stays yours</h2>
            <ul className="mt-4 space-y-3 text-sm text-slate-600">
              {[
                'We request only read-only Gmail access — never send, delete or move.',
                'Message bodies are not stored by default; content is fetched on demand.',
                'Signing in with Google does not connect your Gmail. You connect it explicitly.',
                'External AI processing is off until you review and consent.',
              ].map((point) => (
                <li key={point} className="flex gap-2">
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" aria-hidden />
                  {point}
                </li>
              ))}
            </ul>
          </div>
          <div className="card p-6">
            <h3 className="text-sm font-semibold text-slate-900">Two independent classifications</h3>
            <div className="mt-4 space-y-4">
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Priority</p>
                <div className="mt-2 flex gap-2">
                  <span className="rounded-full border border-red-200 bg-red-50 px-2.5 py-1 text-xs font-medium text-red-700">High</span>
                  <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700">Medium</span>
                  <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">Normal</span>
                  <span className="rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-600">N/A</span>
                </div>
              </div>
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500">Category</p>
                <p className="mt-2 text-sm text-slate-600">
                  Personal, Work, Academic, Job/Career, Finance/Billing, Promotions, Newsletters, Notifications,
                  Spam, Suspected Phishing, Other.
                </p>
              </div>
              <p className="rounded-lg bg-slate-50 p-3 text-xs text-slate-500">
                Promotions, newsletters, spam and suspected phishing are excluded from priority totals — shown as
                “not applicable”, never miscounted as normal.
              </p>
            </div>
          </div>
        </div>
      </section>

      <footer className="border-t border-slate-100 py-8">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 text-xs text-slate-400 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <p>SmartMail AI — student portfolio project. Demo uses fictional data only.</p>
          <p>Not affiliated with Google. Gmail is a trademark of Google LLC.</p>
        </div>
      </footer>
    </div>
  )
}
