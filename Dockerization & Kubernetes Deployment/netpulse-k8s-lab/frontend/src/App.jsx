import React, { useEffect, useState } from 'react';

export default function App() {
  const [devices, setDevices] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    Promise.all([
      fetch('/api/devices').then((response) => {
        if (!response.ok) throw new Error('Could not load devices');
        return response.json();
      }),
      fetch('/api/alerts').then((response) => {
        if (!response.ok) throw new Error('Could not load alerts');
        return response.json();
      }),
    ])
      .then(([deviceList, alertList]) => {
        if (!active) return;
        setDevices(deviceList);
        setAlerts(alertList);
      })
      .catch((requestError) => active && setError(requestError.message))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, []);

  return (
    <main className="shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="NetPulse home"><span className="brand-mark">N</span>NETPULSE</a>
        <div className="system-status"><span className="status-dot" /> MONITORING ACTIVE</div>
      </header>
      <section className="intro">
        <div><p className="eyebrow">NETWORK OPERATIONS / OVERVIEW</p><h1>Infrastructure<br /><em>at a glance.</em></h1></div>
        <p className="intro-note">Live inventory and recent signals<br />from your monitored network.</p>
      </section>
      <section className="metrics" aria-label="Network summary">
        <div className="metric"><span>REGISTERED DEVICES</span><strong>{loading ? '—' : devices.length.toString().padStart(2, '0')}</strong></div>
        <div className="metric"><span>ONLINE</span><strong>{loading ? '—' : devices.filter((device) => device.status === 'online').length.toString().padStart(2, '0')}</strong></div>
        <div className="metric"><span>RECENT ALERTS</span><strong>{loading ? '—' : alerts.length.toString().padStart(2, '0')}</strong></div>
      </section>
      {error && <p className="notice" role="alert">{error}. Check that the backend and database are running.</p>}
      {loading ? <p className="empty">Connecting to network services…</p> : (
        <section className="content-grid">
          <div className="inventory">
            <div className="section-heading"><div><p className="eyebrow">FLEET</p><h2>Devices</h2></div><span className="count">{devices.length} TOTAL</span></div>
            {devices.length ? <div className="table-wrap"><table><thead><tr><th>DEVICE</th><th>TYPE</th><th>ADDRESS</th><th>STATUS</th></tr></thead><tbody>
              {devices.map((device) => <tr key={device.device_id}><td><strong>{device.name}</strong><small>{device.device_id}{device.location ? ` · ${device.location}` : ''}</small></td><td>{device.device_type}</td><td className="mono">{device.ip_address}</td><td><span className={`pill ${device.status}`}>{device.status}</span></td></tr>)}
            </tbody></table></div> : <p className="empty">No devices registered yet.</p>}
          </div>
          <aside className="alerts">
            <div className="section-heading"><div><p className="eyebrow">SIGNALS</p><h2>Recent alerts</h2></div><span className="count">LATEST 100</span></div>
            {alerts.length ? <ul>{alerts.map((alert, index) => <li key={`${alert.device_id}-${alert.timestamp}-${index}`}><span className="alert-mark">!</span><div><strong>{alert.message}</strong><small>{alert.device_id} · {new Date(alert.timestamp).toLocaleString()}</small></div></li>)}</ul> : <p className="empty">No alerts recorded.</p>}
          </aside>
        </section>
      )}
      <footer><span>NETPULSE / NETWORK INTELLIGENCE</span><span>API <code>/api</code></span></footer>
    </main>
  );
}
