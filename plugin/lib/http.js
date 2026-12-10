const LOOPBACK = new Set(['127.0.0.1', '::1', 'localhost'])

export function originAllowed(origin, requestHost = '') {
  if (!origin) return true
  let parsed
  try {
    parsed = new URL(origin)
  } catch {
    return false
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false
  const host = parsed.hostname.replace(/^\[|\]$/g, '')
  if (!LOOPBACK.has(host)) return false
  if (requestHost) {
    const rawHost = String(requestHost)
    const hostPart = rawHost.startsWith('[')
      ? rawHost.slice(1, rawHost.indexOf(']'))
      : rawHost.split(':')[0]
    if (hostPart !== host) {
      const localhostAlias = host === 'localhost' && (hostPart === '127.0.0.1' || hostPart === '::1')
      const ipv6Alias = host === '::1' && (hostPart === 'localhost' || hostPart === '127.0.0.1')
      if (!localhostAlias && !ipv6Alias) return false
    }
  }
  return true
}
