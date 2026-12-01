/**
 * app.js - Mobile Microphone Client for MobMic
 * Streams 48 kHz Int16 PCM audio over WebSocket with real-time Web Audio DSP effects.
 */

const micBtn = document.getElementById('micBtn');
const pulseRing = document.getElementById('pulseRing');
const micLabel = document.getElementById('micLabel');
const statusBadge = document.getElementById('statusBadge');
const statusText = document.getElementById('statusText');
const vuFill = document.getElementById('vuFill');
const meterDb = document.getElementById('meterDb');
const muteBtn = document.getElementById('muteBtn');
const muteIcon = document.getElementById('muteIcon');
const muteLabel = document.getElementById('muteLabel');
const wakeLockBtn = document.getElementById('wakeLockBtn');
const wakeLockLabel = document.getElementById('wakeLockLabel');
const gainSlider = document.getElementById('gainSlider');
const gainVal = document.getElementById('gainVal');
const noiseSuppr = document.getElementById('noiseSuppr');
const echoCancel = document.getElementById('echoCancel');
const latencyPill = document.getElementById('latencyPill');
const latencyVal = document.getElementById('latencyVal');
const activeFxLabel = document.getElementById('activeFxLabel');
const alertBanner = document.getElementById('alertBanner');
const alertMsg = document.getElementById('alertMsg');
const alertClose = document.getElementById('alertClose');

const ICON_VOLUME_ON = `
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon>
    <path d="M15.54 8.46a5 5 0 0 1 0 7.07"></path>
    <path d="M19.07 4.93a10 10 0 0 1 0 14.14"></path>
  </svg>
`;

const ICON_VOLUME_OFF = `
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon>
    <line x1="22" y1="9" x2="16" y2="15"></line>
    <line x1="16" y1="9" x2="22" y2="15"></line>
  </svg>
`;

// Streaming State
let isStreaming = false;
let isMuted = false;
let ws = null;
let audioCtx = null;
let mediaStream = null;
let sourceNode = null;
let workletNode = null;
let scriptNode = null;
let gainNode = null;
let wakeLock = null;
let pingInterval = null;

// DSP State
let currentFx = 'normal';
let fxInputNode = null;
let fxOutputNode = null;
let activeFxNodes = [];

window.addEventListener('DOMContentLoaded', () => {
  setupEventListeners();
  requestWakeLock();
});

function setupEventListeners() {
  micBtn.addEventListener('click', toggleStreaming);
  muteBtn.addEventListener('click', toggleMute);
  wakeLockBtn.addEventListener('click', toggleWakeLock);
  alertClose.addEventListener('click', hideAlert);

  document.querySelectorAll('.fx-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.fx-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      currentFx = btn.getAttribute('data-fx');
      activeFxLabel.textContent = btn.getAttribute('data-label') || currentFx;
      if (audioCtx && fxInputNode && fxOutputNode) {
        applyVoiceFx(currentFx);
      }
    });
  });

  gainSlider.addEventListener('input', (e) => {
    const val = parseFloat(e.target.value);
    gainVal.textContent = `${val.toFixed(1)}x`;
    if (gainNode) {
      gainNode.gain.value = val;
    }
  });

  noiseSuppr.addEventListener('change', () => {
    if (isStreaming) restartAudioStream();
  });
  echoCancel.addEventListener('change', () => {
    if (isStreaming) restartAudioStream();
  });
}

function showAlert(message) {
  alertMsg.textContent = message;
  alertBanner.hidden = false;
}

function hideAlert() {
  alertBanner.hidden = true;
  alertMsg.textContent = '';
}

async function toggleStreaming() {
  if (isStreaming) {
    stopStreaming();
  } else {
    await startStreaming();
  }
}

async function startStreaming() {
  hideAlert();
  updateStatus('connecting', 'Connecting');
  micLabel.textContent = 'Initializing...';

  try {
    await connectWebSocket();
    await initAudio();

    isStreaming = true;
    updateStatus('streaming', 'Live');
    micBtn.classList.add('active');
    pulseRing.classList.add('active');
    micLabel.textContent = 'Transmitting Live';
    muteBtn.disabled = false;
    latencyPill.hidden = false;

    startPing();
  } catch (err) {
    console.error('Failed to start streaming:', err);
    updateStatus('error', 'Error');
    micLabel.textContent = 'Connection Failed';
    showAlert(err && err.message ? err.message : 'Unable to access microphone or server.');
    stopStreaming(true);
  }
}

