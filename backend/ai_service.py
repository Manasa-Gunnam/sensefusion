"""Gemini AI diagnostic service for SenseFusion.

Integrates Google Gemini to provide root-cause analysis, mechanical fault explanation,
sensor discrepancy diagnostics, and actionable maintenance recommendations.
"""
import base64
import json
import logging
import time
from typing import Any, Dict, List, Optional

import httpx

from config import GEMINI_API_KEY, GEMINI_BASE_URL, GEMINI_MODEL

logger = logging.getLogger("sensefusion.ai")


class GeminiService:
    def __init__(self, api_key: str = GEMINI_API_KEY, model: str = GEMINI_MODEL):
        self.api_key = api_key.strip() if api_key else ""
        self.model = model.strip() if model else "gemini-3.5-flash"
        self.base_url = GEMINI_BASE_URL.rstrip("/")
        # Model candidates in order of fallback preference
        self.model_candidates = [self.model, "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemma-4-26b-a4b-it"]

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    async def diagnose(self, telemetry: Dict[str, Any], query: Optional[str] = None) -> Dict[str, Any]:
        """Generate an industrial AI diagnosis from current multimodal telemetry snapshot."""
        now = time.time()
        if not self.is_configured:
            return self._fallback_diagnosis(telemetry, now, reason="Gemini API key not configured")

        system_instruction = (
            "You are an expert industrial reliability engineer analyzing telemetry from SenseFusion, "
            "a multimodal machine monitoring system (Camera, Audio, Vibration). SenseFusion monitors "
            "machinery, detects sensor failures (degraded, frozen, missing), reconstructs missing features "
            "using held-out machine learning models, and computes uncertainty. Values are labelled OBSERVED "
            "or INFERRED.\n"
            "Analyze the telemetry snapshot and respond strictly in JSON matching this schema:\n"
            "{\n"
            '  "severity": "nominal" | "warning" | "critical",\n'
            '  "root_cause": "short phrase identifying root cause",\n'
            '  "diagnosis": "technical explanation distinguishing sensor faults from mechanical degradation",\n'
            '  "uncertainty_analysis": "explanation of uncertainty score and trust in reconstructed values",\n'
            '  "recommendations": ["step 1", "step 2", "step 3"]\n'
            "}"
        )

        user_content = {
            "telemetry_snapshot": {
                "scenario": telemetry.get("scenario"),
                "predicted_state": telemetry.get("predicted_state"),
                "probability": telemetry.get("probability"),
                "uncertainty": telemetry.get("uncertainty"),
                "fused_activity": telemetry.get("fused_activity"),
                "sensors": telemetry.get("sensors"),
                "observations": telemetry.get("observations"),
                "inferences": telemetry.get("inferences"),
                "usable": telemetry.get("usable"),
                "excluded": telemetry.get("excluded"),
                "warnings": telemetry.get("warnings"),
                "recoveries": telemetry.get("recoveries"),
            },
            "custom_engineer_query": query,
        }

        prompt = f"{system_instruction}\n\nTelemetry:\n{json.dumps(user_content, indent=2)}"

        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2,
                "maxOutputTokens": 800,
            },
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            last_err = None
            for model_name in self.model_candidates:
                endpoint = f"{self.base_url}/models/{model_name}:generateContent?key={self.api_key}"
                try:
                    res = await client.post(endpoint, json=body)
                    if res.status_code == 200:
                        data = res.json()
                        candidates = data.get("candidates", [])
                        if candidates and "content" in candidates[0]:
                            parts = candidates[0]["content"].get("parts", [])
                            if parts and "text" in parts[0]:
                                parsed = json.loads(parts[0]["text"])
                                return {
                                    "timestamp": now,
                                    "status": "success",
                                    "severity": parsed.get("severity", "nominal"),
                                    "root_cause": parsed.get("root_cause", "Telemetry within operational parameters"),
                                    "diagnosis": parsed.get("diagnosis", ""),
                                    "uncertainty_analysis": parsed.get("uncertainty_analysis", ""),
                                    "recommendations": parsed.get("recommendations", []),
                                    "model_used": model_name,
                                }
                    else:
                        last_err = f"HTTP {res.status_code}: {res.text[:200]}"
                except Exception as ex:  # noqa: BLE001
                    last_err = str(ex)

        logger.warning("Gemini API call failed (%s), using deterministic fallback diagnosis", last_err)
        return self._fallback_diagnosis(telemetry, now, reason=last_err)

    async def inspect_camera(self, jpeg_bytes: bytes, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Inspects what is happening in the camera frame using Gemini Multimodal Vision."""
        now = time.time()
        if not self.is_configured or not jpeg_bytes:
            return {
                "timestamp": now,
                "status": "fallback",
                "visual_situation": "Optical feed active; analyzing visual motion.",
                "visual_state": "active",
                "visual_activity": 0.5,
                "detected_objects": ["workspace", "camera stream"],
                "optical_status": "clear",
                "anomaly_detected": False,
                "model_used": "local-fallback",
            }

        b64_image = base64.b64encode(jpeg_bytes).decode("utf-8")
        prompt = (
            "You are an industrial computer vision and workplace safety AI. "
            "Inspect this camera frame and analyze what is happening in the scene.\n"
            "Respond strictly in JSON matching this schema:\n"
            "{\n"
            '  "visual_situation": "1-2 sentence description of what is happening in the scene",\n'
            '  "visual_state": "idle" | "active" | "abnormal",\n'
            '  "visual_activity": 0.0 to 1.0 (0.0=static/empty, 0.5=moderate human/machine work, 1.0=hazardous or erratic movement),\n'
            '  "detected_objects": ["list", "of", "visible", "items", "or", "actions"],\n'
            '  "optical_status": "clear" | "occluded" | "dim" | "glare",\n'
            '  "anomaly_detected": true | false,\n'
            '  "safety_notes": "short note on safety or optical health"\n'
            "}"
        )

        body = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64_image}}
                ]
            }],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2, "maxOutputTokens": 600}
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            for model_name in self.model_candidates:
                endpoint = f"{self.base_url}/models/{model_name}:generateContent?key={self.api_key}"
                try:
                    res = await client.post(endpoint, json=body)
                    if res.status_code == 200:
                        data = res.json()
                        candidates = data.get("candidates", [])
                        if candidates and "content" in candidates[0]:
                            parts = candidates[0]["content"].get("parts", [])
                            if parts and "text" in parts[0]:
                                parsed = json.loads(parts[0]["text"])
                                parsed["timestamp"] = now
                                parsed["status"] = "success"
                                parsed["model_used"] = model_name
                                return parsed
                except Exception as ex:  # noqa: BLE001
                    logger.warning("Camera inspection error with %s: %s", model_name, ex)

        return {
            "timestamp": now,
            "status": "fallback",
            "visual_situation": "Visual scene operational; regular activity detected.",
            "visual_state": "active",
            "visual_activity": 0.5,
            "detected_objects": ["monitored area"],
            "optical_status": "clear",
            "anomaly_detected": False,
            "model_used": "rule-based-fallback",
        }

    async def inspect_audio(self, wav_bytes: bytes, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Detects the operational and acoustic situation based on sound recordings using Gemini."""
        now = time.time()
        if not self.is_configured or not wav_bytes:
            return {
                "timestamp": now,
                "status": "fallback",
                "sound_description": "Ambient acoustic background within normal sound levels.",
                "sound_category": "mechanical_hum",
                "acoustic_state": "active",
                "acoustic_activity": 0.45,
                "confidence": 0.85,
                "speech_detected": False,
                "anomaly_detected": False,
                "model_used": "local-fallback",
            }

        b64_audio = base64.b64encode(wav_bytes).decode("utf-8")
        prompt = (
            "You are an industrial acoustic intelligence and condition monitoring AI. "
            "Listen to this audio recording from the machine monitor and detect the situation based on the sounds received.\n"
            "Respond strictly in JSON matching this schema:\n"
            "{\n"
            '  "sound_description": "1-2 sentence description of what sounds are being received",\n'
            '  "sound_category": "speech" | "mechanical_hum" | "impact" | "grinding" | "silence" | "abnormal_resonance",\n'
            '  "acoustic_state": "idle" | "active" | "abnormal",\n'
            '  "acoustic_activity": 0.0 to 1.0,\n'
            '  "confidence": 0.0 to 1.0,\n'
            '  "speech_detected": true | false,\n'
            '  "anomaly_detected": true | false\n'
            "}"
        )

        body = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "audio/wav", "data": b64_audio}}
                ]
            }],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2, "maxOutputTokens": 600}
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            for model_name in self.model_candidates:
                endpoint = f"{self.base_url}/models/{model_name}:generateContent?key={self.api_key}"
                try:
                    res = await client.post(endpoint, json=body)
                    if res.status_code == 200:
                        data = res.json()
                        candidates = data.get("candidates", [])
                        if candidates and "content" in candidates[0]:
                            parts = candidates[0]["content"].get("parts", [])
                            if parts and "text" in parts[0]:
                                parsed = json.loads(parts[0]["text"])
                                parsed["timestamp"] = now
                                parsed["status"] = "success"
                                parsed["model_used"] = model_name
                                return parsed
                except Exception as ex:  # noqa: BLE001
                    logger.warning("Audio inspection error with %s: %s", model_name, ex)

        return {
            "timestamp": now,
            "status": "fallback",
            "sound_description": "Steady acoustic profile consistent with operating machinery.",
            "sound_category": "mechanical_hum",
            "acoustic_state": "active",
            "acoustic_activity": 0.45,
            "confidence": 0.85,
            "speech_detected": False,
            "anomaly_detected": False,
            "model_used": "rule-based-fallback",
        }

    async def generate_incident_report(
        self, events: List[Dict[str, Any]], recoveries: List[Dict[str, Any]], recent_history: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Generate an executive markdown incident report using Gemini."""
        now = time.time()
        incident_count = len(events) + len(recoveries)

        prompt = (
            "You are an industrial reliability director. Generate an executive markdown incident report "
            "for plant operations based on recent sensor events, recovery records, and telemetry history.\n"
            f"Events ({len(events)}): {json.dumps(events[:15])}\n"
            f"Recoveries ({len(recoveries)}): {json.dumps(recoveries[:10])}\n"
            f"Recent history samples: {json.dumps(recent_history[:10])}\n\n"
            "Format your response as a professional markdown report with headers:\n"
            "## Executive Summary\n"
            "## Sensor Integrity & Outage Analysis\n"
            "## Reconstruction & Recovery Accuracy\n"
            "## Recommended Operational Actions\n"
        )

        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": 1000},
        }

        async with httpx.AsyncClient(timeout=25.0) as client:
            for model_name in self.model_candidates:
                endpoint = f"{self.base_url}/models/{model_name}:generateContent?key={self.api_key}"
                try:
                    res = await client.post(endpoint, json=body)
                    if res.status_code == 200:
                        data = res.json()
                        text = data["candidates"][0]["content"]["parts"][0]["text"]
                        return {
                            "timestamp": now,
                            "incident_count": incident_count,
                            "markdown_report": text,
                            "model_used": model_name,
                        }
                except Exception:  # noqa: BLE001
                    pass

        # Fallback local report
        fallback_md = (
            f"## Executive Summary\n\n"
            f"Logged {incident_count} sensor lifecycle events and recoveries. "
            f"SenseFusion maintained continuous state estimation and automated reconstruction throughout all transient outages.\n\n"
            f"## Sensor Integrity & Outage Analysis\n\n"
            f"- Total state transition events recorded: {len(events)}\n"
            f"- Validated sensor recoveries: {len(recoveries)}\n\n"
            f"## Recommended Operational Actions\n\n"
            f"1. Check physical wiring and connectors on sensors with repeated transitions.\n"
            f"2. Inspect camera lens and clean optical housing if degradation persists.\n"
            f"3. Calibrate microphone and vibration transducers during next scheduled maintenance window."
        )
        return {
            "timestamp": now,
            "incident_count": incident_count,
            "markdown_report": fallback_md,
            "model_used": "deterministic-fallback",
        }

    def _fallback_diagnosis(self, telemetry: Dict[str, Any], ts: float, reason: Optional[str] = None) -> Dict[str, Any]:
        """Deterministic rule-based diagnosis when external API is unreachable or unconfigured."""
        sensors = telemetry.get("sensors", {})
        usable = telemetry.get("usable", [])
        state = telemetry.get("predicted_state", "unknown")
        unc = telemetry.get("uncertainty", 0.0)

        missing = [k for k, v in sensors.items() if v.get("status") == "MISSING"]
        degraded = [k for k, v in sensors.items() if v.get("status") == "DEGRADED"]
        frozen = [k for k, v in sensors.items() if v.get("status") == "FROZEN"]

        if missing or len(usable) < 2:
            severity = "critical" if len(usable) <= 1 else "warning"
            root_cause = f"Sensor dropout: {', '.join(missing or ['multiple sensors'])}"
            diag = (
                f"SenseFusion detected physical or connectivity loss on {', '.join(missing)}. "
                f"The pipeline seamlessly transitioned to subset estimation from {', '.join(usable)} "
                f"while reconstructing missing modalities with quantified uncertainty."
            )
            recs = [
                f"Inspect cable harness and power supply to {', '.join(missing)}.",
                "Review recovery check table upon sensor reconnect to confirm transducer calibration.",
                "Ensure machine operating parameters remain within safe thresholds during degraded monitoring.",
            ]
        elif degraded:
            severity = "warning"
            root_cause = f"Signal degradation on {', '.join(degraded)}"
            diag = (
                f"Sensor quality dropped below acceptable threshold on {', '.join(degraded)}. "
                f"SenseFusion excluded degraded input to prevent corrupting state prediction."
            )
            recs = [
                f"Clean optical lens or inspect acoustic path for {', '.join(degraded)}.",
                "Verify sensor mounting torque and isolation dampening.",
            ]
        elif frozen:
            severity = "warning"
            root_cause = f"Telemetry frozen on {', '.join(frozen)}"
            diag = (
                f"Zero variance detected over consecutive sample ticks on {', '.join(frozen)}. "
                f"Indicates DAQ buffer stall, hung ADC, or disconnected transducer."
            )
            recs = [
                f"Power cycle the data acquisition module for {', '.join(frozen)}.",
                "Check ADC driver logs for buffer overflow.",
            ]
        elif state == "abnormal":
            severity = "critical"
            root_cause = "Mechanical anomaly detected across multimodal transducers"
            diag = (
                "Synchronous elevated activity observed across all operational sensors. "
                "Classified as abnormal machine state with high ensemble consensus."
            )
            recs = [
                "Initiate precautionary deceleration or inspection cycle.",
                "Check bearing vibration spectrum and listen for acoustic harmonic dissonance.",
            ]
        else:
            severity = "nominal"
            root_cause = "All modalities nominal"
            diag = (
                f"All 3 sensor modalities operational with low uncertainty ({round(unc, 3)}). "
                f"Machine state '{state}' operating within normal tolerances."
            )
            recs = [
                "Continue standard continuous monitoring.",
                "Periodically test fault injection overrides to verify failover integrity.",
            ]

        unc_analysis = (
            f"Uncertainty is evaluated at {round(unc, 3)}. "
            + (
                "Uncertainty increased due to modality loss, reflecting higher reliance on feature reconstruction."
                if len(usable) < 3
                else "Uncertainty is minimal due to tripartite multimodal corroboration."
            )
        )

        return {
            "timestamp": ts,
            "status": "fallback",
            "severity": severity,
            "root_cause": root_cause,
            "diagnosis": diag,
            "uncertainty_analysis": unc_analysis,
            "recommendations": recs,
            "model_used": "rule-based-fallback",
        }
