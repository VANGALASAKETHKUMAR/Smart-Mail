import { demoApi, applyQuery, type DemoApi, type EmailQuery } from './demo-api'
import { backendApi } from './backend-api'

/**
 * Selects the data source at build/run time.
 *
 * - `VITE_API_MODE=demo` (default) — in-browser localStorage demo, no backend.
 * - `VITE_API_MODE=backend` — talks to the FastAPI backend at
 *   `VITE_API_BASE_URL` (default `http://localhost:8000/api/v1`).
 *
 * Every page imports `api` from here, so switching modes needs no call-site
 * changes. Both implementations satisfy the same `DemoApi` interface.
 */
const mode = import.meta.env.VITE_API_MODE ?? 'demo'

export const api: DemoApi = mode === 'backend' ? backendApi : demoApi

export const apiMode: 'demo' | 'backend' = mode === 'backend' ? 'backend' : 'demo'

export { applyQuery }
export type { DemoApi, EmailQuery }
