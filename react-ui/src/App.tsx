import { useCallback, useEffect, useMemo, useState } from 'react'
import type { CSSProperties, FormEvent } from 'react'
import './App.css'
import {
  apiGet,
  apiPost,
  apiPatch,
  type Alert,
  type Device,
  type DeviceCreate,
} from './api/client'

type View = 'overview' | 'devices' | 'alerts'

const initialForm: DeviceCreate = {
  device_id: '',
  name: '',
  device_type: 'router',
  ip_address: '',
  status: 'online',
  location: '',
}

function Icon({
  name,
  size = 18,
}: {
  name: 'grid' | 'router' | 'bell' | 'search' | 'plus' | 'refresh' | 'arrow' | 'close'
  size?: number
}) {
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1" /><rect x="14" y="3" width="7" height="7" rx="1" /><rect x="14" y="14" width="7" height="7" rx="1" /><rect x="3" y="14" width="7" height="7" rx="1" /></>,
    router: <><rect x="3" y="8" width="18" height="11" rx="2" /><path d="M7 12h.01M11 12h.01M15 12h.01M19 12h.01M8 19v2m8-2v2M12 5V2m-3 5a4 4 0 0 1 6 0" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /></>,
    search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5" /><path d="M5.6 9a7 7 0 0 1 11.6-2L20 12M4 12l2.8 5a7 7 0 0 0 11.6-2" /></>,
    arrow: <><path d="M7 17 17 7M7 7h10v10" /></>,
    close: <><path d="m18 6-12 12M6 6l12 12" /></>,
  }

  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name]}
    </svg>
  )
}

