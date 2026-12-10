import os from 'node:os'
import path from 'node:path'
import fs from 'node:fs'

export function dshHome() {
  return process.env.DSH_HOME || path.join(os.homedir(), '.dsh')
}

export function defaultDataDir() {
  const local = process.env.LOCALAPPDATA || path.join(os.homedir(), 'AppData', 'Local')
  return path.join(local, 'JobTracker')
}

export function resolveDataDir(config = {}) {
  const configured = String(config.dataDir || '').trim()
  return configured ? path.resolve(configured) : defaultDataDir()
}

export function runtimeRoot(dataDir) {
  return path.join(dataDir, 'runtime')
}

export function statePath() {
  return path.join(dshHome(), 'job-tracker', 'state.json')
}

export function pluginStateDir() {
  return path.dirname(statePath())
}

export function readState() {
  try {
    return JSON.parse(fs.readFileSync(statePath(), 'utf8'))
  } catch {
    return {}
  }
}

export function writeState(state) {
  fs.mkdirSync(pluginStateDir(), { recursive: true })
  const target = statePath()
  const temp = `${target}.tmp`
  fs.writeFileSync(temp, JSON.stringify(state, null, 2), 'utf8')
  fs.renameSync(temp, target)
}

export function fileExists(file) {
  try {
    return fs.statSync(file).isFile()
  } catch {
    return false
  }
}
