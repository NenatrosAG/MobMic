# MobMic — Mobile Microphone Audio Bridge for Windows

**MobMic** turns any smartphone (Android, iPhone, or iPad) into a low-latency wireless microphone for Windows, routing incoming audio either directly to your default laptop speakers or into a Virtual Audio Cable for system-wide use in Discord, Zoom, Microsoft Teams, OBS, and games.

---

## Key Capabilities

- **Zero Mobile App Required**: Runs directly in modern mobile browsers (Safari, Chrome, Edge, Firefox) over local HTTPS.
- **Instant QR Pairing**: Scan the generated QR code from your phone camera to connect on the same Wi-Fi network or via USB tethering.
- **Dual Output Routing**:
  - **Direct Playback Mode**: Outputs your mobile microphone live through your laptop's default speakers.
  - **Virtual Microphone Mode**: Routes audio into `CABLE Input` so any Windows application receives your phone as `CABLE Output` while keeping laptop speakers as your default playback device.
- **Real-Time Mobile DSP Effects**: Built-in Web Audio processing profiles (`Clean`, `Robot`, `Deep`, `Radio`, `Echo`, `Modulate`) alongside Noise Suppression, Echo Cancellation, and Input Gain.
- **Workstation Telemetry & Controls**: Segmented dB VU meters, buffer latency selector (`Low`, `Balanced`, `Stable`), output gain (`0%–200%`), instant mute controls, and screen wake-lock.
- **Automatic Local TLS**: Generates and maintains a local X.509 certificate matching your active LAN IP so mobile browsers grant `getUserMedia` access seamlessly.

---

## Requirements

- Windows 10 / 11
- Python 3.10+
- Mobile device on the same local network (5 GHz Wi-Fi or USB tethering recommended)

Install Python dependencies:

```bash
pip install -r requirements.txt
```

---

## Quick Start

1. **Launch the Windows workstation app**:
   Double-click `run.bat` or run:
   ```bash
   python app.py
   ```
2. **Pair your mobile device**:
   - Ensure your phone and PC share the same Wi-Fi network.
   - Scan the QR code shown in the **Device Pairing** panel.
   - On the first connection, accept the local self-signed TLS prompt in your mobile browser (`Advanced` -> `Proceed`).
   - Tap the microphone transmit button and grant microphone permission.
3. **Select your audio destination**:
   - **Laptop Speakers**: Keep `[Default Speakers]` selected to hear audio directly through your laptop.
   - **Discord / Zoom / Games**:
     1. Click **Install VB-Cable Driver** inside MobMic (or run `python install_vbcable.py`) and install the VB-Audio Virtual Cable driver.
     2. In MobMic, select `[Virtual Mic] CABLE Input`.
     3. In your target app (Discord, Zoom, Windows Sound Settings), set **Input Device** to `CABLE Output` and keep **Output Device** as your laptop speakers.

---

## Architecture

```text
MobMic/
├── app.py                 # CustomTkinter desktop console & telemetry UI
├── ui_icons.py            # High-DPI supersampled vector icon & .ico renderer
├── server.py              # FastAPI + Uvicorn HTTPS/WebSocket audio server
├── audio_router.py        # Sounddevice low-latency PCM playback & gain engine
├── cert_gen.py            # Dynamic LAN IP detection & X.509 cert generator
├── install_vbcable.py     # VB-Audio Virtual Cable setup helper
├── static/
│   ├── index.html         # Mobile web transmitter UI
│   ├── style.css          # Studio dark palette (#0B132B / #E9FFDB)
│   ├── app.js             # WebSocket PCM streamer & Web Audio DSP graph
│   └── audio-processor.js # Low-latency AudioWorklet frame capturer
├── tests/
│   └── test_mobmic.py     # Automated end-to-end verification suite
├── requirements.txt
├── run.bat
└── LICENSE
```

---

## Troubleshooting

- **Mobile browser cannot open the pairing URL**:
  - Confirm both devices are on the same subnet/Wi-Fi (guest networks often isolate clients).
  - Allow Python through Windows Defender Firewall on Private networks when prompted.
- **Reducing audio latency**:
  - Switch the **Buffer Latency Mode** in MobMic to `Low`.
  - Use 5 GHz Wi-Fi or USB tethering for minimal jitter.

---

## License

Released under the [MIT License](LICENSE).
