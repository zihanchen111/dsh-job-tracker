export const CONFIG_FIELDS = [
  'runtimePath', 'dataDir', 'autoStart', 'stopWithDsh', 'autoDownload',
  'createShortcut', 'runtimeVersion', 'downloadMirror', 'logLevel',
]

export function publicConfig(config) {
  const result = {}
  for (const key of CONFIG_FIELDS) result[key] = config[key]
  return result
}

export function sanitizeConfig(input) {
  const patch = {}
  if (typeof input !== 'object' || input === null) throw new Error('配置格式错误')
  for (const key of CONFIG_FIELDS) {
    if (!(key in input)) continue
    const value = input[key]
    if (key === 'autoStart' || key === 'stopWithDsh' || key === 'autoDownload' || key === 'createShortcut') {
      if (typeof value !== 'boolean') throw new Error(`${key} 必须是布尔值`)
      patch[key] = value
    } else {
      if (typeof value !== 'string') throw new Error(`${key} 必须是字符串`)
      patch[key] = value.trim()
    }
  }
  if (patch.downloadMirror && !/^https:\/\//i.test(patch.downloadMirror)) {
    throw new Error('下载镜像必须使用 https://')
  }
  if (patch.logLevel && !['error', 'warn', 'info', 'debug'].includes(patch.logLevel)) {
    throw new Error('日志级别无效')
  }
  return patch
}
