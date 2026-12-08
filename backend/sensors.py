"""Sensor sources and fault injection.

Supports:
- Simulated procedural machine monitoring with animated visual frames and synthesized audio/vibration
- Real hardware webcam (OpenCV) and microphone (SoundDevice) with live frame encoding and audio buffers
- Fault injection (degraded, frozen, missing) with visual and signal degradation effects
- Manual sensor overrides (sliders, tap pulses) from the frontend
"""
import io
import math
import threading
import time
import wave
from collections import deque
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import cv2
import numpy as np

from config import (AUDIO_GAIN, CAMERA_GAIN, MODS, SYNTH_CENTERS, SYNTH_SIGMA)


@dataclass
class Reading:
    value: Optional[float]
    quality: float
    ts: float


def synth_features(state: str, rng=np.random) -> np.ndarray:
    return np.clip(rng.normal(SYNTH_CENTERS[state], SYNTH_SIGMA), 0, 1)


class SimulatedSource:
    """Procedurally simulated industrial machinery with visual camera frames and audio."""
    name = "simulated"
    simulated_modalities = set(MODS)

    def __init__(self, get_state: Callable[[], str]):
        self.get_state = get_state
        self.step = 0
        self.last_value = {m: 0.5 for m in MODS}
        self.last_ts = time.time()

    def read(self) -> Dict[str, Reading]:
        self.step += 1
        st = self.get_state()
        f = synth_features(st)
        now = time.time()
        self.last_ts = now
        readings = {}
        for i, m in enumerate(MODS):
            val = float(f[i])
            self.last_value[m] = val
            qual = float(np.clip(np.random.normal(0.96, 0.02), 0.7, 1.0))
            readings[m] = Reading(val, qual, now)
        return readings

    def get_frame_jpeg(self) -> bytes:
        """Render an animated industrial machine simulator camera frame."""
        h, w = 240, 320
        img = np.full((h, w, 3), (25, 22, 20), dtype=np.uint8)
        st = self.get_state()

        # Grid lines
        for y in range(0, h, 30):
            cv2.line(img, (0, y), (w, y), (35, 30, 28), 1)
        for x in range(0, w, 40):
            cv2.line(img, (x, 0), (x, h), (35, 30, 28), 1)

        # Rotating spindle / motor animation
        cx, cy = 160, 110
        speed = 0.05 if st == "idle" else (0.25 if st == "active" else 0.65)
        angle = (time.time() * speed * 2 * math.pi) % (2 * math.pi)
        r = 45

        # Motor casing
        cv2.circle(img, (cx, cy), r + 8, (50, 45, 42), -1)
        cv2.circle(img, (cx, cy), r, (75, 70, 65), 2)
        cv2.circle(img, (cx, cy), r - 15, (45, 40, 38), 1)

        # Spindle arm
        px = int(cx + (r - 4) * math.cos(angle))
        py = int(cy + (r - 4) * math.sin(angle))
        col = (0, 200, 255) if st == "abnormal" else ((0, 220, 120) if st == "active" else (180, 180, 180))
        cv2.line(img, (cx, cy), (px, py), col, 3)
        cv2.circle(img, (cx, cy), 6, (220, 220, 220), -1)

        # Text HUD overlay
        cv2.putText(img, "OPTICAL FEED (SIMULATED)", (12, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 215, 255), 1)
        cv2.putText(img, f"SCENARIO: {st.upper()}", (12, h - 35), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col, 1)
        cv2.putText(img, f"ACTIVITY: {self.last_value.get('camera', 0.5):.2f}", (12, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (180, 190, 195), 1)
        cv2.putText(img, time.strftime("%H:%M:%S"), (w - 75, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (120, 140, 150), 1)

        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return buf.tobytes() if ok else b""

    def get_audio_waveform(self) -> List[float]:
        t = np.linspace(0, 1, 32)
        st = self.get_state()
        freq = 3.0 if st == "idle" else (8.0 if st == "active" else 18.0)
        amp = self.last_value.get("audio", 0.4)
        wave = amp * np.sin(2 * np.pi * freq * t) + np.random.normal(0, 0.05 * amp, 32)
        return [float(x) for x in np.clip(wave, -1.0, 1.0)]

    def get_vibration_waveform(self) -> List[float]:
        t = np.linspace(0, 1, 32)
        amp = self.last_value.get("vibration", 0.5)
        wave = amp * np.sin(2 * np.pi * 12.0 * t) + np.random.normal(0, 0.08 * amp, 32)
        return [float(x) for x in np.clip(wave, -1.0, 1.0)]

    def get_audio_wav(self, duration: float = 1.2) -> bytes:
        """Synthesize a short WAV audio clip representing machine operating acoustics."""
        buf = io.BytesIO()
        st = self.get_state()
        framerate = 16000
        n_samples = int(framerate * duration)
        t = np.linspace(0, duration, n_samples)
        if st == "idle":
            # Low 60 Hz electrical and bearing rumble
            sig = (0.25 * np.sin(2 * np.pi * 60 * t) + 0.1 * np.sin(2 * np.pi * 120 * t) + np.random.normal(0, 0.05, n_samples))
        elif st == "active":
            # Operating motor with harmonics and air flow
            sig = (0.45 * np.sin(2 * np.pi * 180 * t) + 0.3 * np.sin(2 * np.pi * 360 * t) + np.random.normal(0, 0.12, n_samples))
        else:
            # Abnormal grinding friction, high dissonance, and rattling
            sig = (0.6 * np.sin(2 * np.pi * 550 * t) + 0.4 * np.sin(2 * np.pi * 820 * t) + 0.3 * np.sign(np.sin(2 * np.pi * 120 * t)) + np.random.normal(0, 0.25, n_samples))
        sig = np.clip(sig, -1.0, 1.0) * 32767
        raw = sig.astype(np.int16).tobytes()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(framerate)
            wf.writeframes(raw)
        return buf.getvalue()

    def close(self):
        pass


class RealSource:
    """Real webcam (OpenCV) + real microphone (sounddevice). Vibration is transducer-controlled."""
    name = "real"
    simulated_modalities = {"vibration"}

    def __init__(self, get_state: Callable[[], str]):
        self.get_state = get_state
        self.cam = None
        self.prev = None
        self.stream = None
        self._lock = threading.Lock()
        self._sq, self._n, self._clip = 0.0, 0, 0
        self.last_frame = None
        self.last_audio_samples: List[float] = [0.0] * 32
        self.audio_ring_buffer = deque(maxlen=16000 * 2)
        self.last_vib = 0.5

        self._init_camera()
        self._init_audio()
        if self.cam is None and self.stream is None:
            raise RuntimeError("Neither webcam nor microphone could be opened")

    def _init_camera(self):
        try:
            cam = cv2.VideoCapture(0)
            if cam.isOpened():
                cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                self.cam = cam
                # Read initial test frame
                ok, frame = cam.read()
                if ok:
                    self.last_frame = frame
            else:
                self.cam = None
        except Exception as e:  # noqa: BLE001
            print(f"[sensors] camera init failed: {e}")
            self.cam = None

    def _init_audio(self):
        try:
            import sounddevice as sd
            self.stream = sd.InputStream(
                samplerate=16000,
                channels=1,
                blocksize=1600,
                callback=self._audio_cb,
            )
            self.stream.start()
        except Exception as e:  # noqa: BLE001
            print(f"[sensors] microphone init failed: {e}")
            self.stream = None

    def _audio_cb(self, indata, frames, time_info, status):
        x = indata[:, 0]
        with self._lock:
            self._sq += float(np.sum(x ** 2))
            self._n += len(x)
            self._clip += int(np.sum(np.abs(x) >= 0.99))
            self.audio_ring_buffer.extend(x)
            if len(x) >= 32:
                step = len(x) // 32
                self.last_audio_samples = [float(val) for val in x[::step][:32]]

    def _read_camera(self, now) -> Reading:
        if self.cam is None:
            return Reading(None, 0.0, now)
        ok, frame = self.cam.read()
        if not ok or frame is None:
            return Reading(None, 0.0, now)

        self.last_frame = frame
        gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (21, 21), 0)
        brightness = float(gray.mean())
        quality = min(1.0, brightness / 40.0)

        if self.prev is None or self.prev.shape != gray.shape:
            self.prev = gray
            return Reading(0.0, quality, now)

        diff = cv2.absdiff(self.prev, gray)
        activity = float(np.mean(diff) / 255.0 * CAMERA_GAIN)
        self.prev = gray
        return Reading(min(activity, 1.0), quality, now)

    def _read_audio(self, now) -> Reading:
        with self._lock:
            n, sq, clip = self._n, self._sq, self._clip
            self._sq, self._n, self._clip = 0.0, 0, 0
        if n == 0:
            return Reading(None, 0.0, now)
        rms = float(np.sqrt(sq / n))
        quality = 1.0 - min(1.0, (clip / n) * 20)
        return Reading(min(rms * AUDIO_GAIN, 1.0), quality, now)

    def read(self) -> Dict[str, Reading]:
        now = time.time()
        vib = float(synth_features(self.get_state())[2])
        self.last_vib = vib
        return {
            "camera": self._read_camera(now),
            "audio": self._read_audio(now),
            "vibration": Reading(vib, float(np.clip(np.random.normal(0.95, 0.03), 0, 1)), now),
        }

    def get_frame_jpeg(self) -> bytes:
        if self.last_frame is not None:
            # Add overlay
            frame = self.last_frame.copy()
            h, w = frame.shape[:2]
            cv2.putText(frame, "LIVE WEBCAM", (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, time.strftime("%H:%M:%S"), (w - 110, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                return buf.tobytes()

        # Fallback offline image
        blank = np.zeros((240, 320, 3), dtype=np.uint8)
        cv2.putText(blank, "WEBCAM OFFLINE", (60, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        ok, buf = cv2.imencode(".jpg", blank)
        return buf.tobytes() if ok else b""

    def get_audio_waveform(self) -> List[float]:
        return list(self.last_audio_samples)

    def get_audio_wav(self) -> bytes:
        with self._lock:
            samples = list(self.audio_ring_buffer)
        if not samples:
            samples = [0.0] * 16000
        sig = np.clip(np.array(samples, dtype=np.float32), -1.0, 1.0) * 32767
        raw = sig.astype(np.int16).tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(raw)
        return buf.getvalue()

    def get_vibration_waveform(self) -> List[float]:
        t = np.linspace(0, 1, 32)
        wave = self.last_vib * np.sin(2 * np.pi * 14.0 * t) + np.random.normal(0, 0.05, 32)
        return [float(x) for x in np.clip(wave, -1.0, 1.0)]

    def close(self):
        if self.cam is not None:
            try:
                self.cam.release()
            except Exception:
                pass
            self.cam = None
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None


class FaultInjector:
    """Injects sensor faults (missing, frozen, degraded) or user overrides."""
    MODES = ("normal", "degraded", "frozen", "missing")

    def __init__(self, source):
        self.source = source
        self.faults = {m: "normal" for m in MODS}
        self.overrides: Dict[str, Optional[float]] = {}
        self._held: Dict[str, float] = {}
        self._held_frame: Optional[bytes] = None
        self._lock = threading.Lock()

    @property
    def simulated_modalities(self):
        return self.source.simulated_modalities

    def set(self, modality: str, mode: str):
        if modality not in self.faults or mode not in self.MODES:
            raise ValueError("bad sensor or mode")
        with self._lock:
            self.faults[modality] = mode
            self._held.pop(modality, None)
            if mode == "frozen" and hasattr(self.source, "get_frame_jpeg"):
                self._held_frame = self.source.get_frame_jpeg()

    def set_override(self, modality: str, value: Optional[float]):
        """Allows direct user control over a sensor (e.g. vibration slider or tap)."""
        with self._lock:
            if value is None:
                self.overrides.pop(modality, None)
            else:
                self.overrides[modality] = max(0.0, min(1.0, float(value)))

    def reset(self):
        with self._lock:
            for m in MODS:
                self.faults[m] = "normal"
            self.overrides.clear()
            self._held.clear()
            self._held_frame = None

    def read(self) -> Dict[str, Reading]:
        raw = self.source.read()
        out = {}
        with self._lock:
            for m, r in raw.items():
                # Apply user manual override if set
                if m in self.overrides and self.overrides[m] is not None:
                    r = Reading(self.overrides[m], 0.98, time.time())

                mode = self.faults[m]
                if mode == "missing":
                    out[m] = Reading(None, 0.0, r.ts - 60)
                elif mode == "frozen" and r.value is not None:
                    held = self._held.setdefault(m, r.value)
                    out[m] = Reading(held, r.quality, r.ts)
                elif mode == "degraded" and r.value is not None:
                    noisy = float(np.clip(r.value + np.random.normal(0, 0.25), 0, 1))
                    out[m] = Reading(noisy, 0.35, r.ts)
                else:
                    out[m] = r
        return out

    def get_frame_jpeg(self) -> bytes:
        """Returns visual frame with any active camera fault visually applied."""
        mode = self.faults.get("camera", "normal")
        if mode == "missing":
            # Disconnected blue screen / static
            img = np.full((240, 320, 3), (120, 30, 20), dtype=np.uint8)
            cv2.putText(img, "NO SIGNAL", (100, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
            cv2.putText(img, "CAMERA DISCONNECTED", (65, 145), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
            ok, buf = cv2.imencode(".jpg", img)
            return buf.tobytes() if ok else b""

        if mode == "frozen" and self._held_frame is not None:
            return self._held_frame

        raw_jpeg = self.source.get_frame_jpeg() if hasattr(self.source, "get_frame_jpeg") else b""
        if mode == "degraded" and raw_jpeg:
            # Blur and dim frame to visually demonstrate degraded optical quality
            nparr = np.frombuffer(raw_jpeg, np.uint8)
            img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
            if img is not None:
                img = cv2.GaussianBlur(img, (25, 25), 0)
                img = (img * 0.45).astype(np.uint8)
                cv2.putText(img, "OPTICAL DEGRADATION", (40, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 140, 255), 2)
                ok, buf = cv2.imencode(".jpg", img)
                if ok:
                    return buf.tobytes()

        return raw_jpeg

    def get_audio_waveform(self) -> List[float]:
        mode = self.faults.get("audio", "normal")
        if mode == "missing":
            return [0.0] * 32
        if mode == "frozen":
            return [0.25] * 32
        wave = self.source.get_audio_waveform() if hasattr(self.source, "get_audio_waveform") else [0.0] * 32
        if mode == "degraded":
            return [float(np.clip(x + np.random.normal(0, 0.4), -1.0, 1.0)) for x in wave]
        return wave

    def get_audio_wav(self) -> bytes:
        mode = self.faults.get("audio", "normal")
        if mode == "missing":
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(b"\x00" * 32000)
            return buf.getvalue()
        if mode == "frozen":
            t = np.linspace(0, 1.0, 16000)
            sig = (0.5 * np.sign(np.sin(2 * np.pi * 440 * t)) * 32767).astype(np.int16).tobytes()
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(sig)
            return buf.getvalue()
        if hasattr(self.source, "get_audio_wav"):
            return self.source.get_audio_wav()
        return b""

    def get_vibration_waveform(self) -> List[float]:
        mode = self.faults.get("vibration", "normal")
        if mode == "missing":
            return [0.0] * 32
        if mode == "frozen":
            return [0.35] * 32
        wave = self.source.get_vibration_waveform() if hasattr(self.source, "get_vibration_waveform") else [0.0] * 32
        if mode == "degraded":
            return [float(np.clip(x + np.random.normal(0, 0.5), -1.0, 1.0)) for x in wave]
        return wave

    def close(self):
        self.source.close()
