import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { pickVersion, sha256File, loadManifest } from '../lib/manifest.js'

test('pickVersion follows latest by default', () => {
  const manifest = { latest: '2.0.0', versions: { '1.0.0': {}, '2.0.0': {} } }
  assert.equal(pickVersion(manifest), '2.0.0')
})

test('pickVersion honors a pinned version', () => {
  const manifest = { latest: '2.0.0', versions: { '1.0.0': {}, '2.0.0': {} } }
  assert.equal(pickVersion(manifest, { runtimeVersion: '1.0.0' }), '1.0.0')
})

test('pickVersion rejects unknown pins', () => {
  const manifest = { latest: '2.0.0', versions: { '2.0.0': {} } }
  assert.throws(() => pickVersion(manifest, { runtimeVersion: '9.9.9' }))
})

test('sha256File matches a known digest', () => {
  const file = path.join(os.tmpdir(), `job-tracker-sha-${process.pid}.txt`)
  fs.writeFileSync(file, 'abc')
  try {
    assert.equal(
      sha256File(file),
      'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
    )
  } finally {
    fs.unlinkSync(file)
  }
})

test('loadManifest rejects a broken manifest', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'job-tracker-manifest-'))
  fs.writeFileSync(path.join(dir, 'runtime-manifest.json'), '{}')
  try {
    assert.throws(() => loadManifest(dir))
  } finally {
    fs.rmSync(dir, { recursive: true, force: true })
  }
})
