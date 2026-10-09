import { readClientConfig } from './config.shared'
const config = readClientConfig(import.meta.env)
export const API_ORIGIN = config.apiOrigin
export const WS_ORIGIN = config.websocketOrigin
export const CLERK_PUBLISHABLE_KEY = config.publishableKey
