import test from 'node:test'
import assert from 'node:assert/strict'
import { sanitizeConfig, publicConfig } from '../lib/config.js'

test('accepts valid config fields', () => {
  const patch = sanitizeConfig({ runtimePath: ' C:\\x\\JobTracker.exe ', autoStart: false, autoDownload: true })
  assert.equal(patch.runtimePath, 'C:\\x\\JobTracker.exe')
  assert.equal(patch.autoStart, false)
  assert.equal(patch.autoDownload, true)
})

test('rejects non-boolean toggles', () => {
  assert.throws(() => sanitizeConfig({ autoStart: 'yes' }))
})

test('rejects non-https mirror', () => {
  assert.throws(() => sanitizeConfig({ downloadMirror: 'http://mirror.example/' }))
  assert.equal(sanitizeConfig({ downloadMirror: 'https://mirror.example/' }).downloadMirror, 'https://mirror.example/')
})

test('rejects unknown log level', () => {
  assert.throws(() => sanitizeConfig({ logLevel: 'verbose' }))
})

test('publicConfig only exposes known keys', () => {
  const result = publicConfig({ autoStart: true, secret: 'x' })
  assert.equal(result.autoStart, true)
  assert.equal('secret' in result, false)
})
