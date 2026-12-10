import fs from 'node:fs'
import path from 'node:path'
import { runtimeRoot } from './paths.js'
import { extractZip, findExecutable } from './unzip.js'
import { loadManifest, pickVersion, sha256File, downloadUrl, download } from './manifest.js'

export function probeRuntime({ packageDir, config, dataDir }) {
  const configured = String(config.runtimePath || '').trim()
  if (configured) {
    const exe = path.resolve(configured)
    if (fs.existsSync(exe) && exe.toLowerCase().endsWith('.exe')) {
      return { exe, version: 'custom' }
    }
    return { exe: '', version: '' }
  }
  try {
    const manifest = loadManifest(packageDir)
    const version = pickVersion(manifest, config)
    const exe = installedExe(dataDir, version)
    if (fs.existsSync(exe)) return { exe, version }
    return { exe: '', version }
  } catch {
    return { exe: '', version: '' }
  }
}

export function installedExe(dataDir, version) {
  return path.join(runtimeRoot(dataDir), version, 'JobTracker.exe')
}

function cleanup(dir) {
  try {
    fs.rmSync(dir, { recursive: true, force: true })
  } catch {
    /* ignore */
  }
}

export async function ensureRuntime({ packageDir, config, dataDir, log }) {
  const configured = String(config.runtimePath || '').trim()
  if (configured) {
    const exe = path.resolve(configured)
    if (!fs.existsSync(exe) || !exe.toLowerCase().endsWith('.exe')) {
      throw new Error(`配置的运行组件不存在：${exe}`)
    }
    return { exe, version: 'custom' }
  }

  const manifest = loadManifest(packageDir)
  const version = pickVersion(manifest, config)
  const exe = installedExe(dataDir, version)
  if (fs.existsSync(exe)) return { exe, version }

  if (!config.autoDownload) {
    throw new Error('运行组件尚未安装，且已关闭自动下载。请设置 runtimePath 或开启 autoDownload。')
  }

  const entry = manifest.versions[version]
  if (!entry || !entry.sha256 || !entry.url) {
    throw new Error('运行组件清单缺少 URL 或 SHA-256，已拒绝安装')
  }
  if (!Number.isFinite(entry.size) || entry.size <= 0) {
    throw new Error('运行组件清单缺少有效大小，已拒绝安装')
  }
  const root = runtimeRoot(dataDir)
  fs.mkdirSync(root, { recursive: true })
  const stamp = `${process.pid}-${Date.now()}`
  const archive = path.join(root, `.download-${stamp}.zip`)
  const staging = path.join(root, `.staging-${stamp}`)

  try {
    await download(downloadUrl(entry, config), archive, entry.size, log)
    const actual = sha256File(archive)
    if (actual.toLowerCase() !== String(entry.sha256).toLowerCase()) {
      throw new Error('运行组件校验失败（SHA-256 不匹配），已停止安装。')
    }
    extractZip(archive, staging)
    const found = findExecutable(staging)
    if (!found) throw new Error('运行组件中没有找到 JobTracker.exe')
    const relative = path.relative(staging, found)
    const finalDir = path.join(root, version)
    if (fs.existsSync(finalDir)) fs.rmSync(finalDir, { recursive: true, force: true })
    fs.renameSync(staging, finalDir)
    const finalExe = path.join(finalDir, relative)
    if (!fs.existsSync(finalExe)) throw new Error('运行组件安装后缺少可执行文件')
    log(`运行组件已安装：${version}`)
    return { exe: finalExe, version }
  } finally {
    try {
      fs.unlinkSync(archive)
    } catch {
      /* ignore */
    }
    cleanup(staging)
  }
}
