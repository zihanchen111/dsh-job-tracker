import test from 'node:test'
import assert from 'node:assert/strict'
import path from 'node:path'
import { resolveDataDir, runtimeRoot, statePath, defaultDataDir } from '../lib/paths.js'

test('resolveDataDir uses a configured absolute path', () => {
  const dir = path.resolve('.tmp-data')
  assert.equal(resolveDataDir({ dataDir: dir }), dir)
})

test('resolveDataDir falls back to the default data directory', () => {
  assert.equal(resolveDataDir({}), defaultDataDir())
})

test('runtimeRoot nests under the data directory', () => {
  assert.equal(runtimeRoot('C:\\data'), path.join('C:\\data', 'runtime'))
})

test('statePath lives under DSH_HOME', () => {
  const previous = process.env.DSH_HOME
  process.env.DSH_HOME = path.resolve('.dsh-home-test')
  try {
    assert.equal(statePath(), path.join(process.env.DSH_HOME, 'job-tracker', 'state.json'))
  } finally {
    if (previous === undefined) delete process.env.DSH_HOME
    else process.env.DSH_HOME = previous
  }
})
