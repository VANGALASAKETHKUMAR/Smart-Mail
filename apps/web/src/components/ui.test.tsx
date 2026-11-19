import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Landing from '@/pages/Landing'
import { CategoryBadge, ConfidenceMeter, PriorityBadge } from '@/components/ui'

function renderWithProviders(ui: React.ReactElement) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Landing page', () => {
  it('renders the value proposition and primary calls to action', () => {
    renderWithProviders(<Landing />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/never miss the email/i)
    expect(screen.getByRole('link', { name: /create an account/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /explore the demo/i })).toBeInTheDocument()
  })

  it('communicates privacy-first messaging', () => {
    renderWithProviders(<Landing />)
    expect(screen.getAllByText(/read-only gmail access/i).length).toBeGreaterThan(0)
  })
})

describe('classification badges', () => {
  it('shows "N/A" for a null priority instead of normal', () => {
    render(<PriorityBadge priority={null} />)
    expect(screen.getByText('N/A')).toBeInTheDocument()
  })

  it('labels high priority as High', () => {
    render(<PriorityBadge priority="RED" />)
    expect(screen.getByText('High')).toBeInTheDocument()
  })

  it('renders a category name', () => {
    render(<CategoryBadge category="Suspected Phishing" />)
    expect(screen.getByText('Suspected Phishing')).toBeInTheDocument()
  })

  it('renders a confidence percentage', () => {
    render(<ConfidenceMeter value={0.8} />)
    expect(screen.getByText('80%')).toBeInTheDocument()
  })
})
