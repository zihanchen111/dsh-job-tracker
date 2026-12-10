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
        start: '启动挂件',
        stop: '停止',
        openData: '打开数据目录',
        refresh: '刷新',
        busy: '处理中…',
        failed: '操作失败',
        hint: '关闭 DSH 后挂件仍可独立运行；插件卸载不会删除数据。',
        configHint: '首次启动会下载并校验运行组件；离线环境可在插件配置里填写 runtimePath。',
        error: '读取状态失败',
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
        start: 'Start widget',
        stop: 'Stop',
        openData: 'Open data folder',
        refresh: 'Refresh',
        busy: 'Working…',
        failed: 'Action failed',
        hint: 'The widget keeps running after DSH closes; uninstalling the plugin does not delete data.',
        configHint: 'The runtime is downloaded and verified on first launch. Offline: set runtimePath in the plugin config.',
        error: 'Could not read status',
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
    }

    async function api(path, method) {
      const response = await fetch(path, {
        method: method || 'GET',
        headers: method === 'POST' ? { 'x-job-tracker-action': '1' } : {},
      })
      const body = await response.json()
      if (!response.ok || body.ok === false) {
        throw new Error((body && body.error) || `HTTP ${response.status}`)
      }
      return body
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
              onClick: () => act('open', '/plugins/job-tracker/open-data'),
            }, t('openData')),
            h('button', { style: styles.button, disabled: Boolean(busy), onClick: refresh }, t('refresh')))),
        error ? h('p', { style: styles.error }, `${t('failed')}: ${error}`) : null,
        h('p', { style: styles.hint }, t('hint')),
        h('p', { style: styles.hint }, t('configHint')))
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
      },
    }
  },
})
