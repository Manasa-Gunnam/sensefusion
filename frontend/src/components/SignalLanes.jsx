import { LineChart, Line, XAxis, YAxis, ResponsiveContainer, ReferenceLine } from "recharts";
import { MODS } from "../constants.js";

const TITLES = { camera: "Camera activity", audio: "Audio level", vibration: "Vibration level" };

export default function SignalLanes({ hist }) {
  return (
    <section className="panel">
      <h2>Signals</h2>
      <div className="legend">
        <span><i className="key solid" /> Observed</span>
        <span><i className="key dashed" /> Inferred</span>
        <span><i className="key dotted" /> Reading not trusted</span>
      </div>
      {MODS.map((k) => (
        <div className="lane" key={k}>
          <div className="lane-title">{TITLES[k]}</div>
          <ResponsiveContainer width="100%" height={96}>
            <LineChart data={hist} margin={{ top: 6, right: 8, bottom: 2, left: 0 }}>
              <XAxis dataKey="t" hide />
              <YAxis domain={[0, 1]} ticks={[0, 0.5, 1]} width={28} tick={{ fontSize: 11, fill: "#5B6F78" }} axisLine={false} tickLine={false} />
              <ReferenceLine y={0.5} stroke="#D3DDE1" />
              <Line dataKey={`${k}_obs`} stroke="#0D6E78" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
              <Line dataKey={`${k}_inf`} stroke="#B45F06" strokeWidth={2} strokeDasharray="6 4" dot={false} connectNulls={false} isAnimationActive={false} />
              <Line dataKey={`${k}_bad`} stroke="#B3261E" strokeWidth={1.5} strokeDasharray="1 3" dot={false} connectNulls={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ))}
      <p className="note">A gap means the sensor produced nothing. The dashed line is an estimate, not a measurement.</p>
    </section>
  );
}
