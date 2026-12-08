import { post } from "../live.js";

const SCENES = [
  ["idle", "Idle"],
  ["active", "Running"],
  ["abnormal", "Abnormal"],
];

export default function ScenarioControl({ d }) {
  return (
    <section className="panel">
      <h2>Demo controls</h2>
      <p className="small">
        {d.mode === "real"
          ? "Sets the simulated vibration sensor. Camera and audio come from your real devices."
          : "Sets what the simulated machine is doing."}
      </p>
      <div className="seg" role="group" aria-label="Machine scenario">
        {SCENES.map(([k, text]) => (
          <button key={k} aria-pressed={d.scenario === k} onClick={() => post(`/api/scenario/${k}`)}>
            {text}
          </button>
        ))}
      </div>
      <button className="plain" onClick={() => post("/api/reset")}>
        Restore all sensors
      </button>
    </section>
  );
}
