"""
Automated verification suite for MobMic.
"""

import asyncio
import json
import os
import ssl
import sys
import time
import unittest
import urllib.request

import numpy as np
import websockets

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audio_router import AudioRouter
from cert_gen import _cert_matches_ip, generate_certificates, get_local_ip
from server import MobMicServer, find_available_port


class TestMobMicCore(unittest.TestCase):
    def test_certificate_generation_and_ip_matching(self):
        ip = get_local_ip()
        cert, key = generate_certificates(custom_ip=ip)
        self.assertTrue(os.path.exists(cert))
        self.assertTrue(os.path.exists(key))
        self.assertTrue(_cert_matches_ip(cert, ip))
        self.assertFalse(_cert_matches_ip(cert, "198.51.100.42"))

    def test_audio_router_controls_and_buffering(self):
        router = AudioRouter()
        devices = router.get_output_devices()
        self.assertIsInstance(devices, list)
        self.assertGreater(len(devices), 0)

        router.set_latency_mode("low")
        self.assertEqual(router.block_size, 256)
        router.set_latency_mode("stable")
        self.assertEqual(router.block_size, 1024)
        router.set_latency_mode("balanced")
        self.assertEqual(router.block_size, 512)

        router.set_volume(5.0)
        self.assertEqual(router.volume, 3.0)
        router.set_volume(-1.0)
        self.assertEqual(router.volume, 0.0)
        router.set_volume(1.0)

        router.set_mute(True)
        self.assertTrue(router.is_muted)
        router.set_mute(False)
        self.assertFalse(router.is_muted)

        t = np.linspace(0, 512 / 48000, 512, endpoint=False)
        tone = (np.sin(2 * np.pi * 440 * t) * 12000).astype(np.int16)
        router.push_audio_bytes(tone.tobytes())
        stats = router.get_stats()
        self.assertEqual(stats["packets_received"], 1)
        self.assertGreater(stats["buffer_ms"], 0.0)

    def test_https_and_websocket_streaming(self):
        ip = get_local_ip()
        cert, key = generate_certificates(custom_ip=ip)
        router = AudioRouter()
        router.start()

        port = find_available_port(preferred=8820, host="127.0.0.1")
        server = MobMicServer(
            audio_router=router,
            host="127.0.0.1",
            port=port,
            cert_file=cert,
            key_file=key,
        )
        server.start_background()
        time.sleep(1.2)

        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        try:
            with urllib.request.urlopen(f"https://127.0.0.1:{port}/", context=ssl_ctx, timeout=5) as res:
                self.assertEqual(res.status, 200)
                html = res.read().decode("utf-8")
                self.assertIn("MobMic", html)

            with urllib.request.urlopen(f"https://127.0.0.1:{port}/favicon.ico", context=ssl_ctx, timeout=5) as res:
                self.assertEqual(res.status, 200)

            with urllib.request.urlopen(f"https://127.0.0.1:{port}/api/status", context=ssl_ctx, timeout=5) as res:
                self.assertEqual(res.status, 200)
                status_data = json.loads(res.read().decode("utf-8"))
                self.assertEqual(status_data["status"], "online")

            async def run_ws():
                ws_url = f"wss://127.0.0.1:{port}/ws/mic"
                async with websockets.connect(ws_url, ssl=ssl_ctx) as ws:
                    await ws.send(json.dumps({"type": "handshake", "userAgent": "Android Chrome"}))
                    await ws.send(json.dumps({"type": "ping", "clientTime": 123.4}))
                    pong_raw = await asyncio.wait_for(ws.recv(), timeout=3)
                    pong = json.loads(pong_raw)
                    self.assertEqual(pong["type"], "pong")
                    self.assertEqual(pong["clientTime"], 123.4)

                    pcm = np.zeros(512, dtype=np.int16).tobytes()
                    for _ in range(5):
                        await ws.send(pcm)
                        await asyncio.sleep(0.01)

            asyncio.run(run_ws())
            self.assertGreaterEqual(router.packets_received, 5)
        finally:
            router.stop()
            server.stop()


if __name__ == "__main__":
    unittest.main()
