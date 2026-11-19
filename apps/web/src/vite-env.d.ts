/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** `demo` (default) or `backend`. */
  readonly VITE_API_MODE?: 'demo' | 'backend'
  /** Base URL for the backend API, e.g. http://localhost:8000/api/v1 */
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
