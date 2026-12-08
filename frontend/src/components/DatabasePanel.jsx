import { useCallback, useEffect, useState } from "react";

const fmtTime = (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour12: false });
const fmtVal = (v) => (v === null || v === undefined ? "--" : Number(v).toFixed(2));

export default function DatabasePanel({ d }) {
  const [stats, setStats] = useState(null);
  const [rows, setRows] = useState([]);
  const [metrics, setMetrics] = useState(null);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const [sRes, hRes] = await Promise.all([
        fetch("/api/db/stats"),
        fetch("/api/history?limit=8"),
      ]);
      if (sRes.ok) setStats(await sRes.json());
      if (hRes.ok) {
        const data = await hRes.json();
        setRows(data.slice().reverse());
      }
    } catch {
      // ignore transient network errors
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    fetch("/api/metrics")
      .then((r) => (r.ok ? r.json() : null))
      .then((m) => {
        if (m) setMetrics(m);
      })
      .catch(() => {});
  }, [refresh]);

  // Refresh DB snapshot periodically alongside live ticks
  useEffect(() => {
    if (d?.tick && d.tick % 5 === 0) {
      refresh();
    }
  }, [d?.tick, refresh]);

  return (
    <section className="panel db-panel">
      <div className="db-header">
        <div>
          <h2>SQLite Persistence &amp; Evaluation</h2>
          <p className="small">
            Every telemetry tick, fault transition, and recovery recalibration is persisted in{" "}
            <code>sensefusion.db</code>.
          </p>
        </div>
        <button className="plain mini-btn" onClick={refresh} disabled={loading}>
          {loading ? "Syncing..." : "Sync DB"}
        </button>
      </div>

      {stats && (
        <div className="db-stats-row">
          <div className="db-stat-pill">
            <span className="db-stat-label">Database</span>
            <strong className={`db-stat-val ${stats.status === "connected" ? "db-ok" : ""}`}>
              {stats.status.toUpperCase()} ({stats.engine})
            </strong>
          </div>
          <div className="db-stat-pill">
            <span className="db-stat-label">Telemetry Rows</span>
            <strong className="db-stat-val">{stats.readings_count.toLocaleString()}</strong>
          </div>
          <div className="db-stat-pill">
            <span className="db-stat-label">Fault Events</span>
            <strong className="db-stat-val">{stats.events_count.toLocaleString()}</strong>
          </div>
          <div className="db-stat-pill">
            <span className="db-stat-label">Recoveries</span>
            <strong className="db-stat-val">{stats.recoveries_count.toLocaleString()}</strong>
          </div>
        </div>
      )}

      {rows.length > 0 && (
        <div className="db-table-wrap">
          <table className="rec db-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Camera</th>
                <th>Audio</th>
                <th>Vibration</th>
                <th>State</th>
                <th>Uncertainty</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td>{fmtTime(r.ts)}</td>
                  <td>
                    {fmtVal(r.camera)} <span className="db-st">({r.camera_status})</span>
                  </td>
                  <td>
                    {fmtVal(r.audio)} <span className="db-st">({r.audio_status})</span>
                  </td>
                  <td>
                    {fmtVal(r.vibration)} <span className="db-st">({r.vibration_status})</span>
                  </td>
                  <td style={{ textTransform: "capitalize", fontWeight: 600 }}>
                    {r.predicted_state || "n/a"}
                  </td>
                  <td>{Math.round((r.uncertainty ?? 1) * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {metrics?.subsets && (
        <div className="db-metrics">
          <div className="db-metrics-title">Held-out Subset Accuracy vs Naive Zero-Fill</div>
          <div className="db-metrics-grid">
            {metrics.subsets.slice(0, 4).map((m) => (
              <div className="db-metric-chip" key={m.available}>
                <span className="db-metric-name">{m.available}</span>
                <strong>{Math.round(m.accuracy_sensefusion * 100)}%</strong>
                <span className="db-metric-base">
                  (naive: {Math.round(m.accuracy_naive_zero_fill * 100)}%)
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
