import { BusyError } from './types'
import type { GenerationClient, GenerationJob, JobStatus, PrintReport } from './types'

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

  async makePrintable(id, opts = {}) {
    const res = await fetch(`${BASE}/generations/${id}/printable`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        target_height_mm: opts.targetHeightMm ?? 50,
        origin: opts.origin ?? 'bottom',
      }),
    })
    if (!res.ok) {
      let detail = `Print prep failed (HTTP ${res.status})`
      try {
        const body = (await res.json()) as { detail?: string }
        if (body.detail) detail = body.detail
      } catch {
        // non-JSON error body — keep the status-based message
      }
      throw new Error(detail)
    }
    const dto = (await res.json()) as {
      stl_url: string
      report: {
        status: PrintReport['status']
        triangles: number
        watertight: boolean
        volume_mm3: number
        non_manifold_edges: number
        boundary_edges: number
        dimensions_mm: number[]
        components_removed: number
        surface_coverage: number
        surface_deviation_vox: number
        volume_ratio: number
        material_guided: boolean
      }
    }
    return {
      stlUrl: `${BASE}${dto.stl_url}`,
      report: {
        status: dto.report.status,
        triangles: dto.report.triangles,
        watertight: dto.report.watertight,
        volumeMm3: dto.report.volume_mm3,
        nonManifoldEdges: dto.report.non_manifold_edges,
        boundaryEdges: dto.report.boundary_edges,
        dimensionsMm: dto.report.dimensions_mm,
        componentsRemoved: dto.report.components_removed,
        surfaceCoverage: dto.report.surface_coverage,
        surfaceDeviationVox: dto.report.surface_deviation_vox,
        volumeRatio: dto.report.volume_ratio,
        materialGuided: dto.report.material_guided,
      },
    }
  },
}
