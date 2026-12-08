import { useState } from "react";

export default function AiDiagnostics({ d }) {
  const [loading, setLoading] = useState(false);
  const [reportLoading, setReportLoading] = useState(false);
  const [diagnosis, setDiagnosis] = useState(null);
  const [report, setReport] = useState(null);
  const [showReport, setShowReport] = useState(false);
  const [error, setError] = useState(null);

  const runDiagnosis = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/ai/diagnose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setDiagnosis(data);
    } catch (err) {
      setError("AI diagnostic request failed: " + err.message);
    } finally {
      setLoading(false);
    }
  };

  const generateReport = async () => {
    setReportLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/ai/report", { method: "POST" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setReport(data);
      setShowReport(true);
    } catch (err) {
      setError("Failed to generate incident report: " + err.message);
    } finally {
      setReportLoading(false);
    }
  };

  const getSeverityClass = (sev) => {
    if (sev === "critical") return "chip-critical";
    if (sev === "warning") return "chip-warning";
    return "chip-nominal";
  };

  return (
    <section className="panel ai-panel">
      <div className="ai-header">
        <div>
          <h2>Gemini AI Copilot</h2>
          <p className="small">Automated root-cause diagnostics & multimodal failure explanation</p>
        </div>
        <div className="ai-actions">
          <button
            className="plain ai-btn"
            onClick={runDiagnosis}
            disabled={loading}
          >
            {loading ? "Analyzing..." : "Diagnose Telemetry"}
          </button>
          <button
            className="plain ai-btn secondary"
            onClick={generateReport}
            disabled={reportLoading}
          >
            {reportLoading ? "Compiling..." : "Incident Report"}
          </button>
        </div>
      </div>

      {error && <div className="warn ai-warn">{error}</div>}

      {diagnosis ? (
        <div className="ai-body">
          <div className="ai-meta-bar">
            <span className={`ai-chip ${getSeverityClass(diagnosis.severity)}`}>
              {diagnosis.severity.toUpperCase()}
            </span>
            <span className="ai-cause"><strong>Root Cause:</strong> {diagnosis.root_cause}</span>
            <span className="ai-model">{diagnosis.model_used}</span>
          </div>

          <div className="ai-section">
            <h3>Technical Diagnosis</h3>
            <p className="ai-text">{diagnosis.diagnosis}</p>
          </div>

          <div className="ai-section">
            <h3>Uncertainty & Provenance Analysis</h3>
            <p className="ai-text">{diagnosis.uncertainty_analysis}</p>
          </div>

          {diagnosis.recommendations?.length > 0 && (
            <div className="ai-section">
              <h3>Actionable Maintenance Steps</h3>
              <ol className="ai-list">
                {diagnosis.recommendations.map((rec, idx) => (
                  <li key={idx}>{rec}</li>
                ))}
              </ol>
            </div>
          )}
        </div>
      ) : (
        <p className="note">
          Click <strong>Diagnose Telemetry</strong> to run real-time multimodal failure diagnosis powered by Google Gemini, or <strong>Incident Report</strong> to generate an executive post-mortem.
        </p>
      )}

      {showReport && report && (
        <div className="ai-report-modal">
          <div className="ai-report-card">
            <div className="ai-report-header">
              <h3>Executive Incident Post-Mortem</h3>
              <button className="plain" onClick={() => setShowReport(false)}>Close</button>
            </div>
            <div className="ai-report-content">
              <pre className="ai-markdown">{report.markdown_report}</pre>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
