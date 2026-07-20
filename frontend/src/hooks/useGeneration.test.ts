import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { BusyError } from '../api'
import type { GenerationClient, GenerationJob } from '../api'
import { useGeneration } from './useGeneration'

function job(partial: Partial<GenerationJob>): GenerationJob {
  return { id: 'job-1', status: 'queued', progress: 0, ...partial }
}

function clientWithStatuses(statuses: GenerationJob[]): GenerationClient {
  let call = 0
  return {
    create: vi.fn().mockResolvedValue('job-1'),
    get: vi.fn().mockImplementation(() => {
      const next = statuses[Math.min(call, statuses.length - 1)]
      call += 1
      return Promise.resolve(next)
    }),
    cancel: vi.fn().mockResolvedValue(undefined),
    makePrintable: vi.fn(),
  }
}

const photo = new File(['x'], 'photo.jpg', { type: 'image/jpeg' })

describe('useGeneration', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('walks a job from start through progress to done', async () => {
    const client = clientWithStatuses([
      job({ status: 'generating', progress: 0.4 }),
      job({ status: 'done', progress: 1, glbUrl: '/api/generations/job-1/model.glb' }),
    ])
    const { result } = renderHook(() => useGeneration(client))

    await act(() => result.current.start(photo))
    expect(result.current.state).toMatchObject({
      phase: 'running',
      job: { status: 'generating', progress: 0.4 },
    })

    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(result.current.state).toMatchObject({
      phase: 'done',
      job: { glbUrl: '/api/generations/job-1/model.glb' },
    })
  })

  it('reports a busy backend as a distinct failure message', async () => {
    const client: GenerationClient = {
      create: vi.fn().mockRejectedValue(new BusyError()),
      get: vi.fn(),
      cancel: vi.fn(),
      makePrintable: vi.fn(),
    }
    const { result } = renderHook(() => useGeneration(client))

    await act(() => result.current.start(photo))
    expect(result.current.state).toMatchObject({ phase: 'failed' })
    expect((result.current.state as { message: string }).message).toContain('already running')
  })

  it('surfaces job failure with the server error message', async () => {
    const client = clientWithStatuses([
      job({ status: 'failed', error: 'GPU watchdog killed the run' }),
    ])
    const { result } = renderHook(() => useGeneration(client))

    await act(() => result.current.start(photo))
    expect(result.current.state).toEqual({
      phase: 'failed',
      message: 'GPU watchdog killed the run',
    })
  })

  it('returns to idle once the server confirms cancellation', async () => {
    const client = clientWithStatuses([
      job({ status: 'generating', progress: 0.2 }),
      job({ status: 'cancelled', progress: 0.2 }),
    ])
    const { result } = renderHook(() => useGeneration(client))

    await act(() => result.current.start(photo))
    expect(result.current.state).toMatchObject({ phase: 'running' })

    await act(() => result.current.cancel())
    expect(client.cancel).toHaveBeenCalledWith('job-1')

    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(result.current.state).toEqual({ phase: 'idle' })
  })

  it('keeps polling through a transient network error', async () => {
    let call = 0
    const client: GenerationClient = {
      create: vi.fn().mockResolvedValue('job-1'),
      get: vi.fn().mockImplementation(() => {
        call += 1
        if (call === 1) return Promise.reject(new Error('network blip'))
        return Promise.resolve(job({ status: 'done', progress: 1, glbUrl: '/m.glb' }))
      }),
      cancel: vi.fn(),
      makePrintable: vi.fn(),
    }
    const { result } = renderHook(() => useGeneration(client))

    await act(() => result.current.start(photo))
    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(result.current.state).toMatchObject({ phase: 'done' })
  })

  it('stops polling after unmount', async () => {
    const client = clientWithStatuses([job({ status: 'generating', progress: 0.1 })])
    const { result, unmount } = renderHook(() => useGeneration(client))

    await act(() => result.current.start(photo))
    const callsBeforeUnmount = vi.mocked(client.get).mock.calls.length
    unmount()

    await act(() => vi.advanceTimersByTimeAsync(5000))
    expect(vi.mocked(client.get).mock.calls.length).toBe(callsBeforeUnmount)
  })
})
