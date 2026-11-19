import { Link, useNavigate } from 'react-router-dom'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { queryKeys } from '@/hooks/queries'

const characterClasses = (value: string): number =>
  [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((pattern) => pattern.test(value)).length

const schema = z
  .object({
    displayName: z.string().min(2, 'Please enter your name'),
    email: z.string().email('Enter a valid email address'),
    password: z
      .string()
      .min(10, 'Use at least 10 characters')
      .refine(
        (value) => characterClasses(value) >= 3,
        'Use at least three of: uppercase, lowercase, number, symbol',
      ),
    confirmPassword: z.string(),
  })
  .refine((data) => data.password === data.confirmPassword, {
    message: 'Passwords do not match',
    path: ['confirmPassword'],
  })

type FormValues = z.infer<typeof schema>

export default function Register() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { displayName: '', email: '', password: '', confirmPassword: '' },
  })

  const createAccount = useMutation({
    mutationFn: (values: FormValues) => api.register(values.displayName, values.email, values.password),
    onSuccess: async () => {
      await qc.invalidateQueries({ queryKey: queryKeys.session })
      navigate('/onboarding', { replace: true })
    },
  })

  const onSubmit = handleSubmit((values) => createAccount.mutate(values))

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-10">
      <div className="w-full max-w-md">
        <Link to="/" className="mb-6 flex items-center justify-center gap-2">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-sm font-bold text-white">S</span>
          <span className="text-lg font-semibold text-slate-900">SmartMail AI</span>
        </Link>

        <div className="card p-6 sm:p-8">
          <h1 className="text-xl font-semibold text-slate-900">Create your account</h1>
          <p className="mt-1 text-sm text-slate-500">Start prioritizing your inbox in a minute.</p>

          <form className="mt-6 space-y-4" onSubmit={onSubmit} noValidate>
            <div>
              <label className="label" htmlFor="displayName">
                Full name
              </label>
              <input id="displayName" className="input" autoComplete="name" {...register('displayName')} />
              {errors.displayName ? <p className="mt-1 text-xs text-red-600">{errors.displayName.message}</p> : null}
            </div>
            <div>
              <label className="label" htmlFor="email">
                Email address
              </label>
              <input id="email" type="email" className="input" autoComplete="email" {...register('email')} />
              {errors.email ? <p className="mt-1 text-xs text-red-600">{errors.email.message}</p> : null}
            </div>
            <div>
              <label className="label" htmlFor="password">
                Password
              </label>
              <input id="password" type="password" className="input" autoComplete="new-password" {...register('password')} />
              {errors.password ? <p className="mt-1 text-xs text-red-600">{errors.password.message}</p> : null}
              <p className="mt-1 text-xs text-slate-400">
                At least 10 characters with three of: uppercase, lowercase, number, symbol. Hashed with Argon2id.
              </p>
            </div>
            <div>
              <label className="label" htmlFor="confirmPassword">
                Confirm password
              </label>
              <input
                id="confirmPassword"
                type="password"
                className="input"
                autoComplete="new-password"
                {...register('confirmPassword')}
              />
              {errors.confirmPassword ? <p className="mt-1 text-xs text-red-600">{errors.confirmPassword.message}</p> : null}
            </div>

            {createAccount.isError ? (
              <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">
                {(createAccount.error as Error).message}
              </p>
            ) : null}

            <button type="submit" className="btn-primary w-full" disabled={isSubmitting || createAccount.isPending}>
              {createAccount.isPending ? 'Creating account…' : 'Create account'}
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-slate-600">
            Already have an account?{' '}
            <Link to="/login" className="link">
              Sign in
            </Link>
          </p>
        </div>
      </div>
    </div>
  )
}
