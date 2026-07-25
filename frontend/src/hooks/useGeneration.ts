import { useCallback, useEffect, useRef, useState } from 'react'
import { BusyError } from '../api'
import type { GenerationClient, GenerationJob } from '../api'

const POLL_MS = 1000

export type GenerationState =
  | { phase: 'idle' }
  | { phase: 'starting' }
  | { phase: 'running'; job: GenerationJob }
  | { phase: 'done'; job: GenerationJob }
  | { phase: 'failed'; message: string }

export function useGeneration(client: GenerationClient) {
  const [state, setState] = useState<GenerationState>({ phase: 'idle' })
  const jobIdRef = useRef<string | null>(null)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const aliveRef = useRef(true)
  const startingRef = useRef(false)

  useEffect(() => {
    aliveRef.current = true
    return () => {
      aliveRef.current = false
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [])

  const poll = useCallback(
    async (id: string) => {
      try {
        const job = await client.get(id)
        // a reset/new job may have raced this response — drop it if stale
        if (!aliveRef.current || jobIdRef.current !== id) return
        if (job.status === 'done') {
          jobIdRef.current = null
          setState({ phase: 'done', job })
          return
        }
        if (job.status === 'failed') {
          jobIdRef.current = null
          setState({ phase: 'failed', message: job.error ?? 'Generation failed' })
          return
        }
        if (job.status === 'cancelled') {
          jobIdRef.current = null
          setState({ phase: 'idle' })
          return
        }
        setState({ phase: 'running', job })
      } catch {
        // transient poll error — keep the last state and retry next tick
        if (!aliveRef.current || jobIdRef.current !== id) return
      }
      timerRef.current = setTimeout(() => void poll(id), POLL_MS)
    },
    [client],
  )

  const start = useCallback(
    async (photo: File) => {
      // A second submit while the upload is in flight would race the single
      // worker and come back as a spurious "already running" failure.
      if (startingRef.current || jobIdRef.current) return
      startingRef.current = true
      setState({ phase: 'starting' })
      try {
        const id = await client.create(photo)
        if (!aliveRef.current) return
        jobIdRef.current = id
        void poll(id)
      } catch (err) {
        if (!aliveRef.current) return
        setState({
          phase: 'failed',
          message:
            err instanceof BusyError
              ? 'A generation is already running — wait for it to finish.'
              : 'Could not start the generation. Is the backend running?',
        })
      } finally {
        startingRef.current = false
      }
    },
    [client, poll],
  )

  /** Asks the server to cancel; polling keeps going until it reports `cancelled`. */
  const cancel = useCallback(async () => {
    const id = jobIdRef.current
    if (id) await client.cancel(id).catch(() => {})
  }, [client])

  const reset = useCallback(() => {
    jobIdRef.current = null
    startingRef.current = false
    if (timerRef.current) clearTimeout(timerRef.current)
    setState({ phase: 'idle' })
  }, [])

  return { state, start, cancel, reset }
}
