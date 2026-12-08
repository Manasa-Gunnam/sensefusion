import { useEffect, useRef, useState } from "react";
import { post } from "../live.js";

export default function LiveSensorStudio({ d }) {
  const [activeTab, setActiveTab] = useState("all"); // 'all', 'camera', 'audio', 'vibration'
  const [browserCamActive, setBrowserCamActive] = useState(false);
  const [browserMicActive, setBrowserMicActive] = useState(false);
  const [vibSlider, setVibSlider] = useState(0.5);
  const [streamKey, setStreamKey] = useState(Date.now());
  const [modeLoading, setModeLoading] = useState(false);

  // Situation AI states
  const [camSituation, setCamSituation] = useState(d?.camera_situation || null);
  const [audioSituation, setAudioSituation] = useState(d?.audio_situation || null);
  const [camInspecting, setCamInspecting] = useState(false);
  const [audioInspecting, setAudioInspecting] = useState(false);
  const [autoInspect, setAutoInspect] = useState(true);

  const videoRef = useRef(null);
  const prevGrayRef = useRef(null);
  const audioCanvasRef = useRef(null);
  const vibCanvasRef = useRef(null);
  const audioContextRef = useRef(null);
  const analyserRef = useRef(null);
  const micStreamRef = useRef(null);
  const micProcessorRef = useRef(null);
  const micRingRef = useRef([]);
  const micSampleRateRef = useRef(16000);
  const mediaStreamRef = useRef(null);
  const animFrameRef = useRef(null);

  const currentMode = d?.mode || "simulated";
  const camSensor = d?.sensors?.camera || {};
  const audioSensor = d?.sensors?.audio || {};
  const vibSensor = d?.sensors?.vibration || {};

  // Sync situation from incoming WebSocket tick if available
  useEffect(() => {
    if (d?.camera_situation && !camSituation) {
      setCamSituation(d.camera_situation);
    }
    if (d?.audio_situation && !audioSituation) {
      setAudioSituation(d.audio_situation);
    }
  }, [d?.camera_situation, d?.audio_situation]);

  // Switch pipeline mode (real hardware vs simulation)
  const switchPipelineMode = async (mode) => {
    setModeLoading(true);
    try {
      await fetch(`/api/sensors/mode/${mode}`, { method: "POST" });
      setStreamKey(Date.now());
      // Trigger instant re-inspection
      setTimeout(() => {
        inspectCameraScene();
        inspectAudioScene();
      }, 1000);
    } catch (e) {
      console.error(e);
    } finally {
      setModeLoading(false);
    }
  };

  // Encode Float32 PCM buffer into 16kHz mono 16-bit WAV base64 data URL
  const encodeMicWavBase64 = () => {
    const chunks = micRingRef.current;
    if (!chunks || chunks.length === 0) return null;
    const totalLen = chunks.reduce((acc, c) => acc + c.length, 0);
    if (totalLen === 0) return null;
    const merged = new Float32Array(totalLen);
    let offset = 0;
    for (const c of chunks) {
      merged.set(c, offset);
      offset += c.length;
    }
    const srcRate = micSampleRateRef.current || 16000;
    const dstRate = 16000;
    const ratio = srcRate / dstRate;
    const outLen = Math.max(1, Math.floor(merged.length / ratio));
    const buffer = new ArrayBuffer(44 + outLen * 2);
    const view = new DataView(buffer);
    const writeStr = (pos, s) => {
      for (let i = 0; i < s.length; i++) view.setUint8(pos + i, s.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + outLen * 2, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, dstRate, true);
    view.setUint32(28, dstRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, outLen * 2, true);
    let sq = 0;
    for (let i = 0; i < outLen; i++) {
      const sample = Math.max(-1, Math.min(1, merged[Math.min(merged.length - 1, Math.floor(i * ratio))]));
      sq += sample * sample;
      view.setInt16(44 + i * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
    }
    const rms = Math.sqrt(sq / outLen);
    const bytes = new Uint8Array(buffer);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return { audio_b64: "data:audio/wav;base64," + btoa(bin), activity: Math.min(1, rms * 8.0) };
  };

  // Inspect what is happening in the camera view using Gemini
  const inspectCameraScene = async () => {
    if (camInspecting) return;
    setCamInspecting(true);
    try {
      let bodyPayload = null;

      if (browserCamActive && videoRef.current && videoRef.current.readyState >= 2) {
        const c = document.createElement("canvas");
        c.width = 320;
        c.height = 240;
        const ctx = c.getContext("2d");
        ctx.drawImage(videoRef.current, 0, 0, 320, 240);
        const frameData = ctx.getImageData(0, 0, 320, 240).data;
        const gray = new Uint8Array(320 * 240);
        for (let i = 0, p = 0; i < frameData.length; i += 4, p++) {
          gray[p] = (frameData[i] * 77 + frameData[i + 1] * 150 + frameData[i + 2] * 29) >> 8;
        }
        let activity = null;
        if (prevGrayRef.current && prevGrayRef.current.length === gray.length) {
          let diffSum = 0;
          for (let p = 0; p < gray.length; p++) {
            diffSum += Math.abs(gray[p] - prevGrayRef.current[p]);
          }
          activity = Math.min(1, (diffSum / gray.length / 255) * 15.0);
        }
        prevGrayRef.current = gray;
        const dataUrl = c.toDataURL("image/jpeg", 0.75);
        bodyPayload = { image_b64: dataUrl, activity };
      }

      const res = await fetch("/api/ai/inspect-camera", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(bodyPayload || {}),
      });
      if (res.ok) {
        const data = await res.json();
        setCamSituation(data);
      }
    } catch (err) {
      console.error("Camera inspection error:", err);
    } finally {
      setCamInspecting(false);
    }
  };

  // Detect and classify situation based on sounds received using Gemini
  const inspectAudioScene = async () => {
    if (audioInspecting) return;
    setAudioInspecting(true);
    try {
      let bodyPayload = null;
      if (browserMicActive) {
        bodyPayload = encodeMicWavBase64();
      }
      const res = await fetch("/api/ai/inspect-audio", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(bodyPayload || {}),
      });
      if (res.ok) {
        const data = await res.json();
        setAudioSituation(data);
      }
    } catch (err) {
      console.error("Audio inspection error:", err);
    } finally {
      setAudioInspecting(false);
    }
  };

  // Periodic auto-inspection every 8 seconds when enabled
  useEffect(() => {
    if (!autoInspect) return;
    const interval = setInterval(() => {
      inspectCameraScene();
      inspectAudioScene();
    }, 8000);
    return () => clearInterval(interval);
  }, [autoInspect, browserCamActive, browserMicActive]);

  // Initial trigger
  useEffect(() => {
    const timer = setTimeout(() => {
      inspectCameraScene();
      inspectAudioScene();
    }, 1500);
    return () => clearTimeout(timer);
  }, []);

  // Toggle browser webcam
  const toggleBrowserCam = async () => {
    if (browserCamActive) {
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getVideoTracks().forEach((t) => t.stop());
      }
      prevGrayRef.current = null;
      setBrowserCamActive(false);
      fetch("/api/sensors/override/camera", { method: "POST" }).catch(() => {});
    } else {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { width: 480, height: 360 },
        });
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
        }
        mediaStreamRef.current = stream;
        setBrowserCamActive(true);
        setTimeout(inspectCameraScene, 800);
      } catch (err) {
        alert("Webcam access error: " + err.message);
      }
    }
  };

  // Toggle browser microphone with Web Audio API oscilloscope + WAV ring buffer
  const toggleBrowserMic = async () => {
    if (browserMicActive) {
      if (micProcessorRef.current) {
        micProcessorRef.current.disconnect();
        micProcessorRef.current = null;
      }
      if (micStreamRef.current) {
        micStreamRef.current.getAudioTracks().forEach((t) => t.stop());
        micStreamRef.current = null;
      }
      if (audioContextRef.current) {
        audioContextRef.current.close();
      }
      micRingRef.current = [];
      setBrowserMicActive(false);
      fetch("/api/sensors/override/audio", { method: "POST" }).catch(() => {});
    } else {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        micSampleRateRef.current = audioCtx.sampleRate || 16000;
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 64;
        const source = audioCtx.createMediaStreamSource(stream);
        source.connect(analyser);

        const processor = audioCtx.createScriptProcessor(4096, 1, 1);
        micRingRef.current = [];
        processor.onaudioprocess = (ev) => {
          const copy = new Float32Array(ev.inputBuffer.getChannelData(0));
          micRingRef.current.push(copy);
          const maxChunks = Math.ceil((micSampleRateRef.current * 1.5) / 4096);
          if (micRingRef.current.length > maxChunks) {
            micRingRef.current.shift();
          }
        };
        source.connect(processor);
        const muteGain = audioCtx.createGain();
        muteGain.gain.value = 0;
        processor.connect(muteGain);
        muteGain.connect(audioCtx.destination);

        audioContextRef.current = audioCtx;
        analyserRef.current = analyser;
        micStreamRef.current = stream;
        micProcessorRef.current = processor;
        setBrowserMicActive(true);
        setTimeout(inspectAudioScene, 1800);
      } catch (err) {
        alert("Microphone access error: " + err.message);
      }
    }
  };

  // Animate audio waveform canvas
  useEffect(() => {
    const canvas = audioCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");

    const render = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#1a2429";
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      // Grid line
      ctx.strokeStyle = "#2c3b42";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, canvas.height / 2);
      ctx.lineTo(canvas.width, canvas.height / 2);
      ctx.stroke();

      let samples = [];
      if (browserMicActive && analyserRef.current) {
        const buf = new Uint8Array(analyserRef.current.frequencyBinCount);
        analyserRef.current.getByteTimeDomainData(buf);
        samples = Array.from(buf).map((v) => (v - 128) / 128);
      } else if (d?.audio_waveform && d.audio_waveform.length > 0) {
        samples = d.audio_waveform;
      } else {
        const now = Date.now() / 150;
        samples = Array.from({ length: 32 }, (_, i) => Math.sin(now + i * 0.4) * (audioSensor.value || 0.15));
      }

      ctx.strokeStyle = audioSensor.status === "OK" ? "#00e676" : (audioSensor.status === "MISSING" ? "#ff5252" : "#ffab00");
      ctx.lineWidth = 2;
      ctx.beginPath();
      const sliceW = canvas.width / (samples.length - 1);
      samples.forEach((v, i) => {
        const x = i * sliceW;
        const y = (1 - (v + 1) / 2) * (canvas.height - 8) + 4;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();

      animFrameRef.current = requestAnimationFrame(render);
    };

    render();
    return () => {
      if (animFrameRef.current) cancelAnimationFrame(animFrameRef.current);
    };
  }, [browserMicActive, d?.audio_waveform, audioSensor.status, audioSensor.value]);

  // Animate vibration seismograph canvas
  useEffect(() => {
    const canvas = vibCanvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#1a2429";
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    ctx.strokeStyle = "#2c3b42";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, canvas.height / 2);
    ctx.lineTo(canvas.width, canvas.height / 2);
    ctx.stroke();

    const samples = d?.vibration_waveform && d.vibration_waveform.length > 0
      ? d.vibration_waveform
      : Array.from({ length: 32 }, (_, i) => Math.sin(i * 0.7) * (vibSensor.value || 0.3));

    ctx.strokeStyle = vibSensor.status === "OK" ? "#00bcd4" : (vibSensor.status === "MISSING" ? "#ff5252" : "#ffab00");
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    const sliceW = canvas.width / (samples.length - 1);
    samples.forEach((v, i) => {
      const x = i * sliceW;
      const y = (1 - (v + 1) / 2) * (canvas.height - 8) + 4;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }, [d?.vibration_waveform, vibSensor.status, vibSensor.value]);

  // Vibration slider override
  const handleVibChange = (val) => {
    setVibSlider(val);
    fetch(`/api/sensors/override/vibration?value=${val}`, { method: "POST" });
  };

  // Vibration tap / impact pulse
  const triggerImpactPulse = () => {
    setVibSlider(0.95);
    fetch("/api/sensors/override/vibration?value=0.95", { method: "POST" });
    setTimeout(() => {
      fetch("/api/sensors/override/vibration", { method: "POST" });
    }, 2800);
  };

  const clearVibOverride = () => {
    fetch("/api/sensors/override/vibration", { method: "POST" });
  };

  const vibVal = vibSensor.value || 0;
  const shakeClass = vibVal > 0.7 ? "shake-heavy" : (vibVal > 0.4 ? "shake-medium" : "shake-light");

  return (
    <section className="panel studio-panel">
      {/* HEADER & SOURCE MODE CONTROLS */}
      <div className="studio-top">
        <div>
          <h2>Multimodal Situation Studio & AI Vision/Acoustics</h2>
          <p className="small">
            Camera inspects the visual situation in real time &middot; Microphone detects operational state from sounds
          </p>
        </div>
        <div className="studio-mode-pill">
          <span className="mode-tag">Source:</span>
          <button
            className={`mode-btn ${currentMode === "real" ? "active" : ""}`}
            onClick={() => switchPipelineMode("real")}
            disabled={modeLoading}
          >
            Physical Hardware (Webcam+Mic)
          </button>
          <button
            className={`mode-btn ${currentMode === "simulated" ? "active" : ""}`}
            onClick={() => switchPipelineMode("simulated")}
            disabled={modeLoading}
          >
            Simulated
          </button>
          <label className="auto-inspect-toggle">
            <input
              type="checkbox"
              checked={autoInspect}
              onChange={(e) => setAutoInspect(e.target.checked)}
            />
            Auto AI Inspection
          </label>
        </div>
      </div>

      {/* MULTIMODAL SITUATION AWARENESS BANNER */}
      <div className="situation-banner">
        <div className="sit-pill">
          <span className="sit-label">👁️ Camera Situation:</span>
          <span className="sit-text">
            {camSituation?.visual_situation || "Inspecting visual scene..."}
          </span>
          {camSituation?.visual_state && (
            <span className={`sit-state-tag state-${camSituation.visual_state}`}>
              {camSituation.visual_state.toUpperCase()}
            </span>
          )}
        </div>
        <div className="sit-pill">
          <span className="sit-label">🔊 Acoustic Situation:</span>
          <span className="sit-text">
            {audioSituation?.sound_description || "Listening for acoustic events..."}
          </span>
          {audioSituation?.sound_category && (
            <span className="sound-cat-tag">
              {audioSituation.sound_category.replace("_", " ").toUpperCase()}
            </span>
          )}
        </div>
      </div>

      {/* SENSOR NAV TABS */}
      <div className="studio-nav">
        <button className={`tab-btn ${activeTab === "all" ? "active" : ""}`} onClick={() => setActiveTab("all")}>All 3 Sensors</button>
        <button className={`tab-btn ${activeTab === "camera" ? "active" : ""}`} onClick={() => setActiveTab("camera")}>Camera Viewfinder & AI Vision</button>
        <button className={`tab-btn ${activeTab === "audio" ? "active" : ""}`} onClick={() => setActiveTab("audio")}>Microphone & Acoustic Detection</button>
        <button className={`tab-btn ${activeTab === "vibration" ? "active" : ""}`} onClick={() => setActiveTab("vibration")}>Vibration Transducer</button>
      </div>

      <div className={`studio-grid ${activeTab}`}>
        {/* CAMERA CARD */}
        {(activeTab === "all" || activeTab === "camera") && (
          <article className={`sensor-card ${camSensor.status === "OK" ? "s-ok" : "s-fault"}`}>
            <div className="card-header">
              <div className="card-title">
                <span className="sensor-icon">📷</span>
                <h3>Camera (Optical Viewfinder & AI Scene Inspector)</h3>
              </div>
              <div className="card-status">
                <span className={`chip status-${camSensor.status}`}>{camSensor.status}</span>
                <span className="reading-val">{camSensor.value !== null ? camSensor.value.toFixed(2) : "--"}</span>
              </div>
            </div>

            {/* LIVE CAMERA VIEWFINDER */}
            <div className="viewfinder-container">
              {browserCamActive ? (
                <video ref={videoRef} autoPlay playsInline muted className="live-video" />
              ) : (
                <img
                  src={`/api/camera/stream?t=${streamKey}`}
                  alt="Live Camera Feed"
                  className="live-video"
                  onError={(e) => {
                    e.target.style.display = "none";
                  }}
                  onLoad={(e) => {
                    e.target.style.display = "block";
                  }}
                />
              )}
              <div className="hud-overlay">
                <span className="hud-badge">{browserCamActive ? "BROWSER WEBCAM" : (currentMode === "real" ? "HARDWARE WEBCAM" : "SYNTHETIC FEED")}</span>
                <span className="hud-activity">Motion: {camSensor.value !== null ? (camSensor.value * 100).toFixed(0) : "0"}%</span>
              </div>
            </div>

            {/* AI VISUAL INSPECTION INSIGHT BOX */}
            <div className="ai-insight-box">
              <div className="insight-header">
                <span className="insight-title">Gemini Vision Situation Inspection</span>
                <button
                  className="plain mini-btn"
                  onClick={inspectCameraScene}
                  disabled={camInspecting}
                >
                  {camInspecting ? "Inspecting Scene..." : "Inspect Scene Now"}
                </button>
              </div>
              <p className="insight-desc">
                {camSituation?.visual_situation || "Click Inspect Scene Now to analyze the situation in front of the camera."}
              </p>
              {camSituation?.detected_objects && camSituation.detected_objects.length > 0 && (
                <div className="tag-list">
                  {camSituation.detected_objects.map((tag, i) => (
                    <span key={i} className="mini-tag">{tag}</span>
                  ))}
                  {camSituation?.optical_status && (
                    <span className="mini-tag status-tag">Lens: {camSituation.optical_status}</span>
                  )}
                </div>
              )}
            </div>

            {/* CAMERA CONTROLS */}
            <div className="card-actions">
              <button
                className={`plain action-btn ${browserCamActive ? "btn-active" : ""}`}
                onClick={toggleBrowserCam}
              >
                {browserCamActive ? "Stop Local Webcam" : "Access Browser Webcam"}
              </button>
              <button
                className="plain action-btn"
                onClick={() => post(camSensor.fault === "degraded" ? "/api/recovery/camera" : "/api/failure/camera?mode=degraded")}
              >
                {camSensor.fault === "degraded" ? "Uncover Lens" : "Cover Lens (Degrade)"}
              </button>
              <button
                className="plain action-btn"
                onClick={() => post(camSensor.fault === "missing" ? "/api/recovery/camera" : "/api/failure/camera?mode=missing")}
              >
                {camSensor.fault === "missing" ? "Reconnect" : "Disconnect"}
              </button>
            </div>

            <div className="meter-bar">
              <span className="bar-label">Signal Quality:</span>
              <div className="bar-track">
                <div className="bar-fill" style={{ width: `${Math.round((camSensor.quality || 0) * 100)}%` }} />
              </div>
              <span className="bar-num">{Math.round((camSensor.quality || 0) * 100)}%</span>
            </div>
          </article>
        )}

        {/* MICROPHONE CARD */}
        {(activeTab === "all" || activeTab === "audio") && (
          <article className={`sensor-card ${audioSensor.status === "OK" ? "s-ok" : "s-fault"}`}>
            <div className="card-header">
              <div className="card-title">
                <span className="sensor-icon">🎙️</span>
                <h3>Microphone (Acoustic Detector & Sound Classifier)</h3>
              </div>
              <div className="card-status">
                <span className={`chip status-${audioSensor.status}`}>{audioSensor.status}</span>
                <span className="reading-val">{audioSensor.value !== null ? audioSensor.value.toFixed(2) : "--"}</span>
              </div>
            </div>

            {/* LIVE AUDIO OSCILLOSCOPE */}
            <div className="oscilloscope-container">
              <canvas ref={audioCanvasRef} width={340} height={160} className="scope-canvas" />
              <div className="scope-hud">
                <span>{browserMicActive ? "DIRECT BROWSER MIC" : (currentMode === "real" ? "REAL SOUNDDEVICE" : "SYNTHESIZED HARMONIC")}</span>
                <span>RMS Level: {audioSensor.value !== null ? (audioSensor.value * 100).toFixed(0) : "0"}%</span>
              </div>
            </div>

            {/* AI ACOUSTIC SITUATION DETECTION BOX */}
            <div className="ai-insight-box">
              <div className="insight-header">
                <span className="insight-title">Gemini Acoustic Situation Detection</span>
                <button
                  className="plain mini-btn"
                  onClick={inspectAudioScene}
                  disabled={audioInspecting}
                >
                  {audioInspecting ? "Detecting Sound..." : "Listen & Detect Situation"}
                </button>
              </div>
              <p className="insight-desc">
                {audioSituation?.sound_description || "Click Listen & Detect Situation to classify the acoustic situation."}
              </p>
              {audioSituation && (
                <div className="tag-list">
                  {audioSituation.sound_category && (
                    <span className="mini-tag sound-tag">
                      Sound: {audioSituation.sound_category.replace("_", " ").toUpperCase()}
                    </span>
                  )}
                  {audioSituation.acoustic_state && (
                    <span className={`mini-tag state-tag state-${audioSituation.acoustic_state}`}>
                      Acoustic State: {audioSituation.acoustic_state.toUpperCase()}
                    </span>
                  )}
                  {audioSituation.confidence !== undefined && (
                    <span className="mini-tag">Confidence: {Math.round(audioSituation.confidence * 100)}%</span>
                  )}
                </div>
              )}
            </div>

            {/* AUDIO CONTROLS */}
            <div className="card-actions">
              <button
                className={`plain action-btn ${browserMicActive ? "btn-active" : ""}`}
                onClick={toggleBrowserMic}
              >
                {browserMicActive ? "Stop Local Mic" : "Access Browser Mic"}
              </button>
              <button
                className="plain action-btn"
                onClick={() => post(audioSensor.fault === "degraded" ? "/api/recovery/audio" : "/api/failure/audio?mode=degraded")}
              >
                {audioSensor.fault === "degraded" ? "Clear Noise" : "Inject Distortion"}
              </button>
              <button
                className="plain action-btn"
                onClick={() => post(audioSensor.fault === "missing" ? "/api/recovery/audio" : "/api/failure/audio?mode=missing")}
              >
                {audioSensor.fault === "missing" ? "Reconnect" : "Mute / Cut Wire"}
              </button>
            </div>

            <div className="meter-bar">
              <span className="bar-label">Audio Quality:</span>
              <div className="bar-track">
                <div className="bar-fill audio-fill" style={{ width: `${Math.round((audioSensor.quality || 0) * 100)}%` }} />
              </div>
              <span className="bar-num">{Math.round((audioSensor.quality || 0) * 100)}%</span>
            </div>
          </article>
        )}

        {/* VIBRATION CARD */}
        {(activeTab === "all" || activeTab === "vibration") && (
          <article className={`sensor-card ${vibSensor.status === "OK" ? "s-ok" : "s-fault"}`}>
            <div className="card-header">
              <div className="card-title">
                <span className="sensor-icon">⚡</span>
                <h3>Vibration Transducer</h3>
              </div>
              <div className="card-status">
                <span className={`chip status-${vibSensor.status}`}>{vibSensor.status}</span>
                <span className="reading-val">{vibSensor.value !== null ? vibSensor.value.toFixed(2) : "--"}</span>
              </div>
            </div>

            {/* SEISMOGRAPH OSCILLOSCOPE */}
            <div className="oscilloscope-container">
              <canvas ref={vibCanvasRef} width={340} height={160} className="scope-canvas" />
              <div className="scope-hud">
                <span className={`vib-badge ${shakeClass}`}>TRANSDUCER DISPLACEMENT</span>
                <span>Peak: {vibSensor.value !== null ? (vibSensor.value * 100).toFixed(0) : "0"}%</span>
              </div>
            </div>

            {/* INTERACTIVE TRANSDUCER CONTROLLER */}
            <div className="transducer-ctrl">
              <div className="slider-row">
                <label>Manual Vibration Intensity (0.0 - 1.0):</label>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={vibSensor.value !== null ? vibSensor.value : vibSlider}
                  onChange={(e) => handleVibChange(parseFloat(e.target.value))}
                  className="vib-slider"
                />
              </div>

              <div className="card-actions">
                <button className="plain action-btn pulse-btn" onClick={triggerImpactPulse}>
                  💥 Tap / Strike Machine Pulse
                </button>
                <button className="plain action-btn" onClick={clearVibOverride}>
                  Reset to Scenario
                </button>
                <button
                  className="plain action-btn"
                  onClick={() => post(vibSensor.fault === "missing" ? "/api/recovery/vibration" : "/api/failure/vibration?mode=missing")}
                >
                  {vibSensor.fault === "missing" ? "Reconnect" : "Unplug Transducer"}
                </button>
              </div>
            </div>

            <div className="meter-bar">
              <span className="bar-label">Transducer Reliability:</span>
              <div className="bar-track">
                <div className="bar-fill vib-fill" style={{ width: `${Math.round((vibSensor.reliability || 0) * 100)}%` }} />
              </div>
              <span className="bar-num">{Math.round((vibSensor.reliability || 0) * 100)}%</span>
            </div>
          </article>
        )}
      </div>
    </section>
  );
}
