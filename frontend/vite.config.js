import { defineConfig, loadEnv } from 'vite'
import process from 'node:process'
import { readClientConfig } from './src/lib/config.shared.js'
import react from '@vitejs/plugin-react'
import path from 'path'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))

export default defineConfig(({ mode }) => {
  readClientConfig(loadEnv(mode, process.cwd(), 'VITE_'))
  return {
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  }
})