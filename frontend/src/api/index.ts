import { httpClient } from './client'
import { mockClient } from './mock'

export * from './types'
export { MOCK_GLB_URL } from './mock'

/** `npm run dev:mock` simulates the backend so the UI works standalone. */
export const api = import.meta.env.VITE_MOCK === '1' ? mockClient : httpClient
