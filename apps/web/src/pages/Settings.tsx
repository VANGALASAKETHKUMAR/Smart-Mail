import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { Check, Download, Link2, RefreshCw, Trash2, Unlink } from 'lucide-react'
import {
  useAccounts,
  useConnectGmail,
  useDisconnectGmail,
  usePreferences,
  useResetDemo,
  useSession,
  useSyncAccount,
  useSyncEvents,
  useUpdatePreferences,
} from '@/hooks/queries'
import { api, apiMode } from '@/lib/api'
import { Card, LoadingState } from '@/components/ui'
import { formatDateTime } from '@/lib/utils'

export default function Settings() {
  const { data: user } = useSession()
  const { data: accounts, isLoading } = useAccounts()
  const { data: preferences } = usePreferences()
  const { data: syncEvents } = useSyncEvents()
  const updatePrefs = useUpdatePreferences()
  const connect = useConnectGmail()
  const disconnect = useDisconnectGmail()
  const sync = useSyncAccount()
  const resetDemo = useResetDemo()
  const qc = useQueryClient()

  const [notice, setNotice] = useState<string | null>(null)
  const [confirmDelete, setConfirmDelete] = useState(false)

  useEffect(() => {
    if (connect.isError && connect.error instanceof Error) {
      setNotice(`Could not start Google sign-in: ${connect.error.message}`)
    }
  }, [connect.isError, connect.error])

  if (isLoading || !preferences) return <LoadingState label="Loading settings…" />

  const account = accounts?.[0]

  async function exportData() {
    const json = await api.exportData()
    const blob = new Blob([json], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'smartmail-data-export.json'
    a.click()
    URL.revokeObjectURL(url)
    setNotice('Your data export was downloaded as JSON.')
  }

  async function deleteData() {
    await api.deleteAllData()
    setConfirmDelete(false)
    await qc.invalidateQueries()
    setNotice('All local data has been deleted.')
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Settings</h1>
        <p className="mt-1 text-sm text-slate-500">Manage your account, connections, classification and privacy.</p>
      </div>

      {notice ? (
        <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-700" role="status">
          {notice}
        </p>
      ) : null}

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">Profile</h2>
        <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-slate-500">Display name</dt>
            <dd className="text-slate-800">{user?.displayName ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Email</dt>
            <dd className="text-slate-800">{user?.email ?? '—'}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Sign-in method</dt>
            <dd className="text-slate-800">{user?.authProvider === 'google' ? 'Google' : 'Email & password'}</dd>
          </div>
          <div>
            <dt className="text-xs text-slate-500">Session</dt>
            <dd className="text-slate-800">{user?.isDemo ? 'Demo session (fictional data)' : 'Real session'}</dd>
          </div>
        </dl>
        <p className="mt-3 text-xs text-slate-400">
          Authentication settings such as changing your password are handled by the backend in a later phase.
        </p>
      </Card>

      <Card className="p-5">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Connected Gmail accounts</h2>
          {account?.status === 'connected' ? (
            <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700">
              Connected
            </span>
          ) : (
            <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-700">
              Not connected
            </span>
          )}
        </div>

        {account ? (
          <div className="mt-3 space-y-3">
            <div className="rounded-lg border border-slate-200 p-3">
              <p className="text-sm font-medium text-slate-800">{account.address}</p>
              <p className="mt-0.5 text-xs text-slate-500">
                Last synced: {account.lastSyncedAt ? formatDateTime(account.lastSyncedAt) : 'never'}
              </p>
              <p className="mt-1 text-xs text-slate-400">Scopes: {account.grantedScopes.join(', ')}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                className="btn-secondary"
                disabled={sync.isPending || account.status !== 'connected'}
                onClick={() => sync.mutate(account.id)}
              >
                <RefreshCw className="h-4 w-4" aria-hidden /> {sync.isPending ? 'Syncing…' : 'Sync now'}
              </button>
              {account.status === 'connected' ? (
                <button type="button" className="btn-secondary" disabled={disconnect.isPending} onClick={() => disconnect.mutate(account.id)}>
                  <Unlink className="h-4 w-4" aria-hidden /> Disconnect
                </button>
              ) : (
                <button type="button" className="btn-primary" disabled={connect.isPending} onClick={() => connect.mutate()}>
                  <Link2 className="h-4 w-4" aria-hidden /> Reconnect
                </button>
              )}
            </div>
          </div>
        ) : (
          <button type="button" className="btn-primary mt-3" disabled={connect.isPending} onClick={() => connect.mutate()}>
            <Link2 className="h-4 w-4" aria-hidden /> {apiMode === 'backend' ? 'Connect Gmail' : 'Connect Gmail (demo)'}
          </button>
        )}

        {syncEvents?.length ? (
          <div className="mt-4">
            <h3 className="text-xs font-medium uppercase tracking-wide text-slate-500">Recent sync activity</h3>
            <ul className="mt-2 space-y-1 text-xs text-slate-500">
              {syncEvents.slice(0, 4).map((event) => (
                <li key={`${event.at}-${event.message}`}>
                  {formatDateTime(event.at)} — {event.message} ({event.status})
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </Card>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">Classification & notifications</h2>
        <div className="mt-3 space-y-4">
          <label className="block text-sm font-medium text-slate-700">
            Default view
            <select
              className="input mt-1 max-w-xs"
              value={preferences.defaultView}
              onChange={(e) => updatePrefs.mutate({ defaultView: e.target.value as 'priority' | 'all' })}
            >
              <option value="priority">Priority inbox</option>
              <option value="all">All emails</option>
            </select>
          </label>

          <label className="block text-sm font-medium text-slate-700">
            Review threshold ({preferences.reviewThreshold.toFixed(2)})
            <input
              type="range"
              min={0.3}
              max={0.9}
              step={0.05}
              value={preferences.reviewThreshold}
              className="mt-2 block w-full max-w-xs"
              onChange={(e) => updatePrefs.mutate({ reviewThreshold: Number(e.target.value) })}
            />
            <span className="mt-1 block text-xs text-slate-400">
              Classifications below this confidence are flagged for review.
            </span>
          </label>

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium text-slate-700">Notifications</legend>
            {(
              [
                ['emailDigest', 'Daily email digest'],
                ['highPriorityPush', 'High-priority alerts'],
                ['reviewReminders', 'Review reminders'],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex items-center gap-2 text-sm text-slate-600">
                <input
                  type="checkbox"
                  checked={preferences.notifications[key]}
                  onChange={(e) => updatePrefs.mutate({ notifications: { ...preferences.notifications, [key]: e.target.checked } })}
                />
                {label}
              </label>
            ))}
          </fieldset>
          <p className="text-xs text-slate-400">Notification delivery is not wired to a provider in this phase.</p>
        </div>
      </Card>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">AI processing consent</h2>
        <p className="mt-1 text-sm text-slate-600">
          External AI classification is disabled by default. No email content leaves your device until you enable it,
          and no provider is selected yet.
        </p>
        <label className="mt-3 flex items-start gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            className="mt-0.5"
            checked={preferences.aiConsent}
            onChange={(e) => updatePrefs.mutate({ aiConsent: e.target.checked })}
          />
          <span>
            I consent to sending the minimum necessary email metadata to an approved AI provider <em>(not yet available — no provider is activated in this build)</em>.
          </span>
        </label>
        <p className="mt-2 text-xs text-slate-400">
          {preferences.aiConsent
            ? 'Consent recorded. It will apply once a reviewed provider is enabled.'
            : 'Consent not given. Classification currently uses the local rules engine only.'}
        </p>
      </Card>

      <Card className="p-5">
        <h2 className="text-sm font-semibold text-slate-900">Data & privacy</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="btn-secondary" onClick={exportData}>
            <Download className="h-4 w-4" aria-hidden /> Export my data
          </button>
          <button type="button" className="btn-secondary" disabled={resetDemo.isPending} onClick={() => resetDemo.mutate()}>
            <RefreshCw className="h-4 w-4" aria-hidden /> Reset demo data
          </button>
        </div>
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3">
          <p className="text-sm font-medium text-red-800">Delete all data</p>
          <p className="mt-1 text-xs text-red-700">
            Removes local demo data, classifications, preferences and disconnects accounts. This cannot be undone.
          </p>
          {confirmDelete ? (
            <div className="mt-2 flex gap-2">
              <button type="button" className="btn bg-red-600 text-white hover:bg-red-700" onClick={deleteData}>
                <Trash2 className="h-4 w-4" aria-hidden /> Yes, delete everything
              </button>
              <button type="button" className="btn-secondary" onClick={() => setConfirmDelete(false)}>
                Cancel
              </button>
            </div>
          ) : (
            <button type="button" className="btn-secondary mt-2" onClick={() => setConfirmDelete(true)}>
              Delete all data
            </button>
          )}
        </div>
        <p className="mt-4 flex items-center gap-1.5 text-xs text-slate-400">
          <Check className="h-3.5 w-3.5" aria-hidden /> Read-only Gmail access · no message bodies stored · no mailbox
          modifications
        </p>
      </Card>
    </div>
  )
}
