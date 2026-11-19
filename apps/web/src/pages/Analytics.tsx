import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useAnalytics } from '@/hooks/queries'
import { Card, ErrorState, LoadingState, StatCard } from '@/components/ui'
import { formatPercent } from '@/lib/utils'

const PRIORITY_COLORS: Record<string, string> = {
  RED: '#dc2626',
  YELLOW: '#d97706',
  GREEN: '#16a34a',
  'N/A': '#94a3b8',
}

const PRIORITY_LABELS: Record<string, string> = {
  RED: 'High',
  YELLOW: 'Medium',
  GREEN: 'Normal',
  'N/A': 'Not applicable',
}

export default function Analytics() {
  const { data, isLoading, isError, refetch } = useAnalytics()

  if (isLoading) return <LoadingState label="Crunching your analytics…" />
  if (isError || !data) return <ErrorState message="We could not load analytics." onRetry={() => refetch()} />

  if (data.total === 0) {
    return (
      <Card className="p-10 text-center">
        <h1 className="text-lg font-semibold text-slate-900">No data to analyse yet</h1>
        <p className="mt-2 text-sm text-slate-500">Connect a mailbox and sync to see analytics.</p>
      </Card>
    )
  }

  const priorityData = data.priorityDistribution.map((p) => ({
    name: PRIORITY_LABELS[p.priority] ?? p.priority,
    key: p.priority,
    count: p.count,
  }))

  const categoryData = data.categoryDistribution
    .filter((c) => c.count > 0)
    .map((c) => ({ name: c.category, count: c.count }))

  const volumeData = data.volumeByDay.map((v) => ({
    name: v.date.slice(5),
    count: v.count,
  }))

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Analytics</h1>
        <p className="mt-1 text-sm text-slate-500">Distribution, volume and classification quality.</p>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Total emails" value={data.total} />
        <StatCard label="Awaiting review" value={data.needsReview} tone="brand" />
        <StatCard label="Corrections" value={data.corrections} tone="amber" />
        <StatCard label="Correction rate" value={formatPercent(data.correctionRate)} tone="amber" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900">Priority distribution</h2>
          <p className="mt-1 text-xs text-slate-400">Bulk categories are “not applicable”, not counted as normal.</p>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={priorityData} dataKey="count" nameKey="name" innerRadius={55} outerRadius={90} paddingAngle={2}>
                  {priorityData.map((entry) => (
                    <Cell key={entry.key} fill={PRIORITY_COLORS[entry.key] ?? '#94a3b8'} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="text-sm font-semibold text-slate-900">Category distribution</h2>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={categoryData} layout="vertical" margin={{ left: 40 }}>
                <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" allowDecimals={false} fontSize={12} />
                <YAxis type="category" dataKey="name" width={110} fontSize={11} />
                <Tooltip />
                <Bar dataKey="count" fill="#3566f5" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">Email volume over time</h2>
        <div className="mt-4 h-64">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={volumeData}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="name" fontSize={12} />
              <YAxis allowDecimals={false} fontSize={12} />
              <Tooltip />
              <Line type="monotone" dataKey="count" stroke="#2148e0" strokeWidth={2} dot={{ r: 3 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>

      <p className="text-xs text-slate-400">
        Missing data is shown honestly: charts reflect only what has been synced. Corrections count manual
        “incorrect” feedback on classifications.
      </p>
    </div>
  )
}
