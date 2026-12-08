"""Pydantic schemas for SenseFusion REST API and WebSocket payloads."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str = Field(..., description="Server health status, typically 'ok'")
    mode: str = Field(..., description="Sensor input mode: 'simulated' or 'real'")
    ticks: int = Field(..., description="Cumulative inference ticks processed")
    model: str = Field(..., description="Model bundle origin (e.g. 'synthetic' or dataset path)")
    gemini_enabled: bool = Field(..., description="Whether Gemini AI integration is enabled")
    gemini_model: str = Field(..., description="Active Gemini model used for AI diagnostics")


class SensorState(BaseModel):
    status: str = Field(..., description="Health status: OK, DEGRADED, FROZEN, or MISSING")
    reliability: float = Field(..., description="Composite reliability score (0.0 - 1.0)")
    quality: float = Field(..., description="Signal quality score (0.0 - 1.0)")
    value: Optional[float] = Field(None, description="Observed raw sensor feature value, or null if missing")
    simulated: bool = Field(True, description="Whether this sensor modality is currently simulated")
    fault: str = Field("normal", description="Injected fault mode: normal, missing, frozen, or degraded")
    calibration_offset: Optional[float] = Field(0.0, description="Active calibration drift offset")
    recalibrated: Optional[bool] = Field(False, description="Whether sensor has been recalibrated upon recovery")


class Observation(BaseModel):
    modality: str = Field(..., description="Sensor name: camera, audio, or vibration")
    value: float = Field(..., description="Observed feature value")
    reliability: float = Field(..., description="Sensor reliability at observation time")
    type: str = Field("OBSERVED", description="Provenance label: always 'OBSERVED'")


class Inference(BaseModel):
    modality: str = Field(..., description="Sensor name reconstructed from other modalities")
    value: float = Field(..., description="Reconstructed feature estimate")
    spread: Optional[float] = Field(None, description="Ensemble standard deviation / spread")
    reliability: Optional[float] = Field(None, description="Reconstruction reliability based on input sensors")
    type: str = Field("INFERRED", description="Provenance label: always 'INFERRED'")
    evidence: List[str] = Field(..., description="Sensor modalities used as input for reconstruction")


class RecoveryRecord(BaseModel):
    sensor: str = Field(..., description="Sensor modality that recovered")
    reconstructed_was: float = Field(..., description="Estimated value right before sensor returned")
    actual_now: float = Field(..., description="True observed reading upon sensor recovery")
    error: float = Field(..., description="Absolute estimation error |actual - reconstructed|")
    ts: float = Field(..., description="Timestamp of recovery event")
    recalibrated: Optional[bool] = Field(True, description="Whether sensor baseline offset was recalibrated")
    drift_adjustment: Optional[float] = Field(None, description="Drift adjustment calculated upon recovery")
    calibration_offset: Optional[float] = Field(None, description="Active sensor baseline calibration offset")


class RecoveryStat(BaseModel):
    count: int = Field(..., description="Number of recovery checks logged")
    mean_error: float = Field(..., description="Mean absolute recovery error")
    calibration_offset: Optional[float] = Field(0.0, description="Current calibration offset")


class PredictionResponse(BaseModel):
    ts: float = Field(..., description="Epoch timestamp of current tick")
    tick: int = Field(..., description="Sequential tick index")
    mode: str = Field(..., description="Sensor mode: simulated or real")
    scenario: str = Field(..., description="Active machine scenario: idle, active, or abnormal")
    sensors: Dict[str, SensorState] = Field(..., description="Per-sensor health and readings")
    usable: List[str] = Field(..., description="Sensors currently healthy enough to use for inference")
    observations: List[Observation] = Field(default_factory=list, description="Direct sensor observations")
    inferences: List[Inference] = Field(default_factory=list, description="Reconstructed feature estimates")
    excluded: List[Any] = Field(default_factory=list, description="Sensors excluded from classification")
    warnings: List[str] = Field(default_factory=list, description="Active system warnings")
    fused_activity: Optional[float] = Field(None, description="Composite activity index (0.0 - 1.0)")
    predicted_state: Optional[str] = Field(None, description="Predicted machine state: idle, active, or abnormal")
    probability: Optional[float] = Field(None, description="Ensemble mean class probability")
    uncertainty: float = Field(..., description="Quantified uncertainty score (0.0 - 1.0)")
    distribution: Optional[Dict[str, float]] = Field(None, description="Probability distribution across states")
    validation_accuracy: Optional[float] = Field(None, description="Held-out validation accuracy for this sensor subset")
    message: Optional[str] = Field(None, description="Informational message or fault notice")
    events: List[Dict[str, Any]] = Field(default_factory=list, description="Recent sensor health transition events")
    recoveries: List[Dict[str, Any]] = Field(default_factory=list, description="Recent sensor recovery comparisons")
    recovery_stats: Dict[str, Any] = Field(default_factory=dict, description="Recovery error statistics per sensor")
    recalibrations: Optional[List[Dict[str, Any]]] = Field(default_factory=list, description="Recent sensor recalibration actions")
    calibration_offsets: Optional[Dict[str, float]] = Field(default_factory=dict, description="Active calibration baseline offsets")
    audio_waveform: Optional[List[float]] = Field(default_factory=list, description="Recent audio oscilloscope waveform samples")
    vibration_waveform: Optional[List[float]] = Field(default_factory=list, description="Recent vibration oscillation samples")
    camera_situation: Optional[Dict[str, Any]] = Field(None, description="Gemini AI vision analysis")
    audio_situation: Optional[Dict[str, Any]] = Field(None, description="Gemini AI acoustic analysis")


class FaultRequest(BaseModel):
    mode: str = Field("missing", description="Fault mode to inject: 'missing', 'frozen', or 'degraded'")


class ScenarioRequest(BaseModel):
    state: str = Field(..., description="Simulated scenario state: 'idle', 'active', or 'abnormal'")


class ActionResponse(BaseModel):
    ok: bool = True
    message: Optional[str] = None
    data: Optional[Dict[str, Any]] = None


class AiDiagnosisRequest(BaseModel):
    query: Optional[str] = Field(None, description="Optional custom engineering question for Gemini")


class AiDiagnosisResponse(BaseModel):
    timestamp: float = Field(..., description="Timestamp of AI diagnosis")
    status: str = Field("success", description="Status of diagnostic analysis: success or fallback")
    severity: str = Field("nominal", description="Assessment severity: nominal, warning, or critical")
    root_cause: str = Field(..., description="Identified root cause or sensor discrepancy")
    diagnosis: str = Field(..., description="Engineering diagnosis synthesizing multimodal telemetry")
    recommendations: List[str] = Field(..., description="Actionable maintenance steps for technicians")
    uncertainty_analysis: str = Field(..., description="Explanation of uncertainty and reconstruction confidence")
    model_used: str = Field(..., description="Gemini model that generated this diagnosis")


class AiIncidentReportResponse(BaseModel):
    timestamp: float = Field(..., description="Timestamp of report generation")
    incident_count: int = Field(..., description="Number of events/recoveries analyzed")
    markdown_report: str = Field(..., description="Full executive incident report in markdown format")
    model_used: str = Field(..., description="Gemini model that compiled the report")


class InspectCameraRequest(BaseModel):
    image_b64: Optional[str] = Field(None, description="Base64 JPEG data URL from browser webcam")
    activity: Optional[float] = Field(None, ge=0.0, le=1.0, description="Optional motion activity score")


class InspectAudioRequest(BaseModel):
    audio_b64: Optional[str] = Field(None, description="Base64 WAV audio data URL from browser microphone")
    activity: Optional[float] = Field(None, ge=0.0, le=1.0, description="Optional RMS acoustic level")


class DbStatsResponse(BaseModel):
    status: str
    engine: str
    readings_count: int
    events_count: int
    recoveries_count: int
