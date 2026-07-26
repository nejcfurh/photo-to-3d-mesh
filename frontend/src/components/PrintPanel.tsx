import { useState } from 'react'
import { api } from '../api'
import type { PrintReport, PrintResult } from '../api'

type State =
  | { phase: 'idle' }
  | { phase: 'preparing' }
  | { phase: 'ready'; result: PrintResult }
  | { phase: 'error'; message: string }

const STATUS_STYLE: Record<PrintReport['status'], string> = {
  healthy: 'text-emerald-500',
  warning: 'text-amber-500',
  error: 'text-red-500',
}

const STATUS_LABEL: Record<PrintReport['status'], string> = {
  healthy: 'Print-ready',
  warning: 'Print-ready, minor issues',
  error: 'Not printable',
}

function Report({ report }: { report: PrintReport }) {
  const [w, d, h] = report.dimensionsMm
  return (
    <div className="flex flex-col gap-2 text-sm">
      <div className="flex items-center gap-2">
        <span className={`font-semibold ${STATUS_STYLE[report.status]}`}>
          {report.watertight ? '● ' : '○ '}
          {STATUS_LABEL[report.status]}
        </span>
        <span className="text-muted">· watertight {report.watertight ? 'yes' : 'no'}</span>
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-muted">
        <div className="flex justify-between">
          <dt>Size</dt>
          <dd className="text-fg tabular-nums">
            {w?.toFixed(0)}×{d?.toFixed(0)}×{h?.toFixed(0)} mm
          </dd>
        </div>
        <div className="flex justify-between">
          <dt>Triangles</dt>
          <dd className="text-fg tabular-nums">{report.triangles.toLocaleString()}</dd>
        </div>
        <div className="flex justify-between">
          <dt>Non-manifold</dt>
          <dd className="text-fg tabular-nums">{report.nonManifoldEdges}</dd>
        </div>
        <div className="flex justify-between">
          <dt>Open edges</dt>
          <dd className="text-fg tabular-nums">{report.boundaryEdges}</dd>
        </div>
        <div className="flex justify-between">
          <dt title="How much of the generated shape the printable mesh reproduces">
            Shape match
          </dt>
          <dd className="text-fg tabular-nums">
            {(report.surfaceCoverage * 100).toFixed(1)}%
          </dd>
        </div>
      </dl>
    </div>
  )
}

export function PrintPanel({ jobId }: { jobId: string }) {
  const [state, setState] = useState<State>({ phase: 'idle' })

  const prepare = async () => {
    setState({ phase: 'preparing' })
    try {
      setState({ phase: 'ready', result: await api.makePrintable(jobId) })
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Could not prepare the mesh.'
      setState({ phase: 'error', message })
    }
  }

  if (state.phase === 'ready') {
    return (
      <div className="panel flex w-full max-w-[420px] flex-col gap-4 p-5">
        <Report report={state.result.report} />
        <a className="btn btn-primary text-center" href={state.result.stlUrl} download="model.stl">
          Download STL
        </a>
      </div>
    )
  }

  return (
    <div className="flex flex-col items-center gap-2">
      <button
        className="btn btn-ghost"
        onClick={prepare}
        disabled={state.phase === 'preparing'}
      >
        {state.phase === 'preparing' ? 'Preparing for printing…' : 'Prepare for 3D printing'}
      </button>
      {state.phase === 'error' && (
        <p className="max-w-[420px] text-center text-sm text-red-500">{state.message}</p>
      )}
    </div>
  )
}
