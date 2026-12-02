import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiFetch } from './client'

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('apiFetch startup retries', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('retries GET on 5xx (proxy error during scan) and then succeeds', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(500, { detail: 'Internal Server Error' }))
      .mockResolvedValueOnce(jsonResponse(502, {}))
      .mockResolvedValueOnce(jsonResponse(200, [{ id: 1 }]))
    vi.stubGlobal('fetch', fetchMock)

    const pending = apiFetch<Array<{ id: number }>>('/api/novels')
    await vi.runAllTimersAsync()
    await expect(pending).resolves.toEqual([{ id: 1 }])
    expect(fetchMock).toHaveBeenCalledTimes(3)
  })

  it('gives up on a GET after the backoff budget with a Vietnamese message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(503, {})))
    const pending = apiFetch('/api/novels')
    const assertion = expect(pending).rejects.toMatchObject({
      name: 'ApiError',
      status: 503,
      message: expect.stringContaining('Máy chủ đang khởi động'),
    })
    await vi.runAllTimersAsync()
    await assertion
  })

  it('never retries 401 and state-changing methods', async () => {
    const assign = vi.fn()
    Object.defineProperty(window, 'location', { value: { assign: assign }, writable: true })
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(401, {}))
    vi.stubGlobal('fetch', fetchMock)
    await expect(apiFetch('/api/novels')).rejects.toBeInstanceOf(ApiError)
    // one call for the request, one for the refresh probe; no retry loop
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(assign).toHaveBeenCalledWith('/login')

    fetchMock.mockClear()
    fetchMock.mockResolvedValue(jsonResponse(500, {}))
    const put = apiFetch('/api/progress', { method: 'PUT', body: '{}' })
    await expect(put).rejects.toBeInstanceOf(ApiError)
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })
})