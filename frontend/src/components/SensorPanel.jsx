import { post } from "../live.js";

const LABEL = { OK: "Online", DEGRADED: "Degraded", FROZEN: "Frozen", MISSING: "Disconnected" };
const NAME = { camera: "Camera", audio: "Audio", vibration: "Vibration" };
const FAULTS = [
  ["normal", "Normal"],
  ["degraded", "Degrade"],
  ["frozen", "Freeze"],
  ["missing", "Disconnect"],
];

export default function SensorPanel({ name, s }) {
  const apply = (mode) =>
    mode === "normal" ? post(`/api/recovery/${name}`) : post(`/api/failure/${name}?mode=${mode}`);

  return (
    <article className={`sensor s-${s.status}`}>
      <div className="sensor-head">
        <h3>{NAME[name]}</h3>
        <span className="chip">{LABEL[s.status]}</span>
      </div>

      <div className="rel" role="img" aria-label={`Reliability ${Math.round(s.reliability * 100)} percent`}>
        <div className="rel-fill" style={{ width: `${Math.round(s.reliability * 100)}%` }} />
      </div>
      <p className="small">
        Reliability {Math.round(s.reliability * 100)}%, signal quality {Math.round(s.quality * 100)}%
        {s.simulated && <span className="sim"> Simulated</span>}
        {s.calibration_offset && Math.abs(s.calibration_offset) > 0.001 ? (
          <span className="badge-calib" style={{ marginLeft: '6px' }} title="Recalibrated baseline offset">
            Offset {s.calibration_offset > 0 ? `+${s.calibration_offset.toFixed(3)}` : s.calibration_offset.toFixed(3)}
          </span>
        ) : null}
      </p>
      {s.status !== "OK" && <p className="small excluded">Left out of the estimate until it recovers.</p>}

      <div className="seg" role="group" aria-label={`Fault control for ${NAME[name]}`}>
        {FAULTS.map(([mode, text]) => (
          <button key={mode} aria-pressed={s.fault === mode} onClick={() => apply(mode)}>
            {text}
          </button>
        ))}
      </div>
    </article>
  );
}
