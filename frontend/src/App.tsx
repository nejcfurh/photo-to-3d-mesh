import { useEffect, useState } from 'react'
import { api } from './api'
import type { JobStatus } from './api'
import { useGeneration } from './hooks/useGeneration'
import { UploadZone } from './components/UploadZone'
import { ProgressRing } from './components/ProgressRing'
import { ModelViewer } from './components/ModelViewer'
import { Background } from './components/Background'
import { PrintPanel } from './components/PrintPanel'

const STAGE_LABELS: Partial<Record<JobStatus, string>> = {
  queued: 'Waiting for the worker…',
  preprocessing: 'Removing background…',
  generating: 'Generating mesh…',
  baking: 'Baking textures…',
}

export default function App() {
  const { state, start, cancel, reset } = useGeneration(api)
  const [file, setFile] = useState<File | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)

  useEffect(() => {
    if (!file) return
    const url = URL.createObjectURL(file)
    setPreviewUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [file])

  const startOver = () => {
    setFile(null)
    setPreviewUrl(null)
    reset()
  }

  return (
    <div className="flex min-h-screen flex-col">
      <Background />
      <header className="px-7 py-5 font-mono text-lg font-semibold tracking-[0.12em] text-fg">
        <span className="text-accent text-xl">▲</span> photo→mesh
      </header>

      {/* -mt-16 keeps content optically centered despite the header */}
      <main className="-mt-16 flex flex-1 flex-col items-center justify-center gap-5 p-6">
        {(state.phase === 'idle' || state.phase === 'starting') && (
          <>
            <div className="flex flex-col items-center gap-4 text-center">
              <p className="font-mono text-[11px] tracking-[0.32em] text-muted uppercase">
                Trellis.2 · on-device · Metal
              </p>
              <h1 className="max-w-[16ch] text-5xl leading-[1.08] font-bold tracking-tight md:text-6xl">
                Turn a photo into a{' '}
                <span className="bg-linear-to-r from-accent to-accent-2 bg-clip-text text-transparent [text-shadow:0_0_48px_var(--title-glow)]">
                  3D mesh
                </span>
              </h1>
              <p className="max-w-[44ch] text-[15px] text-muted">
                Upload a photo of an object and get a textured, print-ready 3D model —
                generated entirely on this Mac.
              </p>
            </div>
            <UploadZone
              file={file}
              previewUrl={previewUrl}
              busy={state.phase === 'starting'}
              onSelect={setFile}
              onGenerate={() => file && void start(file)}
            />
            {state.phase === 'starting' && <p className="text-sm text-muted">Uploading…</p>}
          </>
        )}

        {state.phase === 'running' && (
          <ProgressRing
            progress={state.job.progress}
            label={STAGE_LABELS[state.job.status] ?? 'Working…'}
            onCancel={() => void cancel()}
          />
        )}

        {state.phase === 'done' && state.job.glbUrl && (
          <div className="flex w-full max-w-[720px] flex-col items-center gap-5">
            <ModelViewer url={state.job.glbUrl} />
            <div className="flex gap-3">
              <a className="btn btn-primary" href={state.job.glbUrl} download="model.glb">
                Download GLB
              </a>
              <button className="btn btn-ghost" onClick={startOver}>
                New photo
              </button>
            </div>
            <PrintPanel jobId={state.job.id} />
          </div>
        )}

        {state.phase === 'failed' && (
          <div className="flex flex-col items-center gap-3.5 text-center text-muted" role="alert">
            <p>{state.message}</p>
            <button className="btn btn-primary" onClick={startOver}>
              Try again
            </button>
          </div>
        )}
      </main>
    </div>
  )
}
