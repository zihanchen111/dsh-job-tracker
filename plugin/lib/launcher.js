import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { spawn, spawnSync } from 'node:child_process'
import { readState, writeState } from './paths.js'

function writeCmd(desktop, exe, dataDir) {
  const content = [
    '@echo off',
    'chcp 65001 >nul',
    `start "" "${exe}" --data-dir "${dataDir}"`,
    '',
  ].join('\r\n')
  const target = path.join(desktop, '求职进度.cmd')
  fs.writeFileSync(target, content, 'utf8')
  return target
}

function writeLnk(desktop, exe, dataDir) {
  const lnk = path.join(desktop, '求职进度.lnk')
  const quote = (value) => String(value).replace(/'/g, "''")
  const script = [
    "$ErrorActionPreference='Stop'",
    "$shell = New-Object -ComObject WScript.Shell",
    `$s = $shell.CreateShortcut('${quote(lnk)}')`,
    `$s.TargetPath = '${quote(exe)}'`,
    `$s.Arguments = '--data-dir "${quote(dataDir)}"'`,
    `$s.WorkingDirectory = '${quote(path.dirname(exe))}'`,
    `$s.IconLocation = '${quote(exe)},0'`,
    '$s.Save()',
  ].join('; ')
  const result = spawnSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', script], {
    timeout: 8000,
    windowsHide: true,
    encoding: 'utf8',
  })
  if (result.status !== 0 || !fs.existsSync(lnk)) {
    throw new Error(result.stderr || 'PowerShell 未能创建快捷方式')
  }
  return lnk
}

export function createShortcut(exe, dataDir) {
  const desktop = path.join(os.homedir(), 'Desktop')
  fs.mkdirSync(desktop, { recursive: true })
  try {
    const lnk = writeLnk(desktop, exe, dataDir)
    try {
      fs.rmSync(path.join(desktop, '求职进度.cmd'), { force: true })
    } catch {
      /* ignore */
    }
    return { ok: true, path: lnk, kind: 'lnk' }
  } catch (lnkError) {
    try {
      const cmd = writeCmd(desktop, exe, dataDir)
      return { ok: true, path: cmd, kind: 'cmd', fallback: true, error: String(lnkError.message || lnkError) }
    } catch (error) {
      const fallbackDir = path.join(dataDir, 'shortcut')
      fs.mkdirSync(fallbackDir, { recursive: true })
      const cmd = writeCmd(fallbackDir, exe, dataDir)
      return { ok: true, path: cmd, kind: 'cmd', fallback: true, error: String(error && error.message ? error.message : error) }
    }
  }
}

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
  const tempDir = path.join(dataDir, 'tmp')
  fs.mkdirSync(tempDir, { recursive: true })
  const env = { ...process.env, TEMP: tempDir, TMP: tempDir }
  const child = guard(spawn(exe, ['--data-dir', dataDir, '--show'], {
    detached: true,
    stdio: 'ignore',
    windowsHide: false,
    env,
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
    const tempDir = path.join(dataDir, 'tmp')
    fs.mkdirSync(tempDir, { recursive: true })
    guard(spawn(exe, ['--data-dir', dataDir, '--quit'], {
      stdio: 'ignore',
      windowsHide: true,
      env: { ...process.env, TEMP: tempDir, TMP: tempDir },
    }))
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
