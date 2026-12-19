/** Build-time guard for the actual hosting environment. Values are never logged. */
const api = process.env.VITE_API_BASE_URL
const project = process.env.VITE_SUPABASE_URL
const key = process.env.VITE_SUPABASE_PUBLISHABLE_KEY
function validUrl(value, suffix, pathname) {
  if (!value) return false
  try {
    const u = new URL(value)
    return u.protocol === 'https:' && u.hostname.endsWith(suffix) &&
      u.pathname.replace(/\/$/, '') === pathname && !u.username && !u.password &&
      !u.search && !u.hash && (!u.port || u.port === '443')
  } catch { return false }
}
if (!validUrl(api, '.onrender.com', '/api/v1') ||
    !validUrl(project, '.supabase.co', '') ||
    !key?.startsWith('sb_publishable_')) {
  console.error('Production build requires the approved HTTPS Render API, Supabase project URL and public publishable key.')
  process.exit(1)
}
console.log('Production public environment validated.')
