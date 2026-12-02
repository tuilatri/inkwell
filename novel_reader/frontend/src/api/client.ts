export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message)
    this.name = 'ApiError'
  }
}

// The API can take ~2 minutes to answer while it scans content and rebuilds the
// FTS index on first run (e.g. right after a Docker session). Vite's proxy then
// returns 500/502, so GET-style calls are retried a few times before giving up.
const RETRY_BACKOFF_MS = [1000, 2000, 3000]

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

async function refreshSession(): Promise<boolean> {
  try {
    const response = await fetch('/api/auth/refresh', {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
    })
    return response.ok
  } catch {
    return false
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}, retried = false): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('X-Requested-With', 'XMLHttpRequest')
  if (init.body instanceof FormData === false && init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const isRetriable = !init.method || init.method.toUpperCase() === 'GET'

  for (let attempt = 0; ; attempt += 1) {
    let response: Response
    try {
      response = await fetch(path, {
        ...init,
        headers,
        credentials: 'include',
      })
    } catch {
      if (isRetriable && attempt < RETRY_BACKOFF_MS.length) {
        await sleep(RETRY_BACKOFF_MS[attempt])
        continue
      }
      throw new ApiError(0, isRetriable ? 'Máy chủ đang khởi động, chưa phản hồi' : 'Kết nối thất bại')
    }

    if (response.status === 401 && !path.endsWith('/auth/login') && !path.endsWith('/auth/refresh')) {
      // Access token expired: rotate the refresh cookie once, then replay the call.
      if (!retried && (await refreshSession())) {
        return apiFetch<T>(path, init, true)
      }
      window.location.assign('/login')
      throw new ApiError(401, 'not authenticated')
    }
    if (response.status >= 500 && isRetriable && attempt < RETRY_BACKOFF_MS.length) {
      await sleep(RETRY_BACKOFF_MS[attempt])
      continue
    }
    if (!response.ok) {
      const detail = await response.text().catch(() => '')
      const message = isRetriable && response.status >= 500
        ? 'Máy chủ đang khởi động hoặc gặp sự cố, thử lại sau ít phút'
        : detail || response.statusText
      throw new ApiError(response.status, message)
    }
    const contentType = response.headers.get('content-type') || ''
    return (contentType.includes('application/json') ? response.json() : response.text()) as Promise<T>
  }
}