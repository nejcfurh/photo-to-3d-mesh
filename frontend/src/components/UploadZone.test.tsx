import { describe, expect, it, vi } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { UploadZone } from './UploadZone'

const photo = new File(['x'], 'photo.png', { type: 'image/png' })

function setup(props: Partial<Parameters<typeof UploadZone>[0]> = {}) {
  const onGenerate = vi.fn()
  const onSelect = vi.fn()
  const view = render(
    <UploadZone
      file={photo}
      previewUrl={null}
      onSelect={onSelect}
      onGenerate={onGenerate}
      {...props}
    />,
  )
  const input = view.container.querySelector('input[type=file]') as HTMLInputElement
  const openPicker = vi.fn()
  input.click = openPicker
  return { onGenerate, onSelect, openPicker, input }
}

describe('UploadZone', () => {
  it('exposes exactly two controls, not a button nested in a button', () => {
    setup()
    // the row used to be role="button" wrapping a real <button>, which is
    // invalid ARIA and made a single control ambiguous to assistive tech
    expect(screen.getAllByRole('button')).toHaveLength(2)
  })

  it('activating Generate with the keyboard does not also open the file picker', () => {
    const { onGenerate, openPicker } = setup()
    const generate = screen.getByRole('button', { name: /generate/i })

    generate.focus()
    fireEvent.click(generate)
    fireEvent.keyDown(generate, { key: 'Enter', bubbles: true })

    expect(onGenerate).toHaveBeenCalledTimes(1)
    expect(openPicker).not.toHaveBeenCalled()
  })

  it('opens the file picker from the browse control', () => {
    const { openPicker } = setup({ file: null })
    fireEvent.click(screen.getByText(/drop a photo here/i))
    expect(openPicker).toHaveBeenCalledTimes(1)
  })

  it('disables Generate while a submission is in flight', () => {
    const { onGenerate } = setup({ busy: true })
    const generate = screen.getByRole('button', { name: /starting/i })

    expect(generate).toBeDisabled()
    fireEvent.click(generate)
    expect(onGenerate).not.toHaveBeenCalled()
  })

  it('disables Generate until a photo is chosen', () => {
    setup({ file: null })
    expect(screen.getByRole('button', { name: /generate/i })).toBeDisabled()
  })

  it('ignores dropped files of an unsupported type', () => {
    const { onSelect } = setup({ file: null })
    const zone = screen.getByText(/drop a photo here/i).closest('div') as HTMLElement
    fireEvent.drop(zone, {
      dataTransfer: { files: [new File(['x'], 'notes.txt', { type: 'text/plain' })] },
    })
    expect(onSelect).not.toHaveBeenCalled()
  })
})
