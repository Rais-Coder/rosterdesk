import { createClient } from '@supabase/supabase-js'

const project = import.meta.env.VITE_SUPABASE_URL as string | undefined
const key = import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY as string | undefined
const apiUrl = (import.meta.env.VITE_API_BASE_URL as string | undefined ?? 'http://localhost:8000/api/v1').replace(/\/$/, '')
export const supabase = project && key ? createClient(project, key, {
  auth: { persistSession: false, autoRefreshToken: true, detectSessionInUrl: false },
}) : null

export async function api<T>(token: string, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl + path, {
    ...init, headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'Request failed (' + response.status + ')')
  }
  return response.json() as Promise<T>
}

export async function downloadRoster(token: string, workspace: string, roster: string) {
  const response = await fetch(apiUrl + '/workspaces/' + workspace + '/rosters/' + roster + '/export', {
    headers: { Authorization: 'Bearer ' + token },
  })
  if (!response.ok) throw new Error('Export failed')
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = 'roster.csv'
  link.click()
  URL.revokeObjectURL(url)
}
