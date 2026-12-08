# SenseFusion

Multimodal monitoring that **keeps estimating what is happening when a sensor fails**, says how
sure it is, and never presents an estimate as an observation.

Demo scenario: industrial machine monitoring with a camera, a microphone and a vibration sensor.

## What it does

| Capability | Where |
|---|---|
| Detects missing, frozen and degraded sensors from the data itself | `backend/health.py` |
| Reliability per sensor, `R = availability x quality x freshness` | `backend/health.py` |
| Classifier trained for every subset of working sensors | `backend/training.py` |
| Reconstructs a missing sensor's feature from the others | `backend/engine.py` |
| Uncertainty from a 5-model ensemble plus held-out accuracy for that sensor set | `backend/pipeline.py` |
| Observed vs inferred labelling on every value (provenance) | `backend/pipeline.py`, dashboard |
| Recovery check: real reading vs earlier estimate, logged to SQLite | `backend/pipeline.py`, `backend/db.py` |
| Fault injection (degrade / freeze / disconnect) that the monitor must detect | `backend/sensors.py` |
| Evaluation: accuracy, MAE, RMSE, calibration, latency vs naive baselines | `backend/evaluate.py` |

## Setup

Requires Python 3.10+ and Node 18+.

```bash
# backend
cd backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python training.py                # optional: pre-train (otherwise happens on first start, ~10-30 s)
uvicorn main:app --port 8000

# frontend (second terminal)
cd frontend
npm install
npm run dev                       # open http://localhost:5173
```

Or after setup: `./start.sh` (macOS/Linux) or `start.bat` (Windows).

### Production & Containerized Deployment

SenseFusion supports a single-service fullstack deployment where FastAPI serves both the REST/WebSocket API and the compiled React dashboard:

**Option 1: Docker (Single container)**
```bash
docker compose up --build
# Open http://localhost:8000
```

**Option 2: Unified Local Server**
```bash
# Build frontend
cd frontend && npm run build && cd ..

# Run unified server
cd backend && uvicorn main:app --host 0.0.0.0 --port 8000
# Windows shortcut: run_production.bat
```


## Demo script (about 3 minutes)

1. All sensors Normal: three green cards, low uncertainty.
2. Camera, **Disconnect**: the camera line gaps, an *Inferred* camera value appears (hatched amber),
   the headline says it is estimated from audio and vibration.
3. Audio, **Degrade**: reliability drops and audio is left out until it recovers.
4. Audio, **Freeze**: detected after about 5 ticks because the value stops changing.
5. Disconnect a second sensor: only one sensor left, uncertainty clearly higher, warning shown.
6. Disconnect all three: "Not enough sensor data". No prediction is forced.
7. Camera, **Normal**: the Recovery check table shows estimated vs actual.

## Evaluate it

```bash
cd backend
python tests/test_core.py         # 4 behavioural tests
python evaluate.py                # writes evaluation_report.json (also served at /api/metrics)
```

Sample output on synthetic data (your numbers will vary slightly):

| Sensors available | SenseFusion | Naive (missing = 0) | Mean fill |
|---|---|---|---|
| all three | 0.94 | 0.94 | 0.94 |
| camera + vibration | 0.91 | 0.64 | 0.82 |
| audio only | 0.78 | 0.33 | 0.65 |

## Real webcam and microphone

```bash
pip install opencv-python sounddevice
export SENSEFUSION_REAL=1          # Windows: set SENSEFUSION_REAL=1
```

The models are trained on synthetic scales, so **retrain on your own data** or the predictions will
not make sense:

```bash
cd backend
python collect_data.py --label idle     --seconds 180
python collect_data.py --label active   --seconds 180   # move around, normal noise
python collect_data.py --label abnormal --seconds 180   # clap, shake the desk, be loud
python training.py --data ../dataset/real_data.csv
python evaluate.py --data some_other_recording.csv      # evaluate on data NOT used for training
```

If features sit near 0 or saturate at 1, tune `SENSEFUSION_CAMERA_GAIN` and `SENSEFUSION_AUDIO_GAIN`
(see `config.py`), then re-record. In real mode, unplugging the camera or covering the lens is
detected automatically (MISSING / DEGRADED). The dashboard buttons still work as overrides.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/sensors` | Current status of each sensor |
| GET | `/api/health` | Server status, mode, model origin |
| GET | `/api/prediction` | Latest full prediction message |
| GET | `/api/history?limit=` | Stored readings and predictions |
| GET | `/api/events`, `/api/recoveries` | Sensor events and recovery records |
| GET | `/api/metrics` | Latest `evaluate.py` report |
| POST | `/api/failure/{sensor}?mode=missing\|frozen\|degraded` | Inject a fault |
| POST | `/api/recovery/{sensor}` | Remove the fault |
| POST | `/api/scenario/{idle\|active\|abnormal}` | Change the simulated machine state |
| POST | `/api/reset` | Restore all sensors |
| WS | `/ws/live` | One JSON message per second |

## Limitations to state honestly

- **Synthetic data.** The default model is trained on generated data with hand-picked class centers.
  Its accuracy says the code works, not that it works in a factory.
- **Reconstruction estimates a feature**, such as how active the camera scene is. It cannot recover what
  the camera would have seen.
- **Vibration is simulated** in both modes and is labelled "Simulated" on the dashboard. Swap in a real
  accelerometer (for example an MPU6050) by implementing a `read()` in `backend/sensors.py`.
- **Uncertainty is a heuristic**: `max(1 - p, 1 - held-out accuracy for this sensor set) + ensemble spread`.
  `evaluate.py` reports calibration error, but it is not a guaranteed probability. Conformal prediction
  would be the next step.
- Recovery compares against the last estimate before the sensor returned. It records the error but does
  not retrain automatically. Retrain periodically on verified data instead.
- The dashboard's scenario buttons choose the *simulated* machine state. They are demo controls, not
  ground truth in real mode.

## Project layout

```
SenseFusion/
  backend/
    main.py          FastAPI app and WebSocket
    pipeline.py      one tick: sensors -> health -> inference -> recovery -> DB
    sensors.py       simulated source, real webcam/mic source, fault injector
    health.py        status + reliability
    engine.py        classification, reconstruction, uncertainty
    training.py      trains ensembles for every sensor subset
    evaluate.py      metrics and baselines
    collect_data.py  record real data
    db.py, schema.sql
    tests/test_core.py
  frontend/          Vite + React dashboard (Recharts)
  dataset/
```
