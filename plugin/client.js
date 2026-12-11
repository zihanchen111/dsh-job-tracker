window.__ModuleLoader__.load({
  id: 'dsh-job-tracker',
  factory(require) {
    const React = require('react')
    const h = React.createElement
    const NS = 'job-tracker'

    const DICT = {
      zh: {
        tab: '求职进度',
        title: '求职进度挂件',
        subtitle: '桌面挂件由本插件安装和启动；数据保存在本机。',
        running: '运行中',
        stopped: '未运行',
        missing: '运行组件未安装',
        version: '版本',
        dataDir: '数据目录',
        start: '尝试启动',
        stop: '停止',
        openData: '打开数据目录',
        shortcut: '创建桌面快捷方式',
        refresh: '刷新',
        busy: '处理中…',
        failed: '操作失败',
        hint: '关闭 DSH 后挂件仍可独立运行；插件卸载不会删除数据。',
        configHint: '首次启动会下载并校验运行组件；离线环境可在插件配置里填写 runtimePath。',
        error: '读取状态失败',
        configTitle: '插件配置',
        configHint: '这些配置只影响启动与运行组件；求职数据设置请在桌面挂件里修改。',
        runtimePath: '运行组件路径（可选，填了就不下载）',
        dataDir: '数据目录（留空使用默认位置）',
        runtimeVersion: '固定运行组件版本（留空跟随最新）',
        downloadMirror: '下载镜像（https，可留空）',
        autoStart: 'DSH 启动时尝试自动启动（沙箱环境下可能失败）',
        autoDownload: '缺少运行组件时自动下载',
        createShortcut: '在桌面创建启动快捷方式（推荐）',
        stopWithDsh: 'DSH 退出时停止由插件启动的挂件',
        save: '保存配置',
        saved: '已保存，插件正在重载。',
      },
      en: {
        tab: 'Job tracker',
        title: 'Job tracker widget',
        subtitle: 'The desktop widget is installed and launched by this plugin; data stays on this machine.',
        running: 'Running',
        stopped: 'Stopped',
        missing: 'Runtime not installed',
        version: 'Version',
        dataDir: 'Data folder',
        start: 'Try to start',
        stop: 'Stop',
        openData: 'Open data folder',
        shortcut: 'Create desktop shortcut',
        refresh: 'Refresh',
        busy: 'Working…',
        failed: 'Action failed',
        hint: 'The widget keeps running after DSH closes; uninstalling the plugin does not delete data.',
        configHint: 'The runtime is downloaded and verified on first launch. Offline: set runtimePath in the plugin config.',
        error: 'Could not read status',
        configTitle: 'Plugin configuration',
        configHint: 'These settings affect launching and the runtime only; job data lives in the desktop widget.',
        runtimePath: 'Runtime path (optional; skips download)',
        dataDir: 'Data folder (leave empty for default)',
        runtimeVersion: 'Pin runtime version (empty follows latest)',
        downloadMirror: 'Download mirror (https, optional)',
        autoStart: 'Try to start when DSH starts (may fail under the sandbox)',
        autoDownload: 'Download the runtime when missing',
        createShortcut: 'Create a desktop shortcut (recommended)',
        stopWithDsh: 'Stop the widget started by this plugin when DSH quits',
        save: 'Save configuration',
        saved: 'Saved. The plugin is reloading.',
      },
    }

    const styles = {
      root: {
        display: 'flex',
        flexDirection: 'column',
        gap: '12px',
        padding: '4px 2px 12px',
        color: 'var(--dsw-alias-text-primary, #1f2328)',
      },
      title: { fontSize: '16px', fontWeight: 600, margin: 0 },
      subtitle: { fontSize: '12px', opacity: 0.7, margin: 0, lineHeight: 1.5 },
      card: {
        border: '1px solid var(--dsw-alias-border-secondary, #e3e6ea)',
        borderRadius: '10px',
        padding: '12px 14px',
        display: 'flex',
        flexDirection: 'column',
        gap: '8px',
        background: 'var(--dsw-alias-bg-layer-1, #ffffff)',
      },
      row: { display: 'flex', justifyContent: 'space-between', gap: '12px', fontSize: '13px' },
      key: { opacity: 0.65 },
      value: { textAlign: 'right', wordBreak: 'break-all', maxWidth: '70%' },
      buttons: { display: 'flex', flexWrap: 'wrap', gap: '8px', marginTop: '4px' },
      button: {
        border: '1px solid var(--dsw-alias-border-secondary, #d8dde3)',
        borderRadius: '8px',
        padding: '6px 12px',
        fontSize: '13px',
        background: 'transparent',
        color: 'inherit',
        cursor: 'pointer',
      },
      primary: {
        border: '1px solid var(--dsw-alias-brand-primary, #3b82c4)',
        background: 'var(--dsw-alias-brand-primary, #3b82c4)',
        color: '#fff',
      },
      hint: { fontSize: '12px', opacity: 0.65, lineHeight: 1.5, margin: 0 },
      error: { fontSize: '12px', color: 'var(--dsw-alias-text-danger, #c0392b)', margin: 0 },
      field: { display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '13px' },
      input: {
        border: '1px solid var(--dsw-alias-border-secondary, #d8dde3)',
        borderRadius: '8px',
        padding: '6px 10px',
        background: 'var(--dsw-alias-bg-layer-2, #fff)',
        color: 'inherit',
        fontSize: '13px',
      },
      toggle: { display: 'flex', alignItems: 'center', gap: '8px', fontSize: '13px' },
    }

    async function api(path, method, body) {
      const headers = method === 'POST' ? { 'x-job-tracker-action': '1' } : {}
      const options = { method: method || 'GET', headers }
      if (method === 'POST' && body !== undefined) {
        headers['content-type'] = 'application/json'
        options.body = JSON.stringify(body)
      }
      const response = await fetch(path, options)
      const payload = await response.json()
      if (!response.ok || payload.ok === false) {
        throw new Error((payload && payload.error) || `HTTP ${response.status}`)
      }
      return payload
    }

    function Panel(props) {
      const t = props.t
      const [status, setStatus] = React.useState(null)
      const [busy, setBusy] = React.useState('')
      const [error, setError] = React.useState('')

      const refresh = React.useCallback(async () => {
        try {
          const value = await api('/plugins/job-tracker/status')
          setStatus(value)
          setError('')
        } catch (cause) {
          setError(String(cause.message || cause))
        }
      }, [])

      React.useEffect(() => {
        refresh()
        const timer = setInterval(refresh, 5000)
        return () => clearInterval(timer)
      }, [refresh])

      const act = async (name, path) => {
        setBusy(name)
        setError('')
        try {
          await api(path, 'POST')
          await refresh()
        } catch (cause) {
          setError(String(cause.message || cause))
        } finally {
          setBusy('')
        }
      }

      const running = Boolean(status && status.running)
      const installed = Boolean(status && status.installed)
      const stateText = !installed ? t('missing') : running ? t('running') : t('stopped')

      return h('div', { style: styles.root },
        h('h2', { style: styles.title }, t('title')),
        h('p', { style: styles.subtitle }, t('subtitle')),
        h('div', { style: styles.card },
          h('div', { style: styles.row },
            h('span', { style: styles.key }, t('running')),
            h('span', { style: styles.value }, stateText)),
          status && status.version
            ? h('div', { style: styles.row },
                h('span', { style: styles.key }, t('version')),
                h('span', { style: styles.value }, String(status.version)))
            : null,
          status && status.dataDir
            ? h('div', { style: styles.row },
                h('span', { style: styles.key }, t('dataDir')),
                h('span', { style: styles.value }, status.dataDir))
            : null,
          h('div', { style: styles.buttons },
            h('button', {
              style: { ...styles.button, ...(running ? {} : styles.primary) },
              disabled: Boolean(busy) || running,
              onClick: () => act('start', '/plugins/job-tracker/start'),
            }, busy === 'start' ? t('busy') : t('start')),
            h('button', {
              style: styles.button,
              disabled: Boolean(busy) || !running,
              onClick: () => act('stop', '/plugins/job-tracker/stop'),
            }, busy === 'stop' ? t('busy') : t('stop')),
            h('button', {
              style: styles.button,
              disabled: Boolean(busy),
              onClick: () => act('shortcut', '/plugins/job-tracker/shortcut'),
            }, busy === 'shortcut' ? t('busy') : t('shortcut')),
            h('button', {
              style: styles.button,
              disabled: Boolean(busy),
              onClick: () => act('open', '/plugins/job-tracker/open-data'),
            }, t('openData')),
            h('button', { style: styles.button, disabled: Boolean(busy), onClick: refresh }, t('refresh')))),
        error ? h('p', { style: styles.error }, `${t('failed')}: ${error}`) : null,
        h('p', { style: styles.hint }, t('hint')),
        h('p', { style: styles.hint }, t('configHint')))
    }

    function ConfigForm(props) {
      const t = props.t
      const [config, setConfig] = React.useState(null)
      const [message, setMessage] = React.useState('')
      const [saving, setSaving] = React.useState(false)

      React.useEffect(() => {
        api('/plugins/job-tracker/config')
          .then((body) => setConfig(body.config))
          .catch((cause) => setMessage(String(cause.message || cause)))
      }, [])

      const update = (key, value) => setConfig((current) => ({ ...current, [key]: value }))

      const save = async () => {
        setSaving(true)
        setMessage('')
        try {
          await api('/plugins/job-tracker/config/save', 'POST', { config })
          setMessage(t('saved'))
        } catch (cause) {
          setMessage(`${t('failed')}: ${String(cause.message || cause)}`)
        } finally {
          setSaving(false)
        }
      }

      if (!config) {
        return h('div', { style: styles.root },
          h('h3', { style: styles.title }, t('configTitle')),
          h('p', { style: styles.hint }, message || t('busy')))
      }

      const textField = (key, label) => h('label', { style: styles.field },
        h('span', { style: styles.key }, label),
        h('input', {
          style: styles.input,
          value: config[key] || '',
          onChange: (event) => update(key, event.target.value),
        }))

      const toggle = (key, label) => h('label', { style: styles.toggle },
        h('input', {
          type: 'checkbox',
          checked: Boolean(config[key]),
          onChange: (event) => update(key, event.target.checked),
        }),
        h('span', null, label))

      return h('div', { style: styles.root },
        h('h3', { style: styles.title }, t('configTitle')),
        h('p', { style: styles.subtitle }, t('configHint')),
        textField('runtimePath', t('runtimePath')),
        textField('dataDir', t('dataDir')),
        textField('runtimeVersion', t('runtimeVersion')),
        textField('downloadMirror', t('downloadMirror')),
        toggle('autoStart', t('autoStart')),
        toggle('autoDownload', t('autoDownload')),
        toggle('createShortcut', t('createShortcut')),
        toggle('stopWithDsh', t('stopWithDsh')),
        h('div', { style: styles.buttons },
          h('button', {
            style: { ...styles.button, ...styles.primary },
            disabled: saving,
            onClick: save,
          }, saving ? t('busy') : t('save'))),
        message ? h('p', { style: styles.hint }, message) : null)
    }

    return {
      inject: ['slots', 'locale'],
      apply(ctx) {
        ctx.effect(() => ctx.locale.register(NS, DICT), 'job-tracker: locale')
        const t = ctx.locale.bind(NS)
        ctx.slots.inject('plugins.tab', () => ctx.slots.register({
          name: 'plugins.tab',
          id: 'job-tracker',
          order: 60,
          label: () => t('tab'),
          locale: NS,
        }, () => h(Panel, { t })))
        ctx.slots.inject('plugins.bundle.config', () => ctx.slots.register({
          name: 'plugins.bundle.config',
          key: 'dsh-job-tracker',
          locale: NS,
        }, () => h(ConfigForm, { t })))
      },
    }
  },
})