function stopStreaming(preserveError = false) {
  isStreaming = false;
  isMuted = false;

  stopPing();

  if (workletNode) {
    try { workletNode.disconnect(); } catch (e) {}
    workletNode = null;
  }
  if (scriptNode) {
    try { scriptNode.disconnect(); } catch (e) {}
    scriptNode = null;
  }
  if (sourceNode) {
    try { sourceNode.disconnect(); } catch (e) {}
    sourceNode = null;
  }
  if (gainNode) {
    try { gainNode.disconnect(); } catch (e) {}
    gainNode = null;
  }

  activeFxNodes.forEach(node => {
    try {
      if (node.stop) node.stop();
      node.disconnect();
    } catch (e) {}
  });
  activeFxNodes = [];

  if (fxInputNode) {
    try { fxInputNode.disconnect(); } catch (e) {}
    fxInputNode = null;
  }
  if (fxOutputNode) {
    try { fxOutputNode.disconnect(); } catch (e) {}
    fxOutputNode = null;
  }
  if (mediaStream) {
    mediaStream.getTracks().forEach(track => track.stop());
    mediaStream = null;
  }
  if (audioCtx && audioCtx.state !== 'closed') {
    audioCtx.close();
    audioCtx = null;
  }

  if (ws) {
    try { ws.close(); } catch (e) {}
    ws = null;
  }

  micBtn.classList.remove('active', 'muted');
  pulseRing.classList.remove('active');
  micLabel.textContent = 'Tap to Transmit';
  muteBtn.disabled = true;
  muteBtn.classList.remove('muted');
  muteIcon.innerHTML = ICON_VOLUME_ON;
  muteLabel.textContent = 'Mute';
  latencyPill.hidden = true;
  vuFill.style.width = '0%';
  meterDb.textContent = '-inf dB';

  if (!preserveError) {
    updateStatus('ready', 'Standby');
  }
}

async function initAudio() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    throw new Error('Microphone API unavailable. Ensure HTTPS is active.');
  }

  const AudioContextClass = window.AudioContext || window.webkitAudioContext;
  audioCtx = new AudioContextClass({
    sampleRate: 48000,
    latencyHint: 'interactive',
  });

  if (audioCtx.state === 'suspended') {
    await audioCtx.resume();
  }

  const constraints = {
    audio: {
      channelCount: 1,
      sampleRate: 48000,
      echoCancellation: echoCancel.checked,
      noiseSuppression: noiseSuppr.checked,
      autoGainControl: false,
    },
    video: false,
  };

  mediaStream = await navigator.mediaDevices.getUserMedia(constraints);
  sourceNode = audioCtx.createMediaStreamSource(mediaStream);

  gainNode = audioCtx.createGain();
  gainNode.gain.value = parseFloat(gainSlider.value);
  sourceNode.connect(gainNode);

  fxInputNode = audioCtx.createGain();
  fxOutputNode = audioCtx.createGain();
  gainNode.connect(fxInputNode);
  applyVoiceFx(currentFx);

  let useWorklet = false;
  if (audioCtx.audioWorklet) {
    try {
      await audioCtx.audioWorklet.addModule('/static/audio-processor.js');
      workletNode = new AudioWorkletNode(audioCtx, 'mobmic-processor');
      workletNode.port.onmessage = (event) => {
        handleAudioChunk(event.data);
      };
      fxOutputNode.connect(workletNode);
      useWorklet = true;
    } catch (e) {
      console.warn('[MobMic] AudioWorklet unavailable, using fallback processor:', e);
      useWorklet = false;
    }
  }

  if (!useWorklet) {
    scriptNode = audioCtx.createScriptProcessor(512, 1, 1);
    scriptNode.onaudioprocess = (e) => {
      const channelData = e.inputBuffer.getChannelData(0);
      handleAudioChunk(channelData);
    };
    fxOutputNode.connect(scriptNode);
    scriptNode.connect(audioCtx.destination);
  }
}

