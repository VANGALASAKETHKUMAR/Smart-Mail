import { useState, type FormEvent } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Briefcase,
  GraduationCap,
  Inbox,
  LayoutDashboard,
  Mail,
  Megaphone,
  Menu,
  RefreshCw,
  Search,
  Settings,
  ShieldAlert,
  Flag,
  X,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import { useSession } from '@/hooks/queries'
import { useAccounts, useSyncAccount } from '@/hooks/queries'
import { api } from '@/lib/api'
import { useQueryClient } from '@tanstack/react-query'

const NAV = [
  { to: '/app', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/app/priority', label: 'Priority Inbox', icon: Inbox },
  { to: '/app/emails', label: 'All Emails', icon: Mail },
  { to: '/app/review', label: 'Review Queue', icon: Flag },
  { to: '/app/categories/academic', label: 'Academic', icon: GraduationCap },
  { to: '/app/categories/job', label: 'Job & Career', icon: Briefcase },
  { to: '/app/promotions', label: 'Promotions', icon: Megaphone },
  { to: '/app/security', label: 'Spam & Security', icon: ShieldAlert },
  { to: '/app/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/app/settings', label: 'Settings', icon: Settings },
]

function SyncStatus() {
  const { data: accounts } = useAccounts()
  const sync = useSyncAccount()
  const connected = accounts?.find((a) => a.status === 'connected')
  if (!connected) {
    return (
      <span className="hidden items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-700 sm:inline-flex">
        Gmail not connected
      </span>
    )
  }
  return (
    <button
      type="button"
      className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 hover:bg-emerald-100 disabled:opacity-60 sm:inline-flex"
      onClick={() => sync.mutate(connected.id)}
      disabled={sync.isPending}
      title="Sync demo mailbox"
    >
      <RefreshCw className={cn('h-3.5 w-3.5', sync.isPending && 'animate-spin')} aria-hidden />
      {sync.isPending ? 'Syncing…' : 'Synced'}
    </button>
  )
}

function AccountMenu() {
  const { data: user } = useSession()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)

  async function logout() {
    await api.logout()
    await qc.invalidateQueries()
    navigate('/')
  }

  const initials = user?.displayName?.slice(0, 1).toUpperCase() ?? 'U'

  return (
    <div className="relative">
      <button
        type="button"
        className="flex items-center gap-2 rounded-full py-1 pl-1 pr-2 hover:bg-slate-100"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-sm font-semibold text-white">
          {initials}
        </span>
        <span className="hidden text-sm font-medium text-slate-700 md:inline">{user?.displayName ?? 'Account'}</span>
      </button>
      {open ? (
        <div
          role="menu"
          className="absolute right-0 z-20 mt-2 w-56 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg"
          onMouseLeave={() => setOpen(false)}
        >
          <div className="px-3 py-2">
            <p className="truncate text-sm font-medium text-slate-900">{user?.displayName}</p>
            <p className="truncate text-xs text-slate-500">{user?.email}</p>
            {user?.isDemo ? <p className="mt-1 text-xs text-amber-600">Demo session (fictional data)</p> : null}
          </div>
          <hr className="my-1 border-slate-100" />
          <button
            type="button"
            role="menuitem"
            className="w-full rounded-lg px-3 py-2 text-left text-sm text-slate-700 hover:bg-slate-100"
            onClick={() => {
              setOpen(false)
              navigate('/app/settings')
            }}
          >
            Settings
          </button>
          <button
            type="button"
            role="menuitem"
            className="w-full rounded-lg px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50"
            onClick={logout}
          >
            Sign out
          </button>
        </div>
      ) : null}
    </div>
  )
}

export function AppShell() {
  const [mobileNav, setMobileNav] = useState(false)
  const [search, setSearch] = useState('')
  const navigate = useNavigate()

  function submitSearch(e: FormEvent) {
    e.preventDefault()
    const q = search.trim()
    navigate(q ? `/app/emails?q=${encodeURIComponent(q)}` : '/app/emails')
    setMobileNav(false)
  }

  const sidebar = (
    <nav className="flex h-full flex-col gap-1 p-3" aria-label="Primary">
      <div className="mb-3 flex items-center gap-2 px-2 py-1">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">
          S
        </span>
        <span className="text-base font-semibold text-slate-900">SmartMail AI</span>
      </div>
      {NAV.map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={() => setMobileNav(false)}
          className={({ isActive }) =>
            cn(
              'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors',
              isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900',
            )
          }
        >
          <Icon className="h-4 w-4" aria-hidden />
          {label}
        </NavLink>
      ))}
      <p className="mt-auto px-3 py-2 text-xs text-slate-400">Demo mode · fictional data</p>
    </nav>
  )

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="hidden w-60 shrink-0 border-r border-slate-200 bg-white lg:block">{sidebar}</aside>

      {mobileNav ? (
        <div className="fixed inset-0 z-30 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setMobileNav(false)} aria-hidden />
          <div className="absolute left-0 top-0 h-full w-64 border-r border-slate-200 bg-white">
            <button
              type="button"
              className="absolute right-2 top-2 rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              onClick={() => setMobileNav(false)}
              aria-label="Close navigation"
            >
              <X className="h-4 w-4" />
            </button>
            {sidebar}
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-2 border-b border-slate-200 bg-white/90 px-3 py-2.5 backdrop-blur sm:px-4">
          <button
            type="button"
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
            onClick={() => setMobileNav(true)}
            aria-label="Open navigation"
          >
            <Menu className="h-5 w-5" />
          </button>
          <form className="relative min-w-0 flex-1 sm:max-w-md" onSubmit={submitSearch} role="search">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
            <input
              type="search"
              className="input pl-9"
              placeholder="Search emails…"
              aria-label="Search emails"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </form>
          <div className="ml-auto flex items-center gap-2">
            <SyncStatus />
            <AccountMenu />
          </div>
        </header>
        <main className="min-w-0 flex-1 p-3 sm:p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
