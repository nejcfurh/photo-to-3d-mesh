export type JobStatus =
  | 'queued'
  | 'preprocessing'
  | 'generating'
  | 'baking'
  | 'done'
  | 'failed'
  | 'cancelled'

export interface GenerationJob {
  id: string
  status: JobStatus
  /** 0..1 across the whole run */
  progress: number
  cutoutUrl?: string
  glbUrl?: string
  error?: string
}

export interface PrintReport {
  status: 'healthy' | 'warning' | 'error'
  triangles: number
  watertight: boolean
  volumeMm3: number
  nonManifoldEdges: number
  boundaryEdges: number
  dimensionsMm: number[]
  componentsRemoved: number
  /** 0..1 — how much of the generated shape the printable mesh reproduces. */
  surfaceCoverage: number
  /** 95th-percentile surface deviation, in voxels. */
  surfaceDeviationVox: number
  volumeRatio: number
  /** Smoothing was steered by the baked metallic-roughness map. */
  materialGuided: boolean
}

export interface PrintResult {
  stlUrl: string
  report: PrintReport
}

export interface PrintOptions {
  targetHeightMm?: number
  origin?: 'bottom' | 'center'
}

export interface GenerationClient {
  /** Returns the job id. Throws BusyError when the single worker is occupied. */
  create(photo: File): Promise<string>
  get(id: string): Promise<GenerationJob>
  cancel(id: string): Promise<void>
  /** Repair + scale the finished mesh into a print-ready STL. */
  makePrintable(id: string, opts?: PrintOptions): Promise<PrintResult>
}

export class BusyError extends Error {
  constructor() {
    super('A generation is already running')
    this.name = 'BusyError'
  }
}
