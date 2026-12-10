import fs from 'node:fs'
import path from 'node:path'
import { spawn } from 'node:child_process'
import { readState, writeState } from './paths.js'

const HEARTBEAT_STALE_MS = 35000

function isAlive(pid) {
  if (!Number.isInteger(pid) || pid <= 0) return false
  try {
    process.kill(pid, 0)
    return true
  } catch (error) {
    return error && error.code === 'EPERM'
  }
}

function parseStamp(text) {
  const time = Date.parse(String(text || '').replace(' ', 'T'))
  return Number.isFinite(time) ? time : 0
}

export function readRuntimeStatus(dataDir) {
  try {
    const file = path.join(dataDir, 'runtime-status.json')
    const raw = JSON.parse(fs.readFileSync(file, 'utf8'))
    const heartbeat = parseStamp(raw.heartbeatAt)
    return {
      ...raw,
      heartbeat,
      fresh: heartbeat > 0 && Date.now() - heartbeat < HEARTBEAT_STALE_MS,
    }
  } catch {
    return null
  }
}

export function queryStatus(dataDir, runtime = {}) {
  const status = readRuntimeStatus(dataDir)
  const state = readState()
  const alive = status ? isAlive(status.pid) : false
  return {
    installed: Boolean(runtime.exe),
    version: runtime.version || (status && status.version) || '',
    exe: runtime.exe || '',
    dataDir,
    running: Boolean(status && status.fresh && alive),
    pid: status && status.pid,
    heartbeatAt: status && status.heartbeatAt,
    demo: Boolean(status && status.demo),
    startedBy: state && state.pid === (status && status.pid) ? state.source : 'unknown',
    lastError: '',
  }
}

function guard(child) {
  child.on('error', (error) => {
    console.error(`[dsh-job-tracker] 子进程启动失败：${error && error.message ? error.message : error}`)
  })
  return child
}

export function launch(exe, dataDir) {
  const child = guard(spawn(exe, ['--data-dir', dataDir, '--show'], {
    detached: true,
    stdio: 'ignore',
    windowsHide: false,
  }))
  if (!child.pid) throw new Error('无法启动挂件进程')
  child.unref()
  writeState({ pid: child.pid, source: 'plugin', startedAt: new Date().toISOString(), exe })
  return { pid: child.pid }
}

async function waitStopped(pid, timeoutMs) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (!isAlive(pid)) return true
    await new Promise((resolve) => setTimeout(resolve, 200))
  }
  return !isAlive(pid)
}

export async function stop(exe, dataDir, { force = false } = {}) {
  const status = readRuntimeStatus(dataDir)
  const state = readState()
  if (!status || !isAlive(status.pid)) return { ok: true, alreadyStopped: true }
  const pid = status.pid
  try {
    guard(spawn(exe, ['--data-dir', dataDir, '--quit'], { stdio: 'ignore', windowsHide: true }))
  } catch {
    /* fall through to force */
  }
  if (await waitStopped(pid, 6000)) return { ok: true }
  if (force && state.pid === pid) {
    try {
      guard(spawn('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true }))
    } catch {
      /* ignore */
    }
    if (await waitStopped(pid, 3000)) return { ok: true }
  }
  return { ok: false, error: '挂件没有在预期时间内退出' }
}

export function openDataDir(dataDir) {
  guard(spawn('explorer.exe', [dataDir], { detached: true, stdio: 'ignore' })).unref()
}
