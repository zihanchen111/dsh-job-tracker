import fs from 'node:fs'
import path from 'node:path'
import zlib from 'node:zlib'

const EOCD = 0x06054b50
const CENTRAL = 0x02014b50
const LOCAL = 0x04034b50
const MAX_TOTAL = 500 * 1024 * 1024
const MAX_FILES = 5000

function findEocd(buffer) {
  if (buffer.length < 22) return -1
  const start = Math.max(0, buffer.length - 65557)
  for (let offset = buffer.length - 22; offset >= start; offset -= 1) {
    if (buffer.readUInt32LE(offset) === EOCD) return offset
  }
  return -1
}

function safeJoin(root, name) {
  const normalized = name.replace(/\\/g, '/').replace(/^\/+/, '')
  if (!normalized || normalized.startsWith('../') || normalized.includes('/../') || /^[a-zA-Z]:/.test(normalized)) {
    throw new Error(`压缩包包含非法路径：${name}`)
  }
  const target = path.resolve(root, normalized)
  const rootWithSep = path.resolve(root) + path.sep
  if (target !== path.resolve(root) && !target.startsWith(rootWithSep)) {
    throw new Error(`压缩包包含越界路径：${name}`)
  }
  return target
}

export function extractZip(zipFile, targetDir) {
  const buffer = fs.readFileSync(zipFile)
  const eocd = findEocd(buffer)
  if (eocd < 0) throw new Error('不是有效的 ZIP 文件')
  const count = buffer.readUInt16LE(eocd + 10)
  let offset = buffer.readUInt32LE(eocd + 16)
  if (count > MAX_FILES) throw new Error('压缩包文件数量异常')

  fs.mkdirSync(targetDir, { recursive: true })
  let total = 0
  let extracted = 0

  for (let index = 0; index < count; index += 1) {
    if (buffer.readUInt32LE(offset) !== CENTRAL) throw new Error('ZIP 中央目录损坏')
    const method = buffer.readUInt16LE(offset + 10)
    const compressedSize = buffer.readUInt32LE(offset + 20)
    const uncompressedSize = buffer.readUInt32LE(offset + 24)
    const nameLength = buffer.readUInt16LE(offset + 28)
    const extraLength = buffer.readUInt16LE(offset + 30)
    const commentLength = buffer.readUInt16LE(offset + 32)
    const localOffset = buffer.readUInt32LE(offset + 42)
    const name = buffer.toString('utf8', offset + 46, offset + 46 + nameLength)
    offset += 46 + nameLength + extraLength + commentLength

    // Compress-Archive 使用反斜杠表示目录项，必须先归一化再判断。
    const normalizedName = name.replace(/\\/g, '/')
    if (normalizedName.endsWith('/')) continue
    if (uncompressedSize > MAX_TOTAL) throw new Error('压缩包解压后过大')
    total += uncompressedSize
    if (total > MAX_TOTAL) throw new Error('压缩包解压后过大')

    if (buffer.readUInt32LE(localOffset) !== LOCAL) throw new Error('ZIP 本地目录损坏')
    const localNameLength = buffer.readUInt16LE(localOffset + 26)
    const localExtraLength = buffer.readUInt16LE(localOffset + 28)
    const dataStart = localOffset + 30 + localNameLength + localExtraLength
    const compressed = buffer.subarray(dataStart, dataStart + compressedSize)

    let data
    if (method === 0) data = compressed
    else if (method === 8) {
      const limit = Math.min(MAX_TOTAL, uncompressedSize > 0 ? uncompressedSize : MAX_TOTAL)
      data = zlib.inflateRawSync(compressed, { maxOutputLength: limit })
    } else throw new Error(`不支持的 ZIP 压缩方式：${method}`)

    const target = safeJoin(targetDir, normalizedName)
    fs.mkdirSync(path.dirname(target), { recursive: true })
    fs.writeFileSync(target, data)
    extracted += 1
  }
  return extracted
}

export function findExecutable(root, name = 'JobTracker.exe') {
  const queue = [root]
  while (queue.length) {
    const current = queue.shift()
    let entries = []
    try {
      entries = fs.readdirSync(current, { withFileTypes: true })
    } catch {
      continue
    }
    for (const entry of entries) {
      const full = path.join(current, entry.name)
      if (entry.isDirectory()) queue.push(full)
      else if (entry.isFile() && entry.name.toLowerCase() === name.toLowerCase()) return full
    }
  }
  return ''
}
