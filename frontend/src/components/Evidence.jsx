import { MODS } from "../constants.js";

const STATUS = { DEGRADED: "degraded", FROZEN: "frozen", MISSING: "disconnected", OK: "online" };
const list = (a) =>
  a.length <= 1 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`;

export default function Evidence({ d }) {
  return (
    <section className="panel">
      <h2>What was measured and what was estimated</h2>
      <ul className="ledger">
        {MODS.map((k) => {
          const obs = d.observations.find((o) => o.modality === k);
          const inf = d.inferences.find((o) => o.modality === k);
          const exc = d.excluded.find((o) => o.modality === k);

          if (obs) {
            return (
              <li key={k}>
                <span className="tag observed">Observed</span>
                <span className="who">{k}</span>
                <span className="val">{obs.value.toFixed(2)}</span>
                <span className="why">Measured directly. Reliability {Math.round(obs.reliability * 100)}%.</span>
              </li>
            );
          }
          if (inf) {
            return (
              <li key={k}>
                <span className="tag inferred hatch">Inferred</span>
                <span className="who">{k}</span>
                <span className="val">{inf.value.toFixed(2)}</span>
                <span className="why">
                  The {k} is {STATUS[exc?.status] ?? "unavailable"}. Estimated from {list(inf.evidence)}
                  {inf.spread ? `, give or take ${inf.spread.toFixed(2)}` : ""}. This is the likely activity level,
                  not what the {k} would have captured.
                </span>
              </li>
            );
          }
          return (
            <li key={k}>
              <span className="tag none">No data</span>
              <span className="who">{k}</span>
              <span className="val">-</span>
              <span className="why">The {k} is {STATUS[exc?.status] ?? "unavailable"} and nothing could be estimated.</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
