import fs from 'node:fs'
import path from 'node:path'
import crypto from 'node:crypto'

export function loadManifest(packageDir) {
  const file = path.join(packageDir, 'runtime-manifest.json')
  const text = fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '')
  const data = JSON.parse(text)
  if (!data || typeof data !== 'object' || !data.versions) {
    throw new Error('运行组件清单格式错误')
  }
  return data
}

export function pickVersion(manifest, config = {}) {
  const pinned = String(config.runtimeVersion || '').trim()
  if (pinned) {
    if (!manifest.versions[pinned]) throw new Error(`清单中没有运行组件版本 ${pinned}`)
    return pinned
  }
  const latest = String(manifest.latest || '').trim()
  if (!latest || !manifest.versions[latest]) throw new Error('清单没有可用版本')
  return latest
}

export function sha256File(file) {
  const hash = crypto.createHash('sha256')
  hash.update(fs.readFileSync(file))
  return hash.digest('hex')
}

export function downloadUrl(entry, config = {}) {
  const mirror = String(config.downloadMirror || '').trim().replace(/\/+$/, '')
  if (!mirror) return entry.url
  if (!/^https:\/\//i.test(mirror)) throw new Error('下载镜像必须使用 https://')
  const name = entry.url.split('/').pop()
  return `${mirror}/${name}`
}

export async function download(url, target, expectedSize, log = () => {}) {
  log(`下载运行组件：${url}`)
  const response = await fetch(url, {
    redirect: 'follow',
    signal: AbortSignal.timeout(180000),
    headers: { 'user-agent': 'dsh-job-tracker' },
  })
  if (!response.ok) throw new Error(`下载失败：HTTP ${response.status}`)
  const maxBytes = 100 * 1024 * 1024
  const reader = response.body.getReader()
  const chunks = []
  let total = 0
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    total += value.length
    if (total > maxBytes) {
      await reader.cancel()
      throw new Error('运行组件超过 100 MB 上限，已中止下载')
    }
    chunks.push(Buffer.from(value))
  }
  if (expectedSize && total !== expectedSize) {
    throw new Error(`下载大小不匹配：期望 ${expectedSize}，实际 ${total}`)
  }
  fs.mkdirSync(path.dirname(target), { recursive: true })
  fs.writeFileSync(target, Buffer.concat(chunks, total))
  return total
}
