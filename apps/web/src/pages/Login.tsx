import { Link, useLocation, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { queryKeys } from '@/hooks/queries'

const schema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(6, 'Password must be at least 6 characters'),
})

type FormValues = z.infer<typeof schema>

export default function Login() {
  const navigate = useNavigate()
  const location = useLocation()
  const qc = useQueryClient()
  const from = (location.state as { from?: string } | null)?.from ?? '/app'

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } })

  const login = useMutation({
    mutationFn: (values: FormValues) => api.login(values.email, values.password),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: queryKeys.session })
      navigate(from, { replace: true })
    },
  })

  const google = useMutation({
    mutationFn: () => api.loginWithGoogle(),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: queryKeys.session })
      navigate(from, { replace: true })
    },
  })

  const onSubmit = handleSubmit((values) => login.mutate(values))

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-md">
        <Link to="/" className="mb-6 flex items-center justify-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">S</span>
          <span className="text-lg font-semibold text-slate-900">SmartMail AI</span>
        </Link>

        <div className="card p-6 sm:p-8">
          <h1 className="text-xl font-semibold text-slate-900">Welcome back</h1>
          <p className="mt-1 text-sm text-slate-500">Sign in to review your prioritized inbox.</p>

          <button
            type="button"
            className="btn-secondary mt-6 w-full"
            onClick={() => google.mutate()}
            disabled={google.isPending}
          >
            <span aria-hidden className="text-base font-bold text-brand-600">G</span>
            {google.isPending ? 'Connecting…' : 'Continue with Google'}
          </button>

          <div className="my-5 flex items-center gap-3 text-xs text-slate-400">
            <span className="h-px flex-1 bg-slate-200" /> or <span className="h-px flex-1 bg-slate-200" />
          </div>

          <form className="space-y-4" onSubmit={onSubmit} noValidate>
            <div>
              <label className="label" htmlFor="email">
                Email address
              </label>
              <input id="email" type="email" autoComplete="email" className="input" {...register('email')} />
              {errors.email ? <p className="mt-1 text-xs text-red-600">{errors.email.message}</p> : null}
            </div>
            <div>
              <label className="label" htmlFor="password">
                Password
              </label>
              <input id="password" type="password" autoComplete="current-password" className="input" {...register('password')} />
              {errors.password ? <p className="mt-1 text-xs text-red-600">{errors.password.message}</p> : null}
            </div>

            {login.isError ? (
              <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">
                {(login.error as Error).message}
              </p>
            ) : null}

            <button type="submit" className="btn-primary w-full" disabled={isSubmitting || login.isPending}>
              {login.isPending ? 'Signing in…' : 'Sign in'}
            </button>
          </form>

          <p className="mt-4 text-center text-xs text-slate-400">
            Demo mode accepts any valid email and a 6+ character password. No real credentials are stored.
          </p>

          <p className="mt-6 text-center text-sm text-slate-600">
            New here?{' '}
            <Link to="/register" className="link">
              Create an account
            </Link>
          </p>
          <p className="mt-2 text-center text-xs text-slate-400">
            By continuing you agree to the privacy notice. Gmail access is requested separately and is read-only.
          </p>
        </div>
      </div>
    </div>
  )
}
