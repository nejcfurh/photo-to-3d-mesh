import { useRef, useState } from 'react'
import type { DragEvent } from 'react'

const ACCEPTED = ['image/png', 'image/jpeg']

interface UploadZoneProps {
  file: File | null
  previewUrl: string | null
  /** A generation is being submitted — block a second one. */
  busy?: boolean
  onSelect: (file: File) => void
  onGenerate: () => void
}

export function UploadZone({
  file,
  previewUrl,
  busy = false,
  onSelect,
  onGenerate,
}: UploadZoneProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)

  const pick = (candidate: File | undefined) => {
    if (candidate && ACCEPTED.includes(candidate.type)) onSelect(candidate)
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDragging(false)
    pick(e.dataTransfer.files[0])
  }

  // The row is a drop target only — the two controls inside it are real
  // buttons. Nesting a <button> inside a role="button" made Enter on Generate
  // bubble up and open the file picker as well.
  return (
    <div
      className={`mt-3 flex w-full max-w-[640px] items-center gap-3.5 rounded-[28px] border bg-surface-2/80 py-3.5 pr-3.5 pl-4.5 shadow-[var(--shadow)] backdrop-blur-xl transition-[box-shadow,border-color] ${
        dragging
          ? 'border-accent shadow-[0_0_0_3px_color-mix(in_srgb,var(--accent)_18%,transparent)]'
          : 'border-line hover:border-accent'
      }`}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED.join(',')}
        hidden
        onChange={(e) => pick(e.target.files?.[0] ?? undefined)}
      />

      <button
        type="button"
        className="flex min-w-0 flex-1 cursor-pointer items-center gap-3.5 rounded-[20px] bg-transparent text-left"
        onClick={() => inputRef.current?.click()}
      >
        {previewUrl ? (
          <img className="h-11 w-11 rounded-xl object-cover" src={previewUrl} alt="Selected photo" />
        ) : (
          <span className="text-xl text-muted" aria-hidden>
            ＋
          </span>
        )}
        <span className="min-w-0 flex-1 truncate text-[15px] text-muted">
          {file
            ? file.name
            : 'Drop a photo here, or click to browse — one object, filling the frame'}
        </span>
      </button>

      <button
        type="button"
        className="h-11 shrink-0 cursor-pointer rounded-full bg-accent px-5 text-[13px] font-semibold tracking-[0.12em] text-accent-fg uppercase transition enabled:active:scale-95 disabled:cursor-default disabled:opacity-35"
        disabled={!file || busy}
        onClick={onGenerate}
      >
        {busy ? 'Starting…' : 'Generate'}
      </button>
    </div>
  )
}
