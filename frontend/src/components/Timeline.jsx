const time = (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour12: false });

export default function Timeline({ d }) {
  return (
    <>
      <section className="panel">
        <h2>Recovery & Recalibration Check</h2>
        {d.recoveries.length === 0 ? (
          <p className="small">When a sensor comes back, its real reading is compared with what we estimated while it was gone, and baseline offsets are recalibrated automatically.</p>
        ) : (
          <table className="rec">
            <thead>
              <tr><th>Sensor</th><th>Estimated</th><th>Actual</th><th>Off by</th><th>Outage</th><th>Recalibration</th></tr>
            </thead>
            <tbody>
              {d.recoveries.map((r) => (
                <tr key={r.ts + r.sensor}>
                  <td style={{ fontWeight: 600 }}>{r.sensor}</td>
                  <td>{r.estimated.toFixed(2)}</td>
                  <td>{r.actual.toFixed(2)}</td>
                  <td>{r.error.toFixed(2)}</td>
                  <td>{r.outage_seconds}s</td>
                  <td>
                    {r.drift_adjustment !== undefined ? (
                      <span className="badge-calib" title={`Recalibrated baseline offset to ${r.calibration_offset > 0 ? `+${r.calibration_offset.toFixed(3)}` : r.calibration_offset.toFixed(3)}`}>
                        {r.drift_adjustment > 0 ? `+${r.drift_adjustment.toFixed(3)}` : r.drift_adjustment.toFixed(3)}
                      </span>
                    ) : (
                      <span className="badge-calib">Active</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {Object.entries(d.recovery_stats || {}).map(([k, v]) => (
          <p className="small" key={k}>
            {k}: average estimate error {v.mean_error.toFixed(2)} over {v.count} recover{v.count === 1 ? "y" : "ies"}
            {v.calibration_offset ? ` (current offset: ${v.calibration_offset > 0 ? `+${v.calibration_offset.toFixed(3)}` : v.calibration_offset.toFixed(3)})` : ""}.
          </p>
        ))}

        {d.calibration_offsets && Object.keys(d.calibration_offsets).length > 0 && (
          <div className="calib-panel">
            <div className="calib-panel-title">Active Modality Baseline Recalibration Offsets:</div>
            <div className="calib-chips">
              {Object.entries(d.calibration_offsets).map(([s, off]) => (
                <div className="calib-chip" key={s}>
                  <strong>{s}:</strong>
                  <code>{off > 0 ? `+${off.toFixed(3)}` : (off || 0).toFixed(3)}</code>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      <section className="panel">
        <h2>Event log</h2>
        {d.events.length === 0 ? (
          <p className="small">No sensor changes yet. Disconnect a sensor to see it logged here.</p>
        ) : (
          <ul className="events">
            {d.events.map((e, i) => (
              <li key={e.ts + e.detail + i} className={e.type}>
                <time>{time(e.ts)}</time>
                <span>{e.detail}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}
