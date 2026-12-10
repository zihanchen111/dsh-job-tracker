import test from 'node:test'
import assert from 'node:assert/strict'
import { originAllowed } from '../lib/http.js'

test('allows no Origin (same-process or non-browser)', () => {
  assert.equal(originAllowed(undefined), true)
  assert.equal(originAllowed(''), true)
})

test('allows loopback origins', () => {
  assert.equal(originAllowed('http://127.0.0.1:52877', '127.0.0.1:52877'), true)
  assert.equal(originAllowed('https://127.0.0.1:52877', '127.0.0.1:52877'), true)
  assert.equal(originAllowed('http://localhost:3000', 'localhost:3000'), true)
  assert.equal(originAllowed('http://[::1]:3000', '[::1]:3000'), true)
})

test('rejects prefix-lookalike origins', () => {
  assert.equal(originAllowed('http://127.0.0.1.evil.example', '127.0.0.1'), false)
  assert.equal(originAllowed('http://localhost.evil.example', 'localhost'), false)
})

test('rejects a mismatched request host', () => {
  assert.equal(originAllowed('http://127.0.0.1', 'evil.example'), false)
})

test('rejects non-http schemes', () => {
  assert.equal(originAllowed('file://127.0.0.1/x'), false)
})
