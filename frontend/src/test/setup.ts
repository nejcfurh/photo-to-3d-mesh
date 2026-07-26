import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// Testing Library only auto-registers cleanup when vitest runs with
// `globals: true`, which this project does not. Without it, renders pile up in
// the same document and queries match elements from earlier tests.
afterEach(cleanup)
