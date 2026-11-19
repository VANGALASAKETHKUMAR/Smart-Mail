import { useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { FilterX, Search } from 'lucide-react'
import type { Category, Priority } from '@/lib/types'
import { CATEGORIES } from '@/lib/types'
import type { EmailQuery } from '@/lib/api'
import { useAccounts, useEmails } from '@/hooks/queries'
import { Card, EmptyState, ErrorState, LoadingState, Pagination } from '@/components/ui'
import { EmailList } from '@/components/EmailList'

const PAGE_SIZE = 12

interface MailListPanelProps {
  title: string
  description?: string
  categories?: Category[]
  allowCategoryFilter?: boolean
  defaultQuery?: EmailQuery
}

export function MailListPanel({
  title,
  description,
  categories,
  allowCategoryFilter = true,
  defaultQuery,
}: MailListPanelProps) {
  const { data: accounts, isLoading: accountsLoading } = useAccounts()
  const connected = accounts?.some((a) => a.status === 'connected') ?? false

  const [page, setPage] = useState(1)
  const [searchInput, setSearchInput] = useState(defaultQuery?.search ?? '')
  const [search, setSearch] = useState(defaultQuery?.search ?? '')
  const [category, setCategory] = useState<Category | 'all'>('all')
  const [priority, setPriority] = useState<Priority | 'N/A' | 'all'>('all')
  const [sort, setSort] = useState<NonNullable<EmailQuery['sort']>>(defaultQuery?.sort ?? 'newest')
  const [reviewOnly, setReviewOnly] = useState(defaultQuery?.reviewOnly ?? false)
  const [unreadOnly, setUnreadOnly] = useState(false)
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const query = useMemo<EmailQuery>(
    () => ({
      search: search || undefined,
      category,
      priority,
      sort,
      reviewOnly: reviewOnly || undefined,
      unreadOnly: unreadOnly || undefined,
      dateFrom: dateFrom || undefined,
      dateTo: dateTo || undefined,
      page,
      pageSize: PAGE_SIZE,
    }),
    [search, category, priority, sort, reviewOnly, unreadOnly, dateFrom, dateTo, page],
  )

  const { data, isLoading, isError, refetch } = useEmails(query, categories)

  function resetTo(fn: () => void) {
    fn()
    setPage(1)
  }

  function submitSearch(e: FormEvent) {
    e.preventDefault()
    resetTo(() => setSearch(searchInput.trim()))
  }

  function resetFilters() {
    setSearchInput('')
    setSearch('')
    setCategory('all')
    setPriority('all')
    setSort('newest')
    setReviewOnly(false)
    setUnreadOnly(false)
    setDateFrom('')
    setDateTo('')
    setPage(1)
  }

  const hasActiveFilters =
    Boolean(search) || category !== 'all' || priority !== 'all' || reviewOnly || unreadOnly || Boolean(dateFrom) || Boolean(dateTo)

  if (accountsLoading) {
    return (
      <Card>
        <LoadingState />
      </Card>
    )
  }

  if (!connected) {
    return (
      <Card>
        <EmptyState
          title="Gmail is not connected"
          description="Connect a Gmail account to see messages here. In demo mode the connection uses fictional data."
          action={
            <Link to="/app/settings" className="btn-primary">
              Connect Gmail
            </Link>
          }
        />
      </Card>
    )
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
        {description ? <p className="mt-1 text-sm text-slate-500">{description}</p> : null}
      </div>

      <Card className="p-3">
        <div className="flex flex-wrap items-end gap-3">
          <form className="relative min-w-[12rem] flex-1" onSubmit={submitSearch} role="search">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
            <input
              type="search"
              className="input pl-9"
              placeholder="Search subject or sender"
              aria-label="Search emails"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </form>

          {allowCategoryFilter && !categories ? (
            <label className="text-xs font-medium text-slate-600">
              Category
              <select
                className="input mt-1"
                value={category}
                onChange={(e) => resetTo(() => setCategory(e.target.value as Category | 'all'))}
              >
                <option value="all">All categories</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </label>
          ) : null}

          <label className="text-xs font-medium text-slate-600">
            Priority
            <select
              className="input mt-1"
              value={priority}
              onChange={(e) => resetTo(() => setPriority(e.target.value as Priority | 'N/A' | 'all'))}
            >
              <option value="all">All priorities</option>
              <option value="RED">High (red)</option>
              <option value="YELLOW">Medium (yellow)</option>
              <option value="GREEN">Normal (green)</option>
              <option value="N/A">Not applicable (bulk)</option>
            </select>
          </label>

          <label className="text-xs font-medium text-slate-600">
            Sort
            <select className="input mt-1" value={sort} onChange={(e) => resetTo(() => setSort(e.target.value as NonNullable<EmailQuery['sort']>))}>
              <option value="newest">Newest</option>
              <option value="oldest">Oldest</option>
              <option value="priority">Priority</option>
              <option value="confidence">Confidence</option>
            </select>
          </label>

          <label className="text-xs font-medium text-slate-600">
            From
            <input type="date" className="input mt-1" value={dateFrom} onChange={(e) => resetTo(() => setDateFrom(e.target.value))} />
          </label>
          <label className="text-xs font-medium text-slate-600">
            To
            <input type="date" className="input mt-1" value={dateTo} onChange={(e) => resetTo(() => setDateTo(e.target.value))} />
          </label>

          <div className="flex items-center gap-3 pb-1">
            <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
              <input type="checkbox" checked={reviewOnly} onChange={(e) => resetTo(() => setReviewOnly(e.target.checked))} />
              Needs review
            </label>
            <label className="flex items-center gap-1.5 text-xs font-medium text-slate-600">
              <input type="checkbox" checked={unreadOnly} onChange={(e) => resetTo(() => setUnreadOnly(e.target.checked))} />
              Unread
            </label>
          </div>

          {hasActiveFilters ? (
            <button type="button" className="btn-ghost" onClick={resetFilters}>
              <FilterX className="h-4 w-4" aria-hidden /> Reset
            </button>
          ) : null}
        </div>
      </Card>

      <Card>
        {isLoading ? (
          <LoadingState label="Loading emails…" />
        ) : isError ? (
          <ErrorState message="We could not load your emails." onRetry={() => refetch()} />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title="No emails match these filters"
            description={hasActiveFilters ? 'Try adjusting or resetting the filters.' : 'There is nothing here yet.'}
            action={
              hasActiveFilters ? (
                <button type="button" className="btn-secondary" onClick={resetFilters}>
                  Reset filters
                </button>
              ) : undefined
            }
          />
        ) : (
          <>
            <EmailList emails={data.items} />
            <Pagination page={data.page} totalPages={data.totalPages} total={data.total} onPage={setPage} />
          </>
        )}
      </Card>
    </div>
  )
}
