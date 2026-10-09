/** Shared by Vite and browser startup, so bad API configuration fails clearly. */
export function readClientConfig(env) {
  if (env.VITE_API_BASE_URL) {
    throw new Error('Use VITE_API_URL, not the removed VITE_API_BASE_URL variable')
  }
  const origin = (name, protocols) => {
    let url
    try { url = new URL(env[name]) } catch { throw new Error(`${name} must be an absolute URL`) }
    if (!protocols.includes(url.protocol) || url.username || url.password || url.search || url.hash || !['', '/'].includes(url.pathname)) {
      throw new Error(`${name} must be an origin with no credentials, path, query or fragment`)
    }
    return url.origin
  }
  const apiOrigin = origin('VITE_API_URL', ['http:', 'https:'])
  const websocketOrigin = env.VITE_WS_URL ? origin('VITE_WS_URL', ['ws:', 'wss:']) : apiOrigin.replace(/^http/, 'ws')
  const publishableKey = env.VITE_CLERK_PUBLISHABLE_KEY
  if (!publishableKey || !/^pk_(test|live)_/.test(publishableKey)) {
    throw new Error('Configure VITE_CLERK_PUBLISHABLE_KEY with your Clerk publishable key')
  }
  return { apiOrigin, websocketOrigin, publishableKey }
}