function applyVoiceFx(fxType) {
  if (!audioCtx || !fxInputNode || !fxOutputNode) return;

  try {
    fxInputNode.disconnect();
    activeFxNodes.forEach(node => {
      try {
        if (node.stop) node.stop();
        node.disconnect();
      } catch (e) {}
    });
  } catch (e) {}
  activeFxNodes = [];

  switch (fxType) {
    case 'robot': {
      const osc = audioCtx.createOscillator();
      const modGain = audioCtx.createGain();
      osc.type = 'sine';
      osc.frequency.value = 50;
      modGain.gain.value = 0;
      osc.connect(modGain.gain);

      fxInputNode.connect(modGain);
      modGain.connect(fxOutputNode);
      osc.start();
      activeFxNodes.push(osc, modGain);
      break;
    }

    case 'deep': {
      const lowShelf = audioCtx.createBiquadFilter();
      lowShelf.type = 'lowshelf';
      lowShelf.frequency.value = 180;
      lowShelf.gain.value = 16;

      const lowPass = audioCtx.createBiquadFilter();
      lowPass.type = 'lowpass';
      lowPass.frequency.value = 900;

      fxInputNode.connect(lowShelf);
      lowShelf.connect(lowPass);
      lowPass.connect(fxOutputNode);
      activeFxNodes.push(lowShelf, lowPass);
      break;
    }

    case 'radio': {
      const bandpass = audioCtx.createBiquadFilter();
      bandpass.type = 'bandpass';
      bandpass.frequency.value = 1300;
      bandpass.Q.value = 3.5;

      const shaper = audioCtx.createWaveShaper();
      shaper.curve = makeDistortionCurve(18);

      fxInputNode.connect(bandpass);
      bandpass.connect(shaper);
      shaper.connect(fxOutputNode);
      activeFxNodes.push(bandpass, shaper);
      break;
    }

    case 'echo': {
      const delay = audioCtx.createDelay();
      delay.delayTime.value = 0.22;
      const feedback = audioCtx.createGain();
      feedback.gain.value = 0.42;

      fxInputNode.connect(fxOutputNode);
      fxInputNode.connect(delay);
      delay.connect(feedback);
      feedback.connect(delay);
      delay.connect(fxOutputNode);

      activeFxNodes.push(delay, feedback);
      break;
    }

    case 'alien': {
      const lfo = audioCtx.createOscillator();
      lfo.frequency.value = 14;
      const amGain = audioCtx.createGain();
      amGain.gain.value = 0.5;
      lfo.connect(amGain.gain);

      fxInputNode.connect(amGain);
      amGain.connect(fxOutputNode);
      lfo.start();
      activeFxNodes.push(lfo, amGain);
      break;
    }

    case 'normal':
    default: {
      fxInputNode.connect(fxOutputNode);
      break;
    }
  }
}

function makeDistortionCurve(amount = 20) {
  const k = amount;
  const n_samples = 44100;
  const curve = new Float32Array(n_samples);
  const deg = Math.PI / 180;
  for (let i = 0; i < n_samples; ++i) {
    const x = (i * 2) / n_samples - 1;
    curve[i] = ((3 + k) * x * 20 * deg) / (Math.PI + k * Math.abs(x));
  }
  return curve;
}

function handleAudioChunk(float32Array) {
  if (!isStreaming || !ws || ws.readyState !== WebSocket.OPEN) return;

  let peak = 0;
  for (let i = 0; i < float32Array.length; i++) {
    const abs = Math.abs(float32Array[i]);
    if (abs > peak) peak = abs;
  }

  if (isMuted) {
    vuFill.style.width = '0%';
    meterDb.textContent = 'MUTED';
    return;
  }

  const levelPercent = Math.min(100, Math.round(peak * 100));
  vuFill.style.width = `${levelPercent}%`;
  const db = peak > 0.0001 ? Math.max(-60, Math.round(20 * Math.log10(peak))) : -60;
  meterDb.textContent = db <= -60 ? '-inf dB' : `${db} dB`;

  const pcm16 = new Int16Array(float32Array.length);
  for (let i = 0; i < float32Array.length; i++) {
    const s = Math.max(-1, Math.min(1, float32Array[i]));
    pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
  }

  try {
    ws.send(pcm16.buffer);
  } catch (err) {
    console.error('Error sending audio frame:', err);
  }
}

