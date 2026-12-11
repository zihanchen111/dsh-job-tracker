import path from 'node:path'
import { fileURLToPath } from 'node:url'
import Schema from '@deepseek-ai/schemastery'
import { defineTool } from '@deepseek-ai/dsh-tools'

import { resolveDataDir, runtimeRoot } from './lib/paths.js'
import { ensureRuntime, installedExe, probeRuntime } from './lib/installer.js'
import { launch, stop, queryStatus, openDataDir, readRuntimeStatus, createShortcut } from './lib/launcher.js'
import { originAllowed } from './lib/http.js'

export const name = 'dsh-job-tracker'

export const Config = Schema.object({
  runtimePath: Schema.string().default(''),
  dataDir: Schema.string().default(''),
  autoStart: Schema.boolean().default(false),
  stopWithDsh: Schema.boolean().default(false),
  autoDownload: Schema.boolean().default(true),
  createShortcut: Schema.boolean().default(true),
  runtimeVersion: Schema.string().default(''),
  downloadMirror: Schema.string().default(''),
  logLevel: Schema.union(['error', 'warn', 'info', 'debug']).default('info'),
})

const packageDir = path.dirname(fileURLToPath(import.meta.url))

function createLogger(config) {
  const levels = { error: 0, warn: 1, info: 2, debug: 3 }
  const threshold = levels[config.logLevel] ?? 2
  const emit = (level, message) => {
    if ((levels[level] ?? 2) > threshold) return
    const line = `[dsh-job-tracker] ${message}`
    if (level === 'error') console.error(line)
    else if (level === 'warn') console.warn(line)
    else console.log(line)
  }
  return {
    debug: (message) => emit('debug', message),
    info: (message) => emit('info', message),
    warn: (message) => emit('warn', message),
    error: (message) => emit('error', message),
  }
}

import { CONFIG_FIELDS, publicConfig, sanitizeConfig } from './lib/config.js'

async function readJsonBody(req, limit = 64 * 1024) {
  let total = 0
  const chunks = []
  for await (const chunk of req) {
    total += chunk.length
    if (total > limit) throw new Error('请求体过大')
    chunks.push(chunk)
  }
  if (!chunks.length) return {}
  return JSON.parse(Buffer.concat(chunks).toString('utf8'))
}

function sendJson(res, status, body) {
  const payload = JSON.stringify(body)
  res.statusCode = status
  res.setHeader('content-type', 'application/json; charset=utf-8')
  res.setHeader('cache-control', 'no-store')
  res.end(payload)
}

function routeAllowed(req) {
  if (req.headers['sec-fetch-site'] === 'cross-site') return false
  return originAllowed(String(req.headers.origin || ''), String(req.headers.host || ''))
}

function createController(config, log) {
  const dataDir = resolveDataDir(config)
  let runtime = { exe: '', version: '' }
  let starting = null

  const resolveRuntime = async () => {
    if (runtime.exe) return runtime
    runtime = await ensureRuntime({ packageDir, config, dataDir, log: log.info })
    return runtime
  }

  const status = () => {
    const existing = runtime.exe ? runtime : probeRuntime({ packageDir, config, dataDir })
    const result = queryStatus(dataDir, existing)
    return result
  }

  const shortcut = async () => {
    const current = await resolveRuntime()
    return createShortcut(current.exe, dataDir)
  }

  const start = async () => {
    if (starting) return starting
    starting = (async () => {
      try {
        const current = await resolveRuntime()
        if (config.createShortcut) {
          try {
            createShortcut(current.exe, dataDir)
          } catch (error) {
            log.warn(`创建桌面快捷方式失败：${error && error.message ? error.message : error}`)
          }
        }
        const running = queryStatus(dataDir, current)
        if (running.running) return { ok: true, alreadyRunning: true, pid: running.pid, ...running }
        const launched = launch(current.exe, dataDir)
        await new Promise((resolve) => setTimeout(resolve, 1800))
        const after = queryStatus(dataDir, current)
        if (!after.running) {
          return {
            ok: false,
            error: '挂件未能启动：DSH 沙箱可能禁止它写入用户目录。请双击桌面「求职进度.cmd」启动。',
            pid: launched.pid,
            ...after,
          }
        }
        return { ok: true, pid: launched.pid, ...after }
      } finally {
        starting = null
      }
    })()
    return starting
  }

  const stopApp = async (force = false) => {
    try {
      const current = await resolveRuntime()
      return await stop(current.exe, dataDir, { force })
    } catch (error) {
      return { ok: false, error: String(error && error.message ? error.message : error) }
    }
  }

  return { dataDir, start, stop: stopApp, status, shortcut, resolveRuntime, runtimeRoot: runtimeRoot(dataDir) }
}

