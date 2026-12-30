import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { build } from 'vite'

test('admin build serves the original PDF.js worker through a fingerprinted .js URL', async () => {
  const worker = fileURLToPath(import.meta.resolve('pdfjs-dist/build/pdf.worker.min.mjs'))
  // Build just the same URL import as ResumePreview, without writing to dist.
  const { output } = await build({
    root: fileURLToPath(new URL('../', import.meta.url)),
    logLevel: 'error',
    build: {
      write: false,
      rollupOptions: { input: `${worker}?url`, preserveEntrySignatures: 'strict' }
    }
  })
  const asset = output.find(file => file.type === 'asset')
  const entry = output.find(file => file.isEntry)
  assert.match(asset.fileName, /^assets\/pdf\.worker\.min-[\w-]+\.js$/)
  assert.ok(entry.code.includes(`/admin/${asset.fileName}`))
  assert.deepEqual(Buffer.from(asset.source), readFileSync(worker))
})