function formatTime(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

function fetchDashboardData() {
  return Promise.all([
    apiGet<{ status: string }>('/health'),
    apiGet<Device[]>('/devices'),
    apiGet<Alert[]>('/alerts'),
  ]).then(([health, devices, alerts]) => ({ health, devices, alerts }))
}

function App() {
  const [view, setView] = useState<View>('overview')
  const [devices, setDevices] = useState<Device[]>([])
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [apiOnline, setApiOnline] = useState<boolean | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState<DeviceCreate>(initialForm)
  const [saving, setSaving] = useState(false)

  const loadDashboard = useCallback(async (background = false) => {
    if (background) setRefreshing(true)

    try {
      const { health, devices: nextDevices, alerts: nextAlerts } = await fetchDashboardData()
      setError('')
      setApiOnline(health.status === 'ok')
      setDevices(nextDevices)
      setAlerts(nextAlerts)
    } catch (requestError) {
      setApiOnline(false)
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Unable to load the NetPulse API.',
      )
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [])

  useEffect(() => {
    let active = true
    void fetchDashboardData()
      .then(({ health, devices: nextDevices, alerts: nextAlerts }) => {
        if (!active) return
        setError('')
        setApiOnline(health.status === 'ok')
        setDevices(nextDevices)
        setAlerts(nextAlerts)
      })
      .catch((requestError: unknown) => {
        if (!active) return
        setApiOnline(false)
        setError(
          requestError instanceof Error
            ? requestError.message
            : 'Unable to load the NetPulse API.',
        )
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const onlineCount = devices.filter((device) => device.status === 'online').length
  const offlineCount = devices.length - onlineCount
  const filteredDevices = useMemo(() => {
    const query = search.trim().toLowerCase()
    return devices.filter((device) => (
      device.device_id.toLowerCase().includes(query)
      || device.name.toLowerCase().includes(query)
      || (device.location ?? '').toLowerCase().includes(query)
      || device.ip_address.includes(query)
    ))
  }, [devices, search])

  async function submitDevice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    try {
      await apiPost<Device, DeviceCreate>('/devices', {
        ...form,
        location: form.location?.trim() || null,
      })
      setForm(initialForm)
      setShowForm(false)
      await loadDashboard(true)
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Unable to register this device.',
      )
    } finally {
      setSaving(false)
    }
  }

  async function toggleStatus(device: Device) {
    const status = device.status === 'online' ? 'offline' : 'online'
    setError('')
    try {
      await apiPatch<Device, { status: Device['status'] }>(
        `/devices/${encodeURIComponent(device.device_id)}/status`,
        { status },
      )
      await loadDashboard(true)
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : 'Unable to update device status.',
      )
    }
  }

  const title = view === 'overview'
    ? 'Network overview'
    : view === 'devices'
      ? 'Devices'
      : 'Alerts'

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#" onClick={() => setView('overview')}>
          <span className="brand-mark"><span /><span /><span /><span /></span>
          <span className="brand-name">netpulse<span>.</span></span>
        </a>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="main-nav" aria-label="Main navigation">
          <button className={view === 'overview' ? 'nav-item active' : 'nav-item'} onClick={() => setView('overview')}>
            <Icon name="grid" /><span>Overview</span>
          </button>
          <button className={view === 'devices' ? 'nav-item active' : 'nav-item'} onClick={() => setView('devices')}>
            <Icon name="router" /><span>Devices</span><span className="nav-count">{devices.length}</span>
          </button>
          <button className={view === 'alerts' ? 'nav-item active' : 'nav-item'} onClick={() => setView('alerts')}>
            <Icon name="bell" /><span>Alerts</span>{alerts.length > 0 && <span className="nav-count">{alerts.length}</span>}
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="connection-card">
            <span className={apiOnline ? 'connection-dot connected' : 'connection-dot'} />
            <div>
              <strong>{apiOnline ? 'API connected' : apiOnline === false ? 'API offline' : 'Checking API'}</strong>
              <span>MongoDB backend</span>
            </div>
          </div>
          <div className="profile">
            <div className="avatar">NP</div>
            <div className="profile-copy"><strong>NetPulse Admin</strong><span>Network operator</span></div>
            <span className="profile-menu">···</span>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>{title}</strong></div>
          <div className="topbar-actions">
            <span className={`api-pill ${apiOnline ? 'is-online' : ''}`}>
              <span className="connection-dot" />{apiOnline ? 'System operational' : 'Waiting for API'}
            </span>
            <button className="icon-button" aria-label="Refresh dashboard" onClick={() => void loadDashboard(true)} disabled={refreshing}>
              <Icon name="refresh" />
            </button>
            <div className="top-avatar">N</div>
          </div>
        </header>

        <div className="page-content">
          <section className="page-heading">
            <div>
              <div className="eyebrow"><span className="eyebrow-line" />NETWORK MONITORING</div>
              <h1>{title}<span className="heading-period">.</span></h1>
              <p className="page-subtitle">A clear view of your network, all in one place.</p>
            </div>
            <div className="heading-buttons">
              <button className="button button-secondary" onClick={() => void loadDashboard(true)} disabled={refreshing}>
                <Icon name="refresh" size={16} />{refreshing ? 'Refreshing' : 'Refresh'}
              </button>
              <button className="button button-primary" onClick={() => setShowForm(true)}>
                <Icon name="plus" size={17} />Add device
              </button>
            </div>
          </section>

          {error && (
            <div className="error-banner" role="alert">
              <span className="error-symbol">!</span>
              <div><strong>Could not reach the API</strong><span>{error}. Start MongoDB and the FastAPI server to load live data.</span></div>
              <button aria-label="Dismiss error" onClick={() => setError('')}><Icon name="close" size={16} /></button>
            </div>
          )}

          <section className="stat-grid" aria-label="Network summary">
            <article className="stat-card">
              <div className="stat-top"><span className="stat-label">TOTAL DEVICES</span><span className="stat-icon violet"><Icon name="router" size={18} /></span></div>
              <div className="stat-value">{loading ? '—' : devices.length.toString().padStart(2, '0')}</div>
              <div className="stat-foot"><span className="stat-neutral-dot" />Registered in your network</div>
            </article>
            <article className="stat-card">
              <div className="stat-top"><span className="stat-label">ONLINE</span><span className="stat-icon green"><span className="mini-signal">↗</span></span></div>
              <div className="stat-value">{loading ? '—' : onlineCount.toString().padStart(2, '0')}</div>
              <div className="stat-foot"><span className="status-dot online" />Responding normally</div>
            </article>
            <article className="stat-card">
              <div className="stat-top"><span className="stat-label">OFFLINE</span><span className="stat-icon orange"><span className="mini-signal">!</span></span></div>
              <div className="stat-value">{loading ? '—' : offlineCount.toString().padStart(2, '0')}</div>
              <div className="stat-foot"><span className="status-dot offline" />Needs your attention</div>
            </article>
            <article className="stat-card">
              <div className="stat-top"><span className="stat-label">ACTIVE ALERTS</span><span className="stat-icon blue"><Icon name="bell" size={17} /></span></div>
              <div className="stat-value">{loading ? '—' : alerts.length.toString().padStart(2, '0')}</div>
              <div className="stat-foot"><span className="stat-neutral-dot" />From device status changes</div>
            </article>
          </section>

          {view === 'alerts' ? (
            <section className="panel all-alerts-panel">
              <div className="panel-heading">
                <div><h2>All alerts</h2><p>Device status events from your network</p></div>
                <span className="small-count">{alerts.length}</span>
              </div>
              <div className="all-alerts-list">
                {loading ? <p className="empty-alerts">Loading alerts…</p> : alerts.length === 0 ? (
                  <div className="empty-alerts"><span className="empty-alert-icon"><Icon name="bell" size={17} /></span><strong>All quiet</strong><span>No alerts to show right now.</span></div>
                ) : alerts.map((alert, index) => (
                  <article className="alert-item" key={`${alert.device_id}-${alert.timestamp}-${index}`}>
                    <span className="alert-indicator"><Icon name="bell" size={14} /></span>
                    <div className="alert-copy"><strong>{alert.device_id}</strong><span>{alert.message}</span><time>{formatTime(alert.timestamp)}</time></div>
                  </article>
                ))}
              </div>
            </section>
          ) : (
          <section className="content-grid">
            <div className="panel device-panel">
              <div className="panel-heading">
                <div><div className="panel-title-row"><h2>Devices</h2><span className="small-count">{devices.length}</span></div><p>Monitor and manage your connected devices</p></div>
                <button className="text-button" onClick={() => setView('devices')}>View all <Icon name="arrow" size={14} /></button>
              </div>
              <div className="table-toolbar">
                <label className="search-field">
                  <Icon name="search" size={16} />
                  <input aria-label="Search devices" placeholder="Search devices..." value={search} onChange={(event) => setSearch(event.target.value)} />
                  <kbd>/</kbd>
                </label>
                <span className="table-total">{filteredDevices.length} device{filteredDevices.length === 1 ? '' : 's'}</span>
              </div>
              <div className="table-wrap">
                <table>
                  <thead><tr><th>DEVICE</th><th>TYPE</th><th>IP ADDRESS</th><th>STATUS</th><th /></tr></thead>
                  <tbody>
                    {loading ? (
                      <tr><td className="table-message" colSpan={5}>Loading devices…</td></tr>
                    ) : filteredDevices.length === 0 ? (
                      <tr><td className="table-message" colSpan={5}>{devices.length === 0 ? 'No devices yet. Add your first device to get started.' : 'No devices match your search.'}</td></tr>
                    ) : filteredDevices.slice(0, view === 'overview' ? 5 : undefined).map((device) => (
                      <tr key={device.device_id}>
                        <td><div className="device-cell"><span className="device-avatar"><Icon name="router" size={17} /></span><span className="device-copy"><strong>{device.name}</strong><span>{device.device_id}{device.location ? ` · ${device.location}` : ''}</span></span></div></td>
                        <td><span className="type-label">{device.device_type}</span></td>
                        <td><code>{device.ip_address}</code></td>
                        <td><span className={`status-badge ${device.status}`}><span className="status-dot" />{device.status}</span></td>
                        <td><button className="row-action" title={`Mark ${device.status === 'online' ? 'offline' : 'online'}`} onClick={() => void toggleStatus(device)}><Icon name="arrow" size={15} /></button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {devices.length > 5 && view === 'overview' && <button className="table-footer-link" onClick={() => setView('devices')}>See all {devices.length} devices <span>→</span></button>}
            </div>

            <aside className="side-panels">
              <section className="panel health-panel">
                <div className="panel-heading compact"><div><h2>Network health</h2><p>Current device status</p></div><span className="health-icon"><span /></span></div>
                <div className="health-visual">
                  <div className="health-ring" style={{ '--health': `${devices.length ? Math.round((onlineCount / devices.length) * 100) : 0}%` } as CSSProperties}>
                    <div className="health-ring-inner"><strong>{devices.length ? Math.round((onlineCount / devices.length) * 100) : 0}<small>%</small></strong><span>HEALTHY</span></div>
                  </div>
                </div>
                <div className="health-legend"><span><i className="legend-dot green-dot" />Online <strong>{onlineCount}</strong></span><span><i className="legend-dot orange-dot" />Offline <strong>{offlineCount}</strong></span></div>
              </section>

              <section className="panel alerts-panel">
                <div className="panel-heading compact"><div><div className="panel-title-row"><h2>Recent alerts</h2>{alerts.length > 0 && <span className="alert-count">{alerts.length}</span>}</div><p>Latest network events</p></div><button className="text-button icon-text-button" aria-label="View all alerts" onClick={() => setView('alerts')}><Icon name="arrow" size={15} /></button></div>
                <div className="alert-list">
                  {loading ? <p className="empty-alerts">Loading alerts…</p> : alerts.length === 0 ? (
                    <div className="empty-alerts"><span className="empty-alert-icon"><Icon name="bell" size={17} /></span><strong>All quiet</strong><span>No alerts to show right now.</span></div>
                  ) : alerts.slice(0, 4).map((alert, index) => (
                    <article className="alert-item" key={`${alert.device_id}-${alert.timestamp}-${index}`}>
                      <span className="alert-indicator"><Icon name="bell" size={14} /></span>
                      <div className="alert-copy"><strong>{alert.device_id}</strong><span>{alert.message}</span><time>{formatTime(alert.timestamp)}</time></div>
                    </article>
                  ))}
                </div>
              </section>
            </aside>
          </section>
          )}
          <footer className="page-footer"><span>NETPULSE <i /> NETWORK OPERATIONS</span><span>MongoDB-backed monitoring</span></footer>
        </div>
      </main>

      {showForm && (
        <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowForm(false) }}>
          <section className="device-modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
            <div className="modal-heading"><div><span className="modal-kicker">DEVICE MANAGEMENT</span><h2 id="modal-title">Add a device</h2><p>Enter the details for a device on your network.</p></div><button className="icon-button" onClick={() => setShowForm(false)} aria-label="Close dialog"><Icon name="close" /></button></div>
            <form onSubmit={submitDevice}>
              <label>Device ID<input required minLength={1} placeholder="e.g. RTR-101" value={form.device_id} onChange={(event) => setForm({ ...form, device_id: event.target.value })} /></label>
              <label>Device name<input required minLength={1} placeholder="e.g. Branch Router" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /></label>
              <div className="form-row">
                <label>Device type<select value={form.device_type} onChange={(event) => setForm({ ...form, device_type: event.target.value as DeviceCreate['device_type'] })}><option value="router">Router</option><option value="switch">Switch</option><option value="server">Server</option></select></label>
                <label>IP address<input required type="text" inputMode="decimal" pattern="(?:\\d{1,3}\\.){3}\\d{1,3}" placeholder="192.168.1.1" value={form.ip_address} onChange={(event) => setForm({ ...form, ip_address: event.target.value })} /></label>
              </div>
              <label>Location <span className="optional-label">OPTIONAL</span><input placeholder="e.g. Main office" value={form.location ?? ''} onChange={(event) => setForm({ ...form, location: event.target.value })} /></label>
              {error && <p className="form-error" role="alert">{error}</p>}
              <div className="modal-actions"><button type="button" className="button button-secondary" onClick={() => setShowForm(false)}>Cancel</button><button type="submit" className="button button-primary" disabled={saving}>{saving ? 'Adding device…' : <><Icon name="plus" size={16} />Add device</>}</button></div>
            </form>
          </section>
        </div>
      )}
    </div>
  )
}

export default App
