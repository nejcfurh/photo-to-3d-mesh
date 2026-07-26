import type { GenerationClient, GenerationJob } from './types'

/** Sentinel GLB url — ModelViewer renders a built-in placeholder mesh for it. */
export const MOCK_GLB_URL = 'mock:placeholder'

const RUN_MS = 12_000

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms))

let startedAt = 0
let cancelled = false

function jobAt(elapsed: number): GenerationJob {
  const base = { id: 'mock-job', progress: Math.min(elapsed / RUN_MS, 1) }
  if (cancelled) return { ...base, status: 'cancelled' }
  const t = elapsed / RUN_MS
  if (t >= 1) return { ...base, status: 'done', glbUrl: MOCK_GLB_URL }
  if (t < 0.15) return { ...base, status: 'preprocessing' }
  if (t < 0.8) return { ...base, status: 'generating' }
  return { ...base, status: 'baking' }
}

export const mockClient: GenerationClient = {
  async create() {
    await delay(300)
    startedAt = Date.now()
    cancelled = false
    return 'mock-job'
  },

  async get() {
    await delay(100)
    return jobAt(Date.now() - startedAt)
  },

  async cancel() {
    cancelled = true
  },

  async makePrintable(_id, opts = {}) {
    await delay(1400)
    const height = opts.targetHeightMm ?? 50
    const stl =
      'solid mock\nfacet normal 0 0 0\nouter loop\n' +
      'vertex 0 0 0\nvertex 1 0 0\nvertex 0 1 0\nendloop\nendfacet\nendsolid mock\n'
    return {
      stlUrl: `data:model/stl;charset=utf-8,${encodeURIComponent(stl)}`,
      report: {
        status: 'healthy',
        triangles: 148230,
        watertight: true,
        volumeMm3: 24.6,
        nonManifoldEdges: 0,
        boundaryEdges: 0,
        dimensionsMm: [32, 41, height],
        componentsRemoved: 7,
        surfaceCoverage: 1,
        surfaceDeviationVox: 1.02,
        volumeRatio: 0.977,
        materialGuided: true,
      },
    }
  },
}
