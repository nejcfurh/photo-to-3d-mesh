import { BusyError } from './types'
import type { GenerationClient, GenerationJob, JobStatus } from './types'

const BASE = '/api'

interface JobDto {
  id: string
  status: JobStatus
  progress: number
  cutout_url?: string | null
  glb_url?: string | null
  error?: string | null
}

/** Artifact paths come back rooted at the backend (`/files/...`); route them
 *  through the same `/api` proxy the JSON calls use. */
const withBase = (path: string | null | undefined) =>
  path ? `${BASE}${path}` : undefined

function toJob(dto: JobDto): GenerationJob {
  return {
    id: dto.id,
    status: dto.status,
    progress: dto.progress,
    cutoutUrl: withBase(dto.cutout_url),
    glbUrl: withBase(dto.glb_url),
    error: dto.error ?? undefined,
  }
}

export const httpClient: GenerationClient = {
  async create(photo) {
    const body = new FormData()
    body.append('photo', photo)
    const res = await fetch(`${BASE}/generations`, { method: 'POST', body })
    if (res.status === 409) throw new BusyError()
    if (!res.ok) throw new Error(`Upload failed (HTTP ${res.status})`)
    const dto = (await res.json()) as { id: string }
    return dto.id
  },

  async get(id) {
    const res = await fetch(`${BASE}/generations/${id}`)
    if (!res.ok) throw new Error(`Status check failed (HTTP ${res.status})`)
    return toJob((await res.json()) as JobDto)
  },

  async cancel(id) {
    await fetch(`${BASE}/generations/${id}`, { method: 'DELETE' })
  },
}
