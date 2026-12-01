"""
audio_router.py - Low-Latency Audio Routing & Playback Engine for MobMic
Receives audio frames from mobile client, applies gain/mute, buffers dynamically
to prevent audio drops, and outputs to Laptop Speakers or Virtual Audio Cable.
"""

import collections
import logging
import threading
import time
import numpy as np
import sounddevice as sd

logger = logging.getLogger("MobMic.AudioRouter")

SAMPLE_RATE = 48000
BLOCK_SIZE = 512  # ~10.6ms at 48kHz for responsive, ultra-low latency playback


class AudioRouter:
    def __init__(self, sample_rate: int = SAMPLE_RATE, block_size: int = BLOCK_SIZE):
        self.sample_rate = sample_rate
        self.block_size = block_size
        self.stream = None
        self.device_id = None  # None = default Windows playback device

        # Audio buffer: holds incoming 16-bit PCM samples
        self.buffer_lock = threading.Lock()
        self.buffer = collections.deque(maxlen=self.sample_rate * 2)  # Max 2 sec buffer

        # Controls
        self.volume: float = 1.0  # 1.0 = 100%
        self.is_muted: bool = False
        self.current_level: float = 0.0  # Normalized peak level 0.0 - 1.0 for VU meter
        self.is_running: bool = False
        self.latency_mode: str = "balanced"  # "low", "balanced", "stable"

        # Underflow / drift stats
        self.packets_received = 0
        self.underruns = 0

    @staticmethod
    def get_output_devices():
        """
        List all usable audio output devices on Windows,
        marking default device and Virtual Audio Cable if available.
        """
        devices = []
        try:
            raw_devices = sd.query_devices()
            default_out = sd.default.device[1]

            for idx, dev in enumerate(raw_devices):
                # Check if device has output channels
                if dev.get("max_output_channels", 0) > 0:
                    name = dev.get("name", f"Device #{idx}")
                    hostapi = dev.get("hostapi", 0)
                    hostapi_name = sd.query_hostapis(hostapi).get("name", "")

                    is_cable = "cable" in name.lower() or "vb-audio" in name.lower()
                    is_default = (idx == default_out)

                    # Prefer WASAPI or DirectSound devices for clarity
                    label = f"{name} ({hostapi_name})"
                    devices.append({
                        "id": idx,
                        "raw_name": name,
                        "label": label,
                        "hostapi": hostapi_name,
                        "channels": dev.get("max_output_channels", 2),
                        "is_default": is_default,
                        "is_cable": is_cable,
                    })
        except Exception as e:
            logger.error(f"Error querying audio devices: {e}")

        return devices

    def set_latency_mode(self, mode: str):
        """Set latency mode: 'low' (~20ms), 'balanced' (~40ms), 'stable' (~80ms)"""
        self.latency_mode = mode
        if mode == "low":
            self.block_size = 256
        elif mode == "stable":
            self.block_size = 1024
        else:
            self.block_size = 512

        # Restart stream if running to apply new block size
        if self.is_running:
            self.restart_stream()

    def set_device(self, device_id):
        """Switch audio output destination (e.g., Speakers vs Virtual Cable)"""
        if self.device_id != device_id:
            self.device_id = device_id
            if self.is_running:
                self.restart_stream()

    def set_volume(self, volume: float):
        """Volume multiplier (0.0 to 3.0)"""
        self.volume = max(0.0, min(float(volume), 3.0))

    def set_mute(self, muted: bool):
        """Mute/unmute output"""
        self.is_muted = bool(muted)

    def push_audio_bytes(self, raw_bytes: bytes):
        """
        Push incoming raw Int16 PCM bytes from WebSocket into the playback buffer.
        """
        if not raw_bytes:
            return

        # Convert bytes to int16 numpy array
        samples = np.frombuffer(raw_bytes, dtype=np.int16)
        if len(samples) == 0:
            return

        with self.buffer_lock:
            # Latency protection: discard oldest samples if buffer exceeds max allowed
            # For low-latency mode: max ~40ms; balanced: max ~80ms; stable: max ~160ms
            max_drift = {
                "low": int(self.sample_rate * 0.06),       # 60ms
                "balanced": int(self.sample_rate * 0.12),  # 120ms
                "stable": int(self.sample_rate * 0.25),    # 250ms
            }.get(self.latency_mode, int(self.sample_rate * 0.12))

            if len(self.buffer) > max_drift:
                # Truncate oldest samples to catch up
                excess = len(self.buffer) - max_drift
                for _ in range(excess):
                    self.buffer.popleft()

            self.buffer.extend(samples)
            self.packets_received += 1

    def _audio_callback(self, outdata, frames, time_info, status):
        """
        PortAudio callback for sounddevice OutputStream.
        Extracts samples from buffer, duplicates mono -> stereo,
        applies gain, and computes VU meter level.
        """
        needed_samples = frames
        with self.buffer_lock:
            available = len(self.buffer)
            if available >= needed_samples:
                # Pop exactly needed_samples
                pulled = [self.buffer.popleft() for _ in range(needed_samples)]
                data_mono = np.array(pulled, dtype=np.int16)
            elif available > 0:
                pulled = [self.buffer.popleft() for _ in range(available)]
                pad = [0] * (needed_samples - available)
                data_mono = np.array(pulled + pad, dtype=np.int16)
                self.underruns += 1
            else:
                data_mono = np.zeros(needed_samples, dtype=np.int16)
                self.underruns += 1

        if self.is_muted or self.volume == 0.0:
            outdata.fill(0)
            self.current_level = 0.0
            return

        # Apply digital volume/gain
        if self.volume != 1.0:
            # Float arithmetic with clipping to prevent harsh distortion
            boosted = data_mono.astype(np.float32) * self.volume
            np.clip(boosted, -32768, 32767, out=boosted)
            data_mono = boosted.astype(np.int16)

        # Calculate VU meter level (normalized peak 0.0 to 1.0)
        peak = np.max(np.abs(data_mono)) if len(data_mono) > 0 else 0
        normalized = float(peak) / 32768.0
        # Smooth decaying VU meter
        self.current_level = max(normalized, self.current_level * 0.82)

        # Output to stereo channels (left = mono, right = mono)
        # outdata shape is (frames, channels)
        if outdata.shape[1] == 2:
            outdata[:, 0] = data_mono
            outdata[:, 1] = data_mono
        elif outdata.shape[1] == 1:
            outdata[:, 0] = data_mono
        else:
            outdata[:, :] = np.repeat(data_mono[:, np.newaxis], outdata.shape[1], axis=1)

    def start(self):
        """Start audio playback stream"""
        if self.is_running:
            return

        try:
            # Determine channels supported by device
            channels = 2
            if self.device_id is not None:
                try:
                    dev_info = sd.query_devices(self.device_id)
                    channels = min(2, dev_info.get("max_output_channels", 2))
                except Exception:
                    channels = 2

            self.stream = sd.OutputStream(
                samplerate=self.sample_rate,
                blocksize=self.block_size,
                device=self.device_id,
                channels=channels,
                dtype=np.int16,
                callback=self._audio_callback,
            )
            self.stream.start()
            self.is_running = True
            logger.info(f"Audio stream started on device {self.device_id} (channels={channels})")
        except Exception as e:
            logger.error(f"Failed to start audio stream: {e}")
            self.is_running = False
            raise

    def stop(self):
        """Stop audio playback stream"""
        self.is_running = False
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception as e:
                logger.error(f"Error stopping stream: {e}")
            finally:
                self.stream = None
        with self.buffer_lock:
            self.buffer.clear()
        self.current_level = 0.0

    def restart_stream(self):
        """Restart stream with new settings (device or block size)"""
        was_running = self.is_running
        self.stop()
        if was_running:
            self.start()

    def get_vu_level(self) -> float:
        """Returns peak audio level between 0.0 (silent) and 1.0 (loud)"""
        return self.current_level

    def get_stats(self) -> dict:
        """Return live telemetry for UI and status endpoints."""
        with self.buffer_lock:
            buffered_samples = len(self.buffer)
        buffer_ms = round((buffered_samples / self.sample_rate) * 1000.0, 1)
        return {
            "sample_rate": self.sample_rate,
            "block_size": self.block_size,
            "latency_mode": self.latency_mode,
            "buffer_ms": buffer_ms,
            "packets_received": self.packets_received,
            "underruns": self.underruns,
            "is_running": self.is_running,
            "is_muted": self.is_muted,
            "volume": self.volume,
        }
