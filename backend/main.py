"""SenseFusion FastAPI Server.

Multimodal industrial monitoring with failure estimation, quantified uncertainty,
provenance tracking, and Google Gemini AI diagnostics.

Run: uvicorn main:app --port 8000
"""
import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response, WebSocket, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from ai_service import GeminiService
from config import MODS, REPORT_PATH, STATES, TICK_SECONDS
from pipeline import Pipeline
from schemas import (
    AiDiagnosisRequest,
    AiDiagnosisResponse,
    AiIncidentReportResponse,
    DbStatsResponse,
    HealthResponse,
    InspectAudioRequest,
    InspectCameraRequest,
    PredictionResponse,
    SensorState,
)
from sensors import FaultInjector

logger = logging.getLogger("sensefusion.main")
clients: set[WebSocket] = set()


async def broadcast_loop(pipeline: Pipeline):
    """Periodic tick loop broadcasting live inference updates to connected WebSocket clients."""
    while True:
        started = time.time()
        try:
            msg = await asyncio.to_thread(pipeline.tick)
            for ws in list(clients):
                try:
                    await ws.send_json(msg)
                except Exception:  # noqa: BLE001
                    clients.discard(ws)
        except Exception as e:  # noqa: BLE001
            logger.error("[loop] tick failed: %s", e)
        elapsed = time.time() - started
        await asyncio.sleep(max(0.05, TICK_SECONDS - elapsed))


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI application lifespan managing pipeline worker and AI service lifecycle."""
    pipeline = await asyncio.to_thread(Pipeline)
    ai_service = GeminiService()

    app.state.pipeline = pipeline
    app.state.ai_service = ai_service

    loop_task = asyncio.create_task(broadcast_loop(pipeline))
    logger.info("SenseFusion pipeline and broadcast loop initialized.")
    yield
    loop_task.cancel()
    pipeline.close()
    logger.info("SenseFusion pipeline terminated safely.")


TAGS_METADATA = [
    {
        "name": "Monitoring",
        "description": "Real-time multimodal sensor health, predictions, and WebSocket telemetry feeds.",
    },
    {
        "name": "AI Diagnostics",
        "description": "Google Gemini multimodal diagnostics, root-cause failure analysis, and incident reporting.",
    },
    {
        "name": "Sensor Streaming & Access",
        "description": "Live video frame streaming, camera MJPEG feed, audio waveforms, and sensor overrides.",
    },
    {
        "name": "Controls",
        "description": "Sensor fault injection (degrade, freeze, disconnect) and machine scenario overrides.",
    },
    {
        "name": "History & Evaluation",
        "description": "Historical telemetry logs, sensor transition events, and held-out benchmark reports.",
    },
]

app = FastAPI(
    title="SenseFusion Multimodal Monitoring API",
    description=(
        "SenseFusion estimates machine conditions when sensors fail, calculates uncertainty "
        "via ensemble spread, tracks observed vs inferred provenance, and integrates Google Gemini "
        "for automated root-cause diagnostics and mitigation advice."
    ),
    version="2.0.0",
    openapi_tags=TAGS_METADATA,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Dependency Providers ---------------------------------------------------

def get_pipeline(request: Request) -> Pipeline:
    """Retrieve the shared Pipeline instance from application state."""
    pipeline = getattr(request.app.state, "pipeline", None)
    if not pipeline:
        raise HTTPException(status_code=503, detail="Pipeline engine is not yet initialized.")
    return pipeline


def get_ai_service(request: Request) -> GeminiService:
    """Retrieve the Gemini AI service instance from application state."""
    ai_service = getattr(request.app.state, "ai_service", None)
    if not ai_service:
        raise HTTPException(status_code=503, detail="Gemini AI service is not yet initialized.")
    return ai_service


def validate_sensor_name(sensor: str) -> str:
    """Validate that the given sensor name is recognized."""
    if sensor not in MODS:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown sensor '{sensor}'. Recognized modalities: {MODS}",
        )
    return sensor


# ---- Monitoring Endpoints ---------------------------------------------------

@app.get(
    "/api/health",
    response_model=HealthResponse,
    tags=["Monitoring"],
    summary="Get system health and engine status",
)
def get_health(
    pipeline: Pipeline = Depends(get_pipeline),
    ai_service: GeminiService = Depends(get_ai_service),
) -> HealthResponse:
    """Returns the current operational status, sensor input mode, and Gemini AI integration status."""
    return HealthResponse(
        status="ok",
        mode=pipeline.mode,
        ticks=pipeline.tick_count,
        model=pipeline.engine.b["meta"].get("origin", "synthetic"),
        gemini_enabled=ai_service.is_configured,
        gemini_model=ai_service.model,
    )


@app.get(
    "/api/sensors",
    response_model=Dict[str, SensorState],
    tags=["Monitoring"],
    summary="Get current health and reading of each sensor",
)
def get_sensors(pipeline: Pipeline = Depends(get_pipeline)) -> Dict[str, Any]:
    """Returns the latest reading, reliability, signal quality, and status for all sensors."""
    if not pipeline.last_msg or "sensors" not in pipeline.last_msg:
        return {}
    return pipeline.last_msg["sensors"]


@app.get(
    "/api/prediction",
    response_model=PredictionResponse,
    tags=["Monitoring"],
    summary="Get latest multimodal state prediction",
)
def get_prediction(pipeline: Pipeline = Depends(get_pipeline)) -> Dict[str, Any]:
    """Returns the latest complete telemetry snapshot, predicted machine state, and uncertainty."""
    if not pipeline.last_msg:
        raise HTTPException(status_code=503, detail="Telemetry pipeline has not produced a tick yet.")
    return pipeline.last_msg


# ---- AI Diagnostics Endpoints -----------------------------------------------

@app.post(
    "/api/ai/diagnose",
    response_model=AiDiagnosisResponse,
    tags=["AI Diagnostics"],
    summary="Generate Gemini root-cause diagnosis from live telemetry",
)
async def diagnose_telemetry(
    request: AiDiagnosisRequest = AiDiagnosisRequest(),
    pipeline: Pipeline = Depends(get_pipeline),
    ai_service: GeminiService = Depends(get_ai_service),
) -> AiDiagnosisResponse:
    """Analyzes the live sensor snapshot, detected failures, and reconstructed features using Google Gemini.

    Returns root-cause explanation, anomaly severity, and actionable maintenance steps.
    """
    snapshot = pipeline.last_msg or pipeline.tick()
    result = await ai_service.diagnose(snapshot, query=request.query)
    return AiDiagnosisResponse(**result)


@app.post(
    "/api/ai/report",
    response_model=AiIncidentReportResponse,
    tags=["AI Diagnostics"],
    summary="Generate Gemini incident post-mortem report",
)
async def generate_incident_report(
    pipeline: Pipeline = Depends(get_pipeline),
    ai_service: GeminiService = Depends(get_ai_service),
) -> AiIncidentReportResponse:
    """Compiles recent sensor events, recovery comparisons, and telemetry history into an executive report."""
    events = pipeline.db.events(50) if pipeline.db else list(pipeline.events)
    recoveries = pipeline.db.recoveries(25) if pipeline.db else list(pipeline.recoveries)
    history = pipeline.db.history(20) if pipeline.db else []

    result = await ai_service.generate_incident_report(events, recoveries, history)
    return AiIncidentReportResponse(**result)


@app.post(
    "/api/ai/inspect-camera",
    tags=["AI Diagnostics"],
    summary="Inspect visual scene and analyze situation using Gemini Vision",
)
async def inspect_camera_scene(
    image_b64: Optional[str] = Query(None, description="Optional base64 JPEG from browser webcam"),
    payload: Optional[InspectCameraRequest] = Body(default=None),
    pipeline: Pipeline = Depends(get_pipeline),
    ai_service: GeminiService = Depends(get_ai_service),
):
    """Inspects the camera image using Gemini Vision to analyze what is happening in the scene."""
    import base64
    b64_src = (payload.image_b64 if payload and payload.image_b64 else None) or image_b64
    if b64_src:
        raw_b64 = b64_src.split(",")[-1]
        jpeg_bytes = base64.b64decode(raw_b64)
        if payload and payload.activity is not None:
            pipeline.set_sensor_override("camera", payload.activity)
    else:
        jpeg_bytes = pipeline.get_camera_jpeg()

    res = await ai_service.inspect_camera(jpeg_bytes)
    pipeline.camera_situation = res
    return res


@app.post(
    "/api/ai/inspect-audio",
    tags=["AI Diagnostics"],
    summary="Classify acoustic situation and detect sound events using Gemini",
)
async def inspect_audio_scene(
    audio_b64: Optional[str] = Query(None, description="Optional base64 WAV from browser microphone"),
    payload: Optional[InspectAudioRequest] = Body(default=None),
    pipeline: Pipeline = Depends(get_pipeline),
    ai_service: GeminiService = Depends(get_ai_service),
):
    """Listens to recorded audio and classifies sound categories (speech, hum, grinding, impact) using Gemini."""
    import base64
    b64_src = (payload.audio_b64 if payload and payload.audio_b64 else None) or audio_b64
    if b64_src:
        raw_b64 = b64_src.split(",")[-1]
        wav_bytes = base64.b64decode(raw_b64)
        if payload and payload.activity is not None:
            pipeline.set_sensor_override("audio", payload.activity)
    else:
        wav_bytes = pipeline.get_audio_wav()

    res = await ai_service.inspect_audio(wav_bytes)
    pipeline.audio_situation = res
    return res


# ---- Sensor Streaming & Live Access Endpoints -------------------------------

@app.get(
    "/api/camera/frame",
    tags=["Sensor Streaming & Access"],
    summary="Get current camera frame as JPEG image",
)
def get_camera_frame(pipeline: Pipeline = Depends(get_pipeline)):
    """Returns the latest captured camera or simulated optical frame as a raw JPEG image."""
    frame_bytes = pipeline.get_camera_jpeg()
    if not frame_bytes:
        raise HTTPException(status_code=404, detail="Camera frame unavailable")
    return Response(content=frame_bytes, media_type="image/jpeg")


@app.get(
    "/api/camera/stream",
    tags=["Sensor Streaming & Access"],
    summary="Live MJPEG video stream of the camera",
)
def get_camera_stream(pipeline: Pipeline = Depends(get_pipeline)):
    """Provides a continuous multipart/x-mixed-replace MJPEG video stream of the camera feed."""
    async def frame_generator():
        while True:
            frame = pipeline.get_camera_jpeg()
            if frame:
                yield (b"--frame\r\n"
                       b"Content-Type: image/jpeg\r\n\r\n" + frame + b"\r\n")
            await asyncio.sleep(0.08)  # ~12 FPS for smooth responsive web video

    return StreamingResponse(frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.post(
    "/api/sensors/mode/{mode}",
    tags=["Sensor Streaming & Access"],
    summary="Switch sensor capture mode (real vs simulated)",
)
def switch_sensor_mode(mode: str, pipeline: Pipeline = Depends(get_pipeline)):
    """Switches the hardware pipeline between 'real' (live OpenCV webcam + sounddevice) and 'simulated'."""
    if mode not in ("real", "simulated"):
        raise HTTPException(status_code=400, detail="mode must be 'real' or 'simulated'")
    res = pipeline.switch_mode(mode)
    return res


@app.post(
    "/api/sensors/override/{sensor}",
    tags=["Sensor Streaming & Access"],
    summary="Manually override or pulse a sensor reading (e.g. vibration slider or tap)",
)
def override_sensor(
    sensor: str,
    value: Optional[float] = Query(None, description="Override value between 0.0 and 1.0, or empty to clear"),
    pipeline: Pipeline = Depends(get_pipeline),
):
    """Overrides a sensor value in real time (e.g. from user vibration slider or tap button)."""
    validate_sensor_name(sensor)
    pipeline.set_sensor_override(sensor, value)
    return {"sensor": sensor, "override": value}


# ---- Controls Endpoints -----------------------------------------------------

@app.post(
    "/api/failure/{sensor}",
    tags=["Controls"],
    summary="Inject a fault into a sensor",
)
def inject_fault(
    sensor: str,
    mode: str = Query("missing", description="Fault mode: missing, frozen, or degraded"),
    pipeline: Pipeline = Depends(get_pipeline),
) -> Dict[str, Any]:
    """Injects a simulated or software fault into the designated sensor modality."""
    validate_sensor_name(sensor)
    if mode not in FaultInjector.MODES or mode == "normal":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="mode must be one of: 'degraded', 'frozen', 'missing'",
        )
    pipeline.set_fault(sensor, mode)
    return {"sensor": sensor, "fault": mode, "status": "injected"}


@app.post(
    "/api/recovery/{sensor}",
    tags=["Controls"],
    summary="Recover a sensor back to normal",
)
def recover_sensor(
    sensor: str,
    pipeline: Pipeline = Depends(get_pipeline),
) -> Dict[str, Any]:
    """Removes any active injected fault from the sensor, allowing it to recover."""
    validate_sensor_name(sensor)
    pipeline.set_fault(sensor, "normal")
    return {"sensor": sensor, "fault": "normal", "status": "recovered"}


@app.post(
    "/api/scenario/{state}",
    tags=["Controls"],
    summary="Change simulated machine operating condition",
)
def set_scenario(
    state: str,
    pipeline: Pipeline = Depends(get_pipeline),
) -> Dict[str, Any]:
    """Sets simulated operating condition: 'idle', 'active', or 'abnormal'."""
    if state not in STATES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"state must be one of {STATES}",
        )
    pipeline.set_scenario(state)
    return {"scenario": state, "status": "updated"}


@app.post(
    "/api/reset",
    tags=["Controls"],
    summary="Reset all sensors and clear faults",
)
def reset_all(pipeline: Pipeline = Depends(get_pipeline)) -> Dict[str, bool]:
    """Restores all sensors to normal operational status and clears faults."""
    pipeline.reset()
    return {"ok": True}


# ---- History & Evaluation Endpoints -----------------------------------------

@app.get(
    "/api/history",
    tags=["History & Evaluation"],
    summary="Retrieve stored telemetry history",
)
def get_history(
    limit: int = Query(200, ge=1, le=1000, description="Maximum entries to return"),
    pipeline: Pipeline = Depends(get_pipeline),
) -> List[Dict[str, Any]]:
    """Returns stored historical sensor readings and predictions from SQLite."""
    return pipeline.db.history(limit) if pipeline.db else []


@app.get(
    "/api/events",
    tags=["History & Evaluation"],
    summary="Retrieve sensor health transition events",
)
def get_events(
    limit: int = Query(100, ge=1, le=500, description="Maximum events to return"),
    pipeline: Pipeline = Depends(get_pipeline),
) -> List[Dict[str, Any]]:
    """Returns logged sensor lifecycle events (e.g. OK -> MISSING, DEGRADED -> OK)."""
    return pipeline.db.events(limit) if pipeline.db else []


@app.get(
    "/api/recoveries",
    tags=["History & Evaluation"],
    summary="Retrieve sensor recovery comparison records",
)
def get_recoveries(
    limit: int = Query(100, ge=1, le=500, description="Maximum recovery records to return"),
    pipeline: Pipeline = Depends(get_pipeline),
) -> List[Dict[str, Any]]:
    """Returns audit log comparing earlier inferred estimates against real readings upon recovery."""
    return pipeline.db.recoveries(limit) if pipeline.db else []


@app.get(
    "/api/db/stats",
    response_model=DbStatsResponse,
    tags=["History & Evaluation"],
    summary="Get SQLite database connection status and row counts",
)
def get_db_stats(pipeline: Pipeline = Depends(get_pipeline)) -> DbStatsResponse:
    """Returns live SQLite persistence row counts for readings, events, and recoveries."""
    if not pipeline.db:
        return DbStatsResponse(
            status="disabled",
            engine="none",
            readings_count=0,
            events_count=0,
            recoveries_count=0,
        )
    return DbStatsResponse(**pipeline.db.stats())


@app.get(
    "/api/metrics",
    tags=["History & Evaluation"],
    summary="Retrieve offline evaluation and calibration report",
)
def get_metrics() -> Dict[str, Any]:
    """Returns benchmark metrics: accuracy across all sensor subsets, reconstruction MAE, and latency."""
    if not REPORT_PATH.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation report not found. Run 'python evaluate.py' to generate.",
        )
    return json.loads(REPORT_PATH.read_text())


# ---- Live WebSocket Endpoint ------------------------------------------------

@app.websocket("/ws/live")
async def live_websocket(ws: WebSocket):
    """WebSocket stream sending 1 JSON telemetry packet per second to subscribed dashboards."""
    await ws.accept()
    clients.add(ws)
    pipeline = getattr(app.state, "pipeline", None)
    if pipeline and pipeline.last_msg:
        await ws.send_json(pipeline.last_msg)
    try:
        while True:
            await ws.receive_text()
    except Exception:  # noqa: BLE001
        clients.discard(ws)


# ---- Static Frontend Production Mount ---------------------------------------

frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