export function apply(ctx, config) {
  const log = createLogger(config)
  const controller = createController(config, log)

  if (config.createShortcut) {
    const probe = probeRuntime({ packageDir, config, dataDir: controller.dataDir })
    if (probe.exe) {
      try {
        createShortcut(probe.exe, controller.dataDir)
      } catch (error) {
        log.warn(`创建桌面快捷方式失败：${error && error.message ? error.message : error}`)
      }
    }
  }

  try {
    ctx.effect(() => {
      log.info(`数据目录：${controller.dataDir}`)
      return () => {
        log.debug('插件已卸载')
      }
    })
  } catch {
    /* effect unsupported in a minimal host */
  }

  ctx.inject(['tools'], (toolCtx) => {
    toolCtx.effect(() => toolCtx.tools.register(defineTool({
      name: 'job_tracker',
      description: 'Manage the JobTracker desktop widget: status, start, stop, or open its data folder.',
      parameters: {
        action: { type: 'string', required: true, description: 'One of: status, start, stop, open_data' },
      },
      output: {
        schema: { type: 'object' },
        render: (_args, value) => [{ type: 'text', text: JSON.stringify(value) }],
      },
      async execute(args) {
        const action = String(args.action || '').trim()
        if (action === 'status') return controller.status()
        if (action === 'start') {
          try {
            return await controller.start()
          } catch (error) {
            return { ok: false, error: String(error && error.message ? error.message : error) }
          }
        }
        if (action === 'stop') return controller.stop(false)
        if (action === 'open_data') {
          openDataDir(controller.dataDir)
          return { ok: true, dataDir: controller.dataDir }
        }
        return { ok: false, error: `未知操作：${action}` }
      },
    })))
  })

  ctx.inject(['webServer'], (hostCtx) => {
    const routes = [
      ['/plugins/job-tracker/status', 'GET', async (_req, res) => sendJson(res, 200, controller.status())],
      ['/plugins/job-tracker/start', 'POST', async (_req, res) => {
        try {
          sendJson(res, 200, await controller.start())
        } catch (error) {
          sendJson(res, 500, { ok: false, error: String(error && error.message ? error.message : error) })
        }
      }],
      ['/plugins/job-tracker/stop', 'POST', async (_req, res) => {
        sendJson(res, 200, await controller.stop(false))
      }],
      ['/plugins/job-tracker/open-data', 'POST', async (_req, res) => {
        try {
          openDataDir(controller.dataDir)
          sendJson(res, 200, { ok: true, dataDir: controller.dataDir })
        } catch (error) {
          sendJson(res, 500, { ok: false, error: String(error) })
        }
      }],
      ['/plugins/job-tracker/shortcut', 'POST', async (_req, res) => {
        try {
          sendJson(res, 200, { ok: true, ...(await controller.shortcut()) })
        } catch (error) {
          sendJson(res, 500, { ok: false, error: String(error && error.message ? error.message : error) })
        }
      }],
      ['/plugins/job-tracker/config', 'GET', async (_req, res) => {
        sendJson(res, 200, { ok: true, config: publicConfig(config) })
      }],
      ['/plugins/job-tracker/config/save', 'POST', async (req, res) => {
        try {
          const editor = hostCtx.get('configEditor') || ctx.get('configEditor')
          const entry = (ctx.fiber && ctx.fiber.entry) || (hostCtx.fiber && hostCtx.fiber.entry)
          if (!editor || !entry) {
            return sendJson(res, 503, { ok: false, error: '当前 profile 不支持保存插件配置' })
          }
          const body = await readJsonBody(req)
          const patch = sanitizeConfig(body.config || body)
          await editor.edit(entry, (current) => ({ ...current, ...patch }))
          sendJson(res, 200, { ok: true, saved: true, restart: true })
        } catch (error) {
          sendJson(res, 400, { ok: false, error: String(error && error.message ? error.message : error) })
        }
      }],
    ]

    hostCtx.effect(() => {
      const disposers = routes.map(([routePath, method, handler]) => hostCtx.webServer.register({
        kind: 'exact',
        path: routePath,
        handler: (req, res) => {
          if (!routeAllowed(req)) return sendJson(res, 403, { ok: false, error: 'forbidden' })
          if (req.method !== method) return sendJson(res, 405, { ok: false, error: 'method not allowed' })
          if (method === 'POST' && req.headers['x-job-tracker-action'] !== '1') {
            return sendJson(res, 403, { ok: false, error: 'missing action header' })
          }
          return handler(req, res)
        },
      }))
      return () => {
        for (const dispose of disposers) dispose()
      }
    })
  })

  if (config.autoStart) {
    ctx.effect(() => {
      let cancelled = false
      const timer = setTimeout(async () => {
        if (cancelled) return
        try {
          const running = queryStatus(controller.dataDir)
          if (running.running) {
            log.debug('挂件已在运行')
            return
          }
          await controller.start()
          log.info('挂件已启动')
        } catch (error) {
          log.warn(`自动启动失败：${error && error.message ? error.message : error}`)
        }
      }, 1500)
      return () => {
        cancelled = true
        clearTimeout(timer)
      }
    })
  }

  if (config.stopWithDsh) {
    ctx.effect(() => () => {
      controller.stop(false).catch(() => {})
    })
  }

  return {
    status: () => controller.status(),
    start: () => controller.start(),
    stop: () => controller.stop(false),
    readRuntimeStatus: () => readRuntimeStatus(controller.dataDir),
    installedExe: (version) => installedExe(controller.dataDir, version),
  }
}
