import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, apiMode, type EmailQuery } from '@/lib/api'
import type { Category, GmailAccount, Priority } from '@/lib/types'
import type { Preferences } from '@/lib/analytics'

export const queryKeys = {
  session: ['session'] as const,
  emails: (query: EmailQuery) => ['emails', query] as const,
  email: (id: string) => ['email', id] as const,
  summary: ['summary'] as const,
  analytics: ['analytics'] as const,
  preferences: ['preferences'] as const,
  accounts: ['accounts'] as const,
  syncEvents: ['sync-events'] as const,
}

export function useSession() {
  return useQuery({ queryKey: queryKeys.session, queryFn: api.getSession })
}

export function invalidateMailData(qc: ReturnType<typeof useQueryClient>) {
  void qc.invalidateQueries({ queryKey: ['emails'] })
  void qc.invalidateQueries({ queryKey: queryKeys.summary })
  void qc.invalidateQueries({ queryKey: queryKeys.analytics })
}

export function useEmails(query: EmailQuery, categories?: Category[]) {
  const scoped = categories && categories.length > 0
  return useQuery({
    queryKey: scoped ? [...queryKeys.emails(query), 'cats', categories.join(',')] : queryKeys.emails(query),
    queryFn: () => (scoped ? api.listEmailsForCategory(categories, query) : api.listEmails(query)),
  })
}

export function useEmail(id: string | undefined) {
  return useQuery({
    queryKey: queryKeys.email(id ?? 'none'),
    queryFn: () => api.getEmail(id ?? ''),
    enabled: Boolean(id),
  })
}

export function useSummary() {
  return useQuery({ queryKey: queryKeys.summary, queryFn: api.getSummary })
}

export function useAnalytics() {
  return useQuery({ queryKey: queryKeys.analytics, queryFn: api.getAnalytics })
}

export function usePreferences() {
  return useQuery({ queryKey: queryKeys.preferences, queryFn: api.getPreferences })
}

export function useUpdatePreferences() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (patch: Partial<Preferences>) => api.updatePreferences(patch),
    onSuccess: () => void qc.invalidateQueries({ queryKey: queryKeys.preferences }),
  })
}

export function useAccounts() {
  return useQuery({ queryKey: queryKeys.accounts, queryFn: api.listAccounts })
}

export function useSyncEvents() {
  return useQuery({ queryKey: queryKeys.syncEvents, queryFn: api.getSyncEvents })
}

export function useUpdateClassification() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({
      id,
      patch,
    }: {
      id: string
      patch: { category?: Category; priority?: Priority | null; verdict?: 'correct' | 'incorrect' }
    }) => api.updateClassification(id, patch),
    onSuccess: (_data, variables) => {
      invalidateMailData(qc)
      void qc.invalidateQueries({ queryKey: queryKeys.email(variables.id) })
    },
  })
}

export function useFeedback() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, verdict }: { id: string; verdict: 'correct' | 'incorrect' }) => api.submitFeedback(id, verdict),
    onSuccess: (_data, variables) => {
      invalidateMailData(qc)
      void qc.invalidateQueries({ queryKey: queryKeys.email(variables.id) })
    },
  })
}

export function useConnectGmail() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (): Promise<GmailAccount | undefined> => {
      if (apiMode === 'backend') {
        // Real Gmail: send the user to Google's consent screen. The result
        // arrives back on /oauth/gmail/callback, which forwards code + state
        // to POST /accounts/gmail/callback (server-side exchange).
        const { authorizationUrl } = await api.getGmailAuthUrl()
        window.location.assign(authorizationUrl)
        return undefined
      }
      return api.connectGmail()
    },
    onSuccess: (account) => {
      if (account) {
        void qc.invalidateQueries({ queryKey: queryKeys.accounts })
        invalidateMailData(qc)
      }
    },
  })
}

export function useDisconnectGmail() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (accountId: string) => api.disconnectGmail(accountId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.accounts })
      invalidateMailData(qc)
    },
  })
}

export function useSyncAccount() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (accountId: string) => api.syncAccount(accountId),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: queryKeys.accounts })
      void qc.invalidateQueries({ queryKey: queryKeys.syncEvents })
      invalidateMailData(qc)
    },
  })
}

export function useResetDemo() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api.resetDemoData(),
    onSuccess: () => {
      void qc.invalidateQueries()
    },
  })
}
