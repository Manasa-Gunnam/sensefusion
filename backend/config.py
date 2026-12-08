"""Central configuration for SenseFusion. Override with environment variables."""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE = Path(__file__).parent
# Load .env if present
load_dotenv(BASE / ".env")

MODS = ["camera", "audio", "vibration"]          # feature column order everywhere
STATES = ["idle", "active", "abnormal"]

# Synthetic data generator (used when no real dataset is supplied)
SYNTH_CENTERS = {
    "idle":     [0.15, 0.10, 0.20],
    "active":   [0.70, 0.60, 0.60],
    "abnormal": [0.60, 0.85, 0.95],
}
SYNTH_SIGMA = 0.16

# Runtime
TICK_SECONDS = float(os.getenv("SENSEFUSION_TICK", "1.0"))
USE_REAL = os.getenv("SENSEFUSION_REAL", "0") == "1"   # real webcam + mic
MAX_DELAY = 3.0            # seconds before a reading counts as stale -> MISSING
FROZEN_TICKS = 5           # identical consecutive values -> FROZEN
QUALITY_DEGRADED = 0.6     # quality below this -> DEGRADED

# Models
ENSEMBLE = 5               # models per ensemble (uncertainty = spread across them)
TREES = 40
MODEL_PATH = BASE / "models" / "model.joblib"
DB_PATH = BASE / "sensefusion.db"
REPORT_PATH = BASE / "evaluation_report.json"
DATASET_DIR = BASE.parent / "dataset"

# Real-sensor feature scaling (tune for your webcam/mic, then re-collect data)
AUDIO_GAIN = float(os.getenv("SENSEFUSION_AUDIO_GAIN", "8.0"))     # rms * gain -> 0..1
CAMERA_GAIN = float(os.getenv("SENSEFUSION_CAMERA_GAIN", "25.0"))  # frame diff -> 0..1

# Gemini AI Integration (set GEMINI_API_KEY in backend/.env or environment)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()
GEMINI_BASE_URL = os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta").strip()
