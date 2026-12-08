import { useEffect, useState } from "react";
import { connect } from "./live.js";
import Verdict from "./components/Verdict.jsx";
import SignalLanes from "./components/SignalLanes.jsx";
import Evidence from "./components/Evidence.jsx";
import SensorPanel from "./components/SensorPanel.jsx";
import ScenarioControl from "./components/ScenarioControl.jsx";
import Timeline from "./components/Timeline.jsx";
import AiDiagnostics from "./components/AiDiagnostics.jsx";
import LiveSensorStudio from "./components/LiveSensorStudio.jsx";
import DatabasePanel from "./components/DatabasePanel.jsx";

import { MODS } from "./constants.js";
const WINDOW = 60;

function toPoint(m) {
  const pt = { t: m.tick };
  for (const k of MODS) {
    const s = m.sensors[k];
    const inf = m.inferences.find((i) => i.modality === k);
    pt[`${k}_obs`] = s.status === "OK" ? s.value : null;
    pt[`${k}_bad`] = s.status === "DEGRADED" || s.status === "FROZEN" ? s.value : null;
    pt[`${k}_inf`] = inf ? inf.value : null;
  }
  return pt;
}

function historyRowToPoint(row, idx) {
  const pt = { t: idx - WINDOW };
  for (const k of MODS) {
    const st = row[`${k}_status`];
    const val = row[k];
    pt[`${k}_obs`] = st === "OK" ? val : null;
    pt[`${k}_bad`] = st === "DEGRADED" || st === "FROZEN" ? val : null;
    pt[`${k}_inf`] = null;
  }
  return pt;
}

export default function App() {
  const [d, setD] = useState(null);
  const [online, setOnline] = useState(false);
  const [hist, setHist] = useState([]);

  useEffect(() => {
    fetch(`/api/history?limit=${WINDOW}`)
      .then((r) => (r.ok ? r.json() : []))
      .then((rows) => {
        if (Array.isArray(rows) && rows.length > 0) {
          setHist(rows.map((r, i) => historyRowToPoint(r, i)));
        }
      })
      .catch(() => {});

    return connect((m) => {
      setD(m);
      setHist((h) => [...h.slice(-(WINDOW - 1)), toPoint(m)]);
    }, setOnline);
  }, []);

  const modeText = d
    ? d.mode === "real"
      ? "Real camera and microphone. Vibration is simulated."
      : "All three sensors are simulated."
    : "";

  return (
    <div className="app">
      <header className="top">
        <div>
          <h1>SenseFusion</h1>
          <p className="sub">Keeps estimating what is happening when a sensor stops working.</p>
        </div>
        <div className="status" role="status">
          <span className={`dot ${online ? "on" : "off"}`} />
          {online ? "Live" : "Reconnecting to the server"}
          {d && <span className="mode">{modeText}</span>}
        </div>
      </header>

      {!d ? (
        <section className="panel empty">
          <h2>Waiting for the backend</h2>
          <p>Start it from the backend folder with:</p>
          <code>uvicorn main:app --port 8000</code>
        </section>
      ) : (
        <>
          <LiveSensorStudio d={d} />
          <main className="grid">
          <div className="col">
            <Verdict d={d} />
            <SignalLanes hist={hist} />
            <Evidence d={d} />
            <AiDiagnostics d={d} />
            <DatabasePanel d={d} />
          </div>
          <aside className="col">
            <section className="panel">
              <h2>Sensors</h2>
              <div className="sensors">
                {MODS.map((k) => (
                  <SensorPanel key={k} name={k} s={d.sensors[k]} />
                ))}
              </div>
            </section>
            <ScenarioControl d={d} />
            <Timeline d={d} />
          </aside>
        </main>
      </>
      )}
    </div>
  );
}
