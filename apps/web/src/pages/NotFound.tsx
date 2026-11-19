import { Link } from 'react-router-dom'

export default function NotFound() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-slate-50 px-4 text-center">
      <span className="text-4xl font-bold text-brand-600">404</span>
      <h1 className="text-lg font-semibold text-slate-900">Page not found</h1>
      <p className="max-w-sm text-sm text-slate-500">The page you are looking for does not exist or has moved.</p>
      <Link to="/" className="btn-primary">
        Back to home
      </Link>
    </div>
  )
}
