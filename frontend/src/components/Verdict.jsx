const NAMES = {
  idle: "Machine idle",
  active: "Machine running normally",
  abnormal: "Abnormal machine behaviour",
};

const list = (a) =>
  a.length <= 1 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`;
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const pct = (v) => Math.round(v * 100);

export default function Verdict({ d }) {
  if (!d.predicted_state) {
    return (
      <section className="panel verdict">
        <h2 className="headline">Not enough sensor data</h2>
        <p className="basis">{d.message}</p>
        <p className="note">Restore at least one sensor to get an estimate.</p>
      </section>
    );
  }

  const lost = d.excluded.map((e) => e.modality);
  const basis =
    lost.length === 0
      ? `Observed by ${list(d.usable)}.`
      : `Estimated from ${list(d.usable)}. ${cap(list(lost))} ${
          lost.length > 1 ? "are" : "is"
        } not being observed.`;
  const confidence = 1 - d.uncertainty;
  const others = Object.entries(d.distribution)
    .filter(([k]) => k !== d.predicted_state)
    .sort((a, b) => b[1] - a[1]);

  return (
    <section className="panel verdict">
      <h2 className="headline">{NAMES[d.predicted_state] ?? d.predicted_state}</h2>
      <p className="basis">{basis}</p>

      <div
        className="meter"
        role="img"
        aria-label={`Confidence ${pct(confidence)} percent, uncertainty ${pct(d.uncertainty)} percent`}
      >
        <div className="meter-fill" style={{ width: `${pct(confidence)}%` }} />
        <div className="meter-gap hatch" />
      </div>
      <div className="meter-labels">
        <span>Confidence {pct(confidence)}%</span>
        <span>Uncertainty {pct(d.uncertainty)}%</span>
      </div>

      <p className="note">
        Model probability for this state is {pct(d.probability)}%
        {others.length > 0 && (
          <>
            ; next most likely: {NAMES[others[0][0]]?.toLowerCase() ?? others[0][0]} (
            {pct(others[0][1])}%)
          </>
        )}
        . With this sensor set the model scored {pct(d.validation_accuracy)}% on held-out data.
      </p>

      {d.warnings.map((w) => (
        <p className="warn" key={w}>
          {w}
        </p>
      ))}
    </section>
  );
}
