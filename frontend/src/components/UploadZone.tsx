import { useRef, useState } from 'react'
import type { DragEvent } from 'react'

const ACCEPTED = ['image/png', 'image/jpeg']

interface UploadZoneProps {
  file: File | null
  previewUrl: string | null
  onSelect: (file: File) => void
  onGenerate: () => void
}

export function UploadZone({ file, previewUrl, onSelect, onGenerate }: UploadZoneProps) {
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

  return (
    <div
      className={`mt-3 flex w-full max-w-[640px] cursor-pointer items-center gap-3.5 rounded-[28px] border bg-surface-2/80 py-3.5 pr-3.5 pl-4.5 shadow-[var(--shadow)] backdrop-blur-xl transition-shadow ${
        dragging
          ? 'border-accent shadow-[0_0_0_3px_color-mix(in_srgb,var(--accent)_18%,transparent)]'
          : 'border-line hover:border-accent'
      }`}
      onClick={() => inputRef.current?.click()}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={onDrop}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click()
      }}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED.join(',')}
        hidden
        onChange={(e) => pick(e.target.files?.[0] ?? undefined)}
      />

      {previewUrl ? (
        <img
          className="h-11 w-11 rounded-xl object-cover"
          src={previewUrl}
          alt="Selected photo"
        />
      ) : (
        <span className="text-xl text-muted" aria-hidden>
          ＋
        </span>
      )}

      <span className="flex-1 truncate text-[15px] text-muted">
        {file
          ? file.name
          : 'Drop a photo here, or click to browse — one object, filling the frame'}
      </span>

      <button
        className="h-11 shrink-0 cursor-pointer rounded-full bg-accent px-5 text-[13px] font-semibold tracking-[0.12em] text-accent-fg uppercase transition enabled:active:scale-95 disabled:cursor-default disabled:opacity-35"
        disabled={!file}
        onClick={(e) => {
          e.stopPropagation()
          onGenerate()
        }}
      >
        Generate
      </button>
    </div>
  )
}