function connectWebSocket() {
  return new Promise((resolve, reject) => {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/mic`;

    ws = new WebSocket(wsUrl);
    ws.binaryType = 'arraybuffer';

    const timeout = setTimeout(() => {
      reject(new Error('Connection timed out waiting for PC host.'));
    }, 6000);

    ws.onopen = () => {
      clearTimeout(timeout);
      ws.send(JSON.stringify({
        type: 'handshake',
        userAgent: navigator.userAgent,
      }));
      resolve();
    };

    ws.onmessage = (event) => {
      if (typeof event.data === 'string') {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'pong') {
            const rtt = Math.round(performance.now() - msg.clientTime);
            latencyVal.textContent = `${rtt} ms`;
          }
        } catch (e) {}
      }
    };

    ws.onerror = () => {
      clearTimeout(timeout);
      reject(new Error('WebSocket connection failed. Verify Wi-Fi and certificate trust.'));
    };

    ws.onclose = () => {
      if (isStreaming) {
        stopStreaming();
      }
    };
  });
}

function toggleMute() {
  if (!isStreaming) return;
  isMuted = !isMuted;

  if (isMuted) {
    muteBtn.classList.add('muted');
    muteIcon.innerHTML = ICON_VOLUME_OFF;
    muteLabel.textContent = 'Unmute';
    micBtn.classList.add('muted');
    micLabel.textContent = 'Microphone Muted';
    pulseRing.classList.remove('active');
    updateStatus('error', 'Muted');
  } else {
    muteBtn.classList.remove('muted');
    muteIcon.innerHTML = ICON_VOLUME_ON;
    muteLabel.textContent = 'Mute';
    micBtn.classList.remove('muted');
    micLabel.textContent = 'Transmitting Live';
    pulseRing.classList.add('active');
    updateStatus('streaming', 'Live');
  }
}

async function restartAudioStream() {
  if (!isStreaming) return;
  try {
    if (sourceNode) {
      try { sourceNode.disconnect(); } catch (e) {}
      sourceNode = null;
    }
    if (mediaStream) {
      mediaStream.getTracks().forEach(t => t.stop());
    }
    const constraints = {
      audio: {
        channelCount: 1,
        sampleRate: 48000,
        echoCancellation: echoCancel.checked,
        noiseSuppression: noiseSuppr.checked,
        autoGainControl: false,
      },
      video: false,
    };
    mediaStream = await navigator.mediaDevices.getUserMedia(constraints);
    if (audioCtx && gainNode) {
      sourceNode = audioCtx.createMediaStreamSource(mediaStream);
      sourceNode.connect(gainNode);
    }
  } catch (e) {
    showAlert('Could not update audio processing constraints.');
  }
}

function startPing() {
  stopPing();
  pingInterval = setInterval(() => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({
        type: 'ping',
        clientTime: performance.now(),
      }));
    }
  }, 2000);
}

function stopPing() {
  if (pingInterval) {
    clearInterval(pingInterval);
    pingInterval = null;
  }
}

async function requestWakeLock() {
  if ('wakeLock' in navigator) {
    try {
      wakeLock = await navigator.wakeLock.request('screen');
      wakeLockLabel.textContent = 'Awake: ON';
      wakeLockBtn.classList.add('active');
      wakeLock.addEventListener('release', () => {
        wakeLockLabel.textContent = 'Awake: OFF';
        wakeLockBtn.classList.remove('active');
      });
    } catch (err) {
      wakeLockLabel.textContent = 'Awake: OFF';
      wakeLockBtn.classList.remove('active');
    }
  } else {
    wakeLockLabel.textContent = 'Awake: N/A';
  }
}

function toggleWakeLock() {
  if (wakeLock) {
    wakeLock.release();
    wakeLock = null;
  } else {
    requestWakeLock();
  }
}

function updateStatus(state, text) {
  statusBadge.className = `status-badge ${state}`;
  statusText.textContent = text;
}
