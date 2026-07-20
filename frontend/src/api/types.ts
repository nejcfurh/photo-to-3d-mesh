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

export interface GenerationClient {
  /** Returns the job id. Throws BusyError when the single worker is occupied. */
  create(photo: File): Promise<string>
  get(id: string): Promise<GenerationJob>
  cancel(id: string): Promise<void>
}

export class BusyError extends Error {
  constructor() {
    super('A generation is already running')
    this.name = 'BusyError'
  }
}
