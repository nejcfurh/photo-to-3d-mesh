const SIZE = 180
const STROKE = 6
const RADIUS = (SIZE - STROKE) / 2
const CIRCUMFERENCE = 2 * Math.PI * RADIUS

interface ProgressRingProps {
  /** 0..1 */
  progress: number
  label: string
  onCancel: () => void
}

export function ProgressRing({ progress, label, onCancel }: ProgressRingProps) {
  const clamped = Math.max(0, Math.min(progress, 1))
  const offset = CIRCUMFERENCE * (1 - clamped)

  return (
    <div className="flex flex-col items-center gap-4.5" role="status" aria-live="polite">
      <div className="relative h-[180px] w-[180px]">
        <svg width={SIZE} height={SIZE} viewBox={`0 0 ${SIZE} ${SIZE}`}>
          <circle
            className="fill-none stroke-line"
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={RADIUS}
            strokeWidth={STROKE}
          />
          <circle
            className="fill-none stroke-accent transition-[stroke-dashoffset] duration-1000 ease-linear"
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={RADIUS}
            strokeWidth={STROKE}
            strokeLinecap="round"
            strokeDasharray={CIRCUMFERENCE}
            strokeDashoffset={offset}
            transform={`rotate(-90 ${SIZE / 2} ${SIZE / 2})`}
          />
        </svg>
        <div
          className="absolute inset-[26px] animate-spin rounded-full border-[3px] border-transparent border-t-accent/55 border-r-accent/25 motion-reduce:animate-none motion-reduce:border-accent/25"
          aria-hidden
        />
        <div className="absolute inset-0 grid place-items-center text-[28px] font-semibold tabular-nums">
          {Math.round(clamped * 100)}%
        </div>
      </div>
      <p className="text-[15px] text-muted">{label}</p>
      <button
        className="btn btn-ghost hover:border-red-500 hover:bg-red-500/10 hover:text-red-500 hover:opacity-100"
        onClick={onCancel}
      >
        Cancel
      </button>
    </div>
  )
}
