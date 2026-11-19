import { useParams, Navigate } from 'react-router-dom'
import { MailListPanel } from '@/components/MailListPanel'
import type { Category } from '@/lib/types'

const MAP: Record<string, { title: string; description: string; categories: Category[] }> = {
  academic: {
    title: 'Academic',
    description: 'Coursework, assignments, exams and deadlines.',
    categories: ['Academic'],
  },
  job: {
    title: 'Job & career',
    description: 'Interview invitations, recruiter outreach and application updates.',
    categories: ['Job/Career'],
  },
  finance: {
    title: 'Finance & billing',
    description: 'Statements, invoices, payments and alerts.',
    categories: ['Finance/Billing'],
  },
  personal: {
    title: 'Personal',
    description: 'Personal messages from friends and family.',
    categories: ['Personal'],
  },
  work: {
    title: 'Work',
    description: 'Workplace messages, meetings and deliverables.',
    categories: ['Work'],
  },
}

export default function CategoryView() {
  const { category } = useParams()
  const config = category ? MAP[category] : undefined
  if (!config) return <Navigate to="/app/emails" replace />

  return <MailListPanel title={config.title} description={config.description} categories={config.categories} />
}
